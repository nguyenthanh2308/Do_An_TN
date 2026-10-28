"""Read-only credential/config preflight. --probe checks Gemini and Groq only.

Never prints keys, auth headers, response text, prompts, or database URLs.
Quota snapshot comes from account screenshots, not an API-discovered Gemini limit.
"""
import argparse
import asyncio
from datetime import datetime,timezone
from importlib.metadata import version
import json
from pathlib import Path
import sys

import httpx

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"backend"))
from app.core.config import settings

async def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--probe",action="store_true",help="Consumes one small request from each configured Gemini/Groq provider; Kiro is not probed")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    kiro_primary=settings.GENERATION_PRIMARY_PROVIDER=="ninerouter" and bool(settings.NINEROUTER_API_KEY)
    report={"captured_at":datetime.now(timezone.utc).isoformat(),
            "configured":{"gemini_key_present":bool(settings.GEMINI_API_KEY),"groq_key_present":bool(settings.GROQ_API_KEY),
                          "ninerouter_key_present":bool(settings.NINEROUTER_API_KEY),
                          "primary_provider":"ninerouter" if kiro_primary else "gemini",
                          "fallback_enabled":settings.GENERATION_FALLBACK_ENABLED},
            "models":{"primary":settings.NINEROUTER_GENERATION_MODEL if kiro_primary else settings.GEMINI_GENERATION_MODEL,
                      "fallback":settings.GEMINI_GENERATION_MODEL + " -> " + settings.GROQ_GENERATION_MODEL if kiro_primary else settings.GROQ_GENERATION_MODEL,
                      "embedding":settings.GEMINI_EMBEDDING_MODEL},
            "adapter":"httpx "+version("httpx"),"tokenizer":"tiktoken "+version("tiktoken"),
            "quota_source":"User screenshots on 2026-10-23; NOT automatically queried account quota",
            "quota_snapshot":{"gemini_generation":{"rpm":15,"input_tpm":250000,"rpd":500},
                              "gemini_embedding":{"rpm":100,"tpm":30000,"rpd":1000},
                              "groq_generation":{"rpm":30,"tpm":8000,"rpd":1000,"tpd":200000}},"probes":[]}
    if args.probe:
        requests=[]
        if settings.GEMINI_API_KEY:
            requests.append(("gemini",f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_GENERATION_MODEL}:generateContent",
                             {"contents":[{"parts":[{"text":"Reply OK only."}]}],"generationConfig":{"maxOutputTokens":32}},
                             {"x-goog-api-key":settings.GEMINI_API_KEY}))
        if settings.GROQ_API_KEY:
            requests.append(("groq","https://api.groq.com/openai/v1/chat/completions",
                             {"model":settings.GROQ_GENERATION_MODEL,"messages":[{"role":"user","content":"Reply OK only."}],"reasoning_effort":"low","max_completion_tokens":256},
                             {"Authorization":"Bearer "+settings.GROQ_API_KEY}))
        async with httpx.AsyncClient(timeout=30) as client:
            for provider,url,payload,headers in requests:
                row={"provider":provider}
                try:
                    response=await client.post(url,json=payload,headers=headers)
                    row["http_status"]=response.status_code
                    row["rate_limit_headers"]={key:response.headers[key] for key in (
                        "retry-after","x-ratelimit-limit-requests","x-ratelimit-limit-tokens",
                        "x-ratelimit-remaining-requests","x-ratelimit-remaining-tokens") if key in response.headers}
                    body=response.json()
                    usage=body.get("usageMetadata",{}) if provider=="gemini" else body.get("usage",{})
                    row["usage"]={key:value for key,value in usage.items() if isinstance(value,(int,float))}
                except (httpx.RequestError,ValueError):
                    row["error_code"]="PROBE_CONNECTION_OR_RESPONSE_ERROR"
                report["probes"].append(row)
    if args.output:
        if args.output.exists():raise RuntimeError("Refusing to overwrite previous preflight evidence")
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=True,indent=2))

asyncio.run(main())
