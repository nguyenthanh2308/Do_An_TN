import os
import uuid
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings
from app.models.chunk import DocumentChunk


@dataclass
class RetrievedCandidate:
    chunk_id: uuid.UUID
    chunk_index: int
    content: str
    cosine_similarity: float
    metadata: Dict[str, Any]


class ChromaService:
    def __init__(self, persist_dir: Optional[str] = None, collection_name: Optional[str] = None):
        self.persist_dir = persist_dir or settings.CHROMA_PERSIST_DIRECTORY
        os.makedirs(self.persist_dir, exist_ok=True)

        self.collection_name = collection_name or f"document_chunks_{settings.CHROMA_INDEX_VERSION}"
        self.client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={
                "hnsw:space": "cosine",
                "embedding_model": settings.GEMINI_EMBEDDING_MODEL,
                "embedding_dimension": settings.EMBEDDING_DIMENSION,
                "index_version": settings.CHROMA_INDEX_VERSION,
            },
        )

    def upsert_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: List[List[float]],
        owner_id: uuid.UUID,
    ) -> None:
        if not chunks:
            return

        ids: List[str] = []
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []

        for chunk in chunks:
            ids.append(str(chunk.vector_id))
            documents.append(chunk.content)
            metadatas.append({
                "document_id": str(chunk.document_id),
                "owner_id": str(owner_id),
                "chunk_id": str(chunk.id),
                "chunk_index": int(chunk.chunk_index),
                "content_sha256": str(chunk.content_sha256),
                "embedding_model": str(chunk.embedding_model),
                "embedding_dimension": int(chunk.embedding_dimension),
            })

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def query_candidates(
        self,
        query_embedding: List[float],
        owner_id: uuid.UUID,
        document_id: uuid.UUID,
        n_results: int = 20,
        eligible_chunk_ids: Optional[List[str]] = None,
    ) -> List[RetrievedCandidate]:
        # Pre-filter strictly by owner_id and document_id
        where_filter = {
            "$and": [
                {"owner_id": str(owner_id)},
                {"document_id": str(document_id)},
            ]
        }
        if eligible_chunk_ids is not None:
            if not eligible_chunk_ids:
                return []
            where_filter["$and"].append({"chunk_id": {"$in": eligible_chunk_ids}})

        # Check count of available vectors for this document
        doc_count = self.count_vectors(owner_id, document_id)
        if doc_count == 0:
            return []

        actual_n = min(n_results, doc_count, len(eligible_chunk_ids) if eligible_chunk_ids is not None else doc_count)
        if actual_n <= 0:
            return []

        res = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=actual_n,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        candidates: List[RetrievedCandidate] = []
        if not res or not res.get("ids") or not res["ids"][0]:
            return []

        ids_list = res["ids"][0]
        docs_list = res["documents"][0] if res.get("documents") else []
        metas_list = res["metadatas"][0] if res.get("metadatas") else []
        dists_list = res["distances"][0] if res.get("distances") else []

        for i in range(len(ids_list)):
            meta = metas_list[i] if i < len(metas_list) else {}
            dist = dists_list[i] if i < len(dists_list) else 0.0
            doc_str = docs_list[i] if i < len(docs_list) else ""

            # Cosine similarity conversion: s = 1 - d per Architecture & SRS
            cosine_sim = 1.0 - float(dist)

            chunk_id_str = meta.get("chunk_id")
            chunk_idx = meta.get("chunk_index", 0)

            candidates.append(
                RetrievedCandidate(
                    chunk_id=uuid.UUID(chunk_id_str) if chunk_id_str else uuid.UUID(ids_list[i]),
                    chunk_index=int(chunk_idx),
                    content=doc_str,
                    cosine_similarity=cosine_sim,
                    metadata=meta,
                )
            )

        return candidates

    def count_vectors(self, owner_id: uuid.UUID, document_id: uuid.UUID) -> int:
        where_filter = {
            "$and": [
                {"owner_id": str(owner_id)},
                {"document_id": str(document_id)},
            ]
        }
        res = self.collection.get(where=where_filter)
        return len(res.get("ids", []))

    def get_existing_vector_ids(self, owner_id: uuid.UUID, document_id: uuid.UUID) -> set:
        where_filter = {
            "$and": [
                {"owner_id": str(owner_id)},
                {"document_id": str(document_id)},
            ]
        }
        res = self.collection.get(where=where_filter)
        return set(res.get("ids", []))

    def delete_document_vectors(self, owner_id: uuid.UUID, document_id: uuid.UUID) -> None:
        where_filter = {
            "$and": [
                {"owner_id": str(owner_id)},
                {"document_id": str(document_id)},
            ]
        }
        try:
            self.collection.delete(where=where_filter)
        except Exception:
            pass


chroma_service = ChromaService()
