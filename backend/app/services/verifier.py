import re
import uuid
import math
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass

from app.models.chunk import DocumentChunk
from app.schemas.question import GeneratedQuestion
from app.services.ai_client import ai_client, AIClient


@dataclass
class VerifiedQuestionItem:
    question: GeneratedQuestion
    is_valid: bool
    rejection_reason: Optional[str] = None
    duplicate_flag: bool = False


class DuplicateCheckError(RuntimeError):
    code = "DUPLICATE_CHECK_FAILED"

    def __init__(self):
        super().__init__("DUPLICATE_CHECK_FAILED: Không thể xác minh trùng ngữ nghĩa; vui lòng thử lại.")


class EvidenceVerifier:
    def __init__(self, client_ai: Optional[AIClient] = None):
        self.client_ai = client_ai or ai_client
        self._embedding_cache: Dict[str, List[float]] = {}

    def align_quote_offsets(
        self,
        question: GeneratedQuestion,
        context_chunks_map: Dict[uuid.UUID, DocumentChunk],
    ) -> None:
        """Correct only offsets when the exact quote exists in the supplied chunk.

        The quote and chunk_id are never rewritten. Missing or altered quotes
        still fail strict verification below.
        """
        for src in question.sources:
            chunk = context_chunks_map.get(src.chunk_id)
            if not chunk or chunk.content[src.evidence_start:src.evidence_end] == src.evidence_quote:
                continue
            occurrences = []
            cursor = 0
            while (position := chunk.content.find(src.evidence_quote, cursor)) >= 0:
                occurrences.append(position)
                cursor = position + 1
            if occurrences:
                nearest = min(occurrences, key=lambda position: abs(position - src.evidence_start))
                src.evidence_start = nearest
                src.evidence_end = nearest + len(src.evidence_quote)

    def verify_evidence_quote(
        self,
        question: GeneratedQuestion,
        context_chunks_map: Dict[uuid.UUID, DocumentChunk],
    ) -> Tuple[bool, Optional[str]]:
        """Strictly verifies that sources belong to context chunks and quote matches character-by-character."""
        if not question.sources:
            return False, "Câu hỏi không có nguồn trích dẫn (sources)."

        for src in question.sources:
            chunk = context_chunks_map.get(src.chunk_id)
            if not chunk:
                return False, f"chunk_id {src.chunk_id} không nằm trong context đã gửi cho mô hình."

            allowed = getattr(chunk, "generation_allowed_ranges", None)
            if allowed is not None and not any(left <= src.evidence_start and src.evidence_end <= right
                                               for left, right in allowed):
                return False, "Nguồn thuộc mục lục hoặc câu hỏi/bài tập có sẵn, không dùng để sinh câu hỏi mới."

            # Check bounds
            if src.evidence_start < 0 or src.evidence_end > len(chunk.content):
                return False, (
                    f"Khoảng offset [{src.evidence_start}:{src.evidence_end}] "
                    f"vượt quá độ dài đoạn nguồn ({len(chunk.content)} ký tự)."
                )

            # Character-exact matching
            actual_slice = chunk.content[src.evidence_start:src.evidence_end]
            if actual_slice != src.evidence_quote:
                return False, (
                    f"Trích dẫn evidence_quote không khớp chính xác từng ký tự với nguồn tại offset [{src.evidence_start}:{src.evidence_end}]."
                )

        return True, None

    def normalize_stem(self, stem: str) -> str:
        s = stem.lower().strip()
        # Remove punctuation except blank marker
        s = re.sub(r"[^\w\s_]", "", s)
        s = re.sub(r"\s+", " ", s)
        return s

    async def check_duplicate_questions(
        self,
        new_questions: List[GeneratedQuestion],
        existing_stems: List[str],
        similarity_threshold: float = 0.85,
    ) -> List[bool]:
        """Flags questions that duplicate existing stems using normalized text and embedding cosine similarity."""
        flags: List[bool] = [False] * len(new_questions)
        if not existing_stems and len(new_questions) <= 1:
            return flags

        # 1. Exact normalized match check
        norm_existing = {self.normalize_stem(s) for s in existing_stems}
        seen_in_batch = set()

        for idx, q in enumerate(new_questions):
            n_stem = self.normalize_stem(q.stem)
            if n_stem in norm_existing or n_stem in seen_in_batch:
                flags[idx] = True
            seen_in_batch.add(n_stem)

        if all(flags):
            return flags

        # Cache is scoped to this verifier/job, never across teachers or jobs.
        all_stems = existing_stems + [q.stem for q in new_questions]
        try:
            missing = {}
            for stem in all_stems:
                key = self.normalize_stem(stem)
                if key not in self._embedding_cache:
                    missing.setdefault(key, stem)
            if missing:
                vectors = await self.client_ai.get_embeddings_batch(list(missing.values()))
                if len(vectors) != len(missing) or any(not vector for vector in vectors):
                    raise ValueError("Incomplete embedding result")
                self._embedding_cache.update(zip(missing, vectors))
            embeddings = [self._embedding_cache[self.normalize_stem(stem)] for stem in all_stems]
            existing_emb = embeddings[:len(existing_stems)]
            new_emb = embeddings[len(existing_stems):]

            def cosine_sim(v1: List[float], v2: List[float]) -> float:
                dot = sum(a * b for a, b in zip(v1, v2))
                norm1 = math.sqrt(sum(a * a for a in v1)) or 1.0
                norm2 = math.sqrt(sum(b * b for b in v2)) or 1.0
                return dot / (norm1 * norm2)

            for i, n_vec in enumerate(new_emb):
                if flags[i]:
                    continue
                # Compare against existing
                for e_vec in existing_emb:
                    if cosine_sim(n_vec, e_vec) >= similarity_threshold:
                        flags[i] = True
                        break
                # Compare against earlier items in same batch
                if not flags[i]:
                    for j in range(i):
                        if not flags[j] and cosine_sim(n_vec, new_emb[j]) >= similarity_threshold:
                            flags[i] = True
                            break
        except Exception:
            raise DuplicateCheckError() from None

        return flags


evidence_verifier = EvidenceVerifier()
