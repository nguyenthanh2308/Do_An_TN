import asyncio
from collections import deque
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import random
import tempfile
import time
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.services.provider_control import PROVIDER_SEMAPHORE

logger=logging.getLogger(__name__)


class AIClientError(Exception):
    def __init__(self,message: str,code: str="EMBEDDING_FAILED"):
        super().__init__(message)
        self.code=code


class EmbeddingRateLimiter:
    """Conservative rolling-minute accounting; tokens remain an estimate."""
    def __init__(self,request_limit:int,token_limit:int):
        self.request_limit=request_limit
        self.token_limit=token_limit
        self.entries=deque()
        self.lock=asyncio.Lock()

    async def reserve(self,inputs:int,tokens:int)->float:
        if inputs>self.request_limit or tokens>self.token_limit:
            raise AIClientError("Một nhóm embedding vượt ngân sách quota đã cấu hình.","EMBEDDING_BATCH_TOO_LARGE")
        waited=0.0
        while True:
            async with self.lock:
                now=time.monotonic()
                while self.entries and self.entries[0][0]<=now-60:
                    self.entries.popleft()
                requests=sum(entry[1] for entry in self.entries)
                used_tokens=sum(entry[2] for entry in self.entries)
                if requests+inputs<=self.request_limit and used_tokens+tokens<=self.token_limit:
                    self.entries.append((now,inputs,tokens))
                    return waited
                delay=max(.05,self.entries[0][0]+60.05-now)
            logger.info("Embedding quota pacing: waiting %.1fs",delay)
            await asyncio.sleep(delay)
            waited+=delay


class AIClient:
    def __init__(self,api_key:Optional[str]=None,use_mock:bool=False):
        self.api_key=api_key or settings.GEMINI_API_KEY
        self.use_mock=use_mock
        self.embedding_model=settings.GEMINI_EMBEDDING_MODEL
        self.dimension=settings.EMBEDDING_DIMENSION
        self.batch_size=settings.EMBEDDING_BATCH_SIZE
        self.cache_dir=Path(settings.EMBEDDING_CACHE_DIRECTORY)
        self.rate_limiter=EmbeddingRateLimiter(settings.EMBEDDING_REQUESTS_PER_MINUTE,
                                               settings.EMBEDDING_TOKENS_PER_MINUTE)
        self.work_lock=asyncio.Lock()
        self.last_stats={}

    def _generate_deterministic_mock_vector(self,text:str)->List[float]:
        digest=hashlib.sha256(text.encode("utf-8")).digest()
        vector=[]
        for index in range(self.dimension):
            value=digest[index%len(digest)]
            vector.append((value/127.5)-1.0+math.sin(index+(value%7)))
        norm=math.sqrt(sum(value*value for value in vector)) or 1.0
        return [round(value/norm,6) for value in vector]

    def _cache_key(self,text:str)->str:
        return hashlib.sha256(f"v1:{self.embedding_model}:{self.dimension}:unspecified:{text}".encode("utf-8")).hexdigest()

    def _valid_vector(self,values:Any)->bool:
        return (isinstance(values,list) and len(values)==self.dimension
                and all(isinstance(value,(int,float)) and math.isfinite(value) for value in values)
                and sum(value*value for value in values)>0)

    def _load_cache(self,key:str)->Optional[List[float]]:
        try:
            cached=json.loads((Path(self.cache_dir)/(key+".json")).read_text(encoding="utf-8"))
            if (cached.get("model")==self.embedding_model and cached.get("dimension")==self.dimension
                    and self._valid_vector(cached.get("values"))):
                return cached["values"]
        except (OSError,ValueError,AttributeError):
            pass
        return None

    def _save_cache(self,key:str,vector:List[float])->None:
        directory=Path(self.cache_dir)
        directory.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=directory,suffix=".tmp",delete=False) as stream:
            json.dump({"model":self.embedding_model,"dimension":self.dimension,"values":vector},stream)
            temporary=stream.name
        os.replace(temporary,directory/(key+".json"))

    @staticmethod
    def _quota_details(response)->tuple[bool,float]:
        try:
            error=response.json().get("error",{})
            serialized=json.dumps(error).lower()
            daily=any(marker in serialized for marker in ("perday","per day","daily",'"quota_exceeded"'))
            hints=[]
            for detail in error.get("details",[]):
                delay=detail.get("retryDelay","")
                if isinstance(delay,str) and delay.endswith("s"):
                    hints.append(float(delay[:-1]))
        except (ValueError,AttributeError,TypeError):
            daily=False
            hints=[]
        try:
            hints.append(float(response.headers.get("Retry-After","0")))
        except (ValueError,TypeError):
            pass
        return daily,max(hints,default=0)

    async def _request_batch(self,texts:List[str])->List[List[float]]:
        # The synchronous endpoint uses the same configured Free Tier model.
        url=f"https://generativelanguage.googleapis.com/v1beta/models/{self.embedding_model}:batchEmbedContents"
        payload={"requests":[{"model":f"models/{self.embedding_model}",
                               "content":{"parts":[{"text":text}]},
                               "outputDimensionality":self.dimension} for text in texts]}
        # 1/3.5 chars is the project's heuristic, with additional quota headroom.
        estimated_tokens=sum(max(1,math.ceil(len(text)/3.5*1.25)) for text in texts)
        for attempt in range(4):
            self.last_stats["quota_wait_s"]+=await self.rate_limiter.reserve(len(texts),estimated_tokens)
            try:
                async with httpx.AsyncClient(timeout=45) as client:
                    async with PROVIDER_SEMAPHORE:
                        self.last_stats["provider_requests"]+=1
                        response=await client.post(url,json=payload,headers={"x-goog-api-key":self.api_key})
            except (httpx.RequestError,asyncio.TimeoutError):
                if attempt==3:
                    raise AIClientError("Không thể kết nối dịch vụ embedding.","EMBEDDING_NETWORK_ERROR") from None
                delay=[2,8,32][attempt]+random.uniform(0,1)
            else:
                if response.status_code==200:
                    try:
                        embeddings=response.json().get("embeddings",[])
                        vectors=[item.get("values",[]) for item in embeddings]
                    except (ValueError,AttributeError,TypeError):
                        vectors=[]
                    if len(vectors)!=len(texts) or not all(self._valid_vector(vector) for vector in vectors):
                        raise AIClientError("Kết quả embedding thiếu vector hoặc sai số chiều.","EMBEDDING_INVALID_RESPONSE")
                    return vectors
                daily,retry_hint=self._quota_details(response)
                if response.status_code==429 and daily:
                    raise AIClientError("Đã hết quota embedding trong ngày; giữ tiến trình và thử lại khi quota phục hồi.","PROVIDER_QUOTA_EXHAUSTED")
                if response.status_code!=429 and response.status_code<500:
                    raise AIClientError(f"Dịch vụ embedding từ chối yêu cầu (HTTP {response.status_code}).","EMBEDDING_PROVIDER_ERROR")
                if attempt==3:
                    raise AIClientError("Đã hết lượt thử lại embedding; tiến trình đã lưu có thể tiếp tục.","EMBEDDING_RETRY_EXHAUSTED")
                delay=max([2,8,32][attempt]+random.uniform(0,1),retry_hint)
                if response.status_code==429 and retry_hint<=0:
                    delay=max(delay,60)
            self.last_stats["retry_count"]+=1
            logger.warning("Embedding transient failure; retrying in %.1fs",delay)
            await asyncio.sleep(delay)
        raise AIClientError("Không thể tạo embedding.")

    async def get_embedding(self,text:str)->List[float]:
        return (await self.get_embeddings_batch([text]))[0]

    async def get_embeddings_batch(self,texts:List[str])->List[List[float]]:
        if not texts:
            return []
        if self.use_mock or not self.api_key:
            return [self._generate_deterministic_mock_vector(text) for text in texts]
        async with self.work_lock:
            self.last_stats={"cache_hits":0,"provider_requests":0,"retry_count":0,"quota_wait_s":0.0}
            vectors={}
            missing={}
            keys=[]
            for text in texts:
                key=self._cache_key(text)
                keys.append(key)
                cached=self._load_cache(key)
                if cached is not None:
                    vectors[key]=cached
                    self.last_stats["cache_hits"]+=1
                else:
                    missing.setdefault(key,text)
            entries=list(missing.items())
            for offset in range(0,len(entries),self.batch_size):
                batch=entries[offset:offset+self.batch_size]
                values=await self._request_batch([text for _,text in batch])
                for (key,_),vector in zip(batch,values):
                    self._save_cache(key,vector)
                    vectors[key]=vector
            return [vectors[key] for key in keys]

    async def smoke_test(self)->Dict[str,Any]:
        vector=await self.get_embedding("Học liệu kiểm tra smoke test kết nối và embedding 768 chiều.")
        return {"status":"connected","model":self.embedding_model,"dimension":len(vector),
                "expected_dimension":self.dimension,"is_mock":self.use_mock or not bool(self.api_key),
                "smoke_test_passed":len(vector)==self.dimension}


ai_client=AIClient()
