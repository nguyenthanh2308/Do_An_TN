from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass
from app.services.chroma import RetrievedCandidate
from app.services.chunker import estimate_token_count


class TokenBudgetError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class TokenBudgetUnverifiedError(TokenBudgetError):
    def __init__(self, message: str = "Không thể xác minh giới hạn token tương thích với mô hình trong cấu hình."):
        super().__init__("TOKEN_BUDGET_UNVERIFIED", message)


@dataclass
class TokenBudgetAllocation:
    system_prompt_tokens: int
    schema_instructions_tokens: int
    available_context_tokens: int
    reserved_completion_tokens: int
    safety_headroom_tokens: int
    max_total_tokens: int


class TokenBudgetManager:
    """Manages dynamic token budget for LLM prompt generation."""

    def __init__(
        self,
        max_total_tokens: int = 32000,
        system_prompt_tokens: int = 500,
        schema_instructions_tokens: int = 500,
        reserved_completion_tokens: int = 2500,
        safety_headroom_tokens: int = 1000,
    ):
        self.max_total_tokens = max_total_tokens
        self.system_prompt_tokens = system_prompt_tokens
        self.schema_instructions_tokens = schema_instructions_tokens
        self.reserved_completion_tokens = reserved_completion_tokens
        self.safety_headroom_tokens = safety_headroom_tokens

    def get_budget_allocation(self) -> TokenBudgetAllocation:
        if self.max_total_tokens <= 0:
            raise TokenBudgetUnverifiedError()

        overhead = (
            self.system_prompt_tokens
            + self.schema_instructions_tokens
            + self.reserved_completion_tokens
            + self.safety_headroom_tokens
        )

        if overhead >= self.max_total_tokens:
            raise TokenBudgetUnverifiedError("Cấu hình overhead vượt quá tổng token cho phép của mô hình.")

        available_context = self.max_total_tokens - overhead

        return TokenBudgetAllocation(
            system_prompt_tokens=self.system_prompt_tokens,
            schema_instructions_tokens=self.schema_instructions_tokens,
            available_context_tokens=available_context,
            reserved_completion_tokens=self.reserved_completion_tokens,
            safety_headroom_tokens=self.safety_headroom_tokens,
            max_total_tokens=self.max_total_tokens,
        )

    def select_context_chunks(
        self,
        candidates: List[RetrievedCandidate],
        max_context_tokens: Optional[int] = None,
    ) -> Tuple[List[RetrievedCandidate], int]:
        """Greedily selects ranked candidates within the available context token budget.

        Does NOT arbitrarily fix the count to 6 chunks, and NEVER silently cuts
        a chunk in half (preserves whole chunk integrity for evidence quote offsets).
        """
        budget = self.get_budget_allocation()
        limit = min(max_context_tokens, budget.available_context_tokens) if max_context_tokens is not None else budget.available_context_tokens

        document_groups = {}
        for candidate in candidates:
            key = str(candidate.metadata.get("document_id", "legacy"))
            document_groups.setdefault(key, []).append(candidate)
        if len(document_groups) > 1:
            return self._select_document_balanced(document_groups, limit)

        selected: List[RetrievedCandidate] = []
        accumulated_tokens = 0

        # Round-robin chapter groups: a high-scoring chapter must not monopolize the window.
        # Ranking inside each group remains cosine based; no arbitrary minimum chunk count.
        groups = {}
        for candidate in candidates:
            groups.setdefault(candidate.metadata.get("chapter_id", "unclassified"), []).append(candidate)
        ordered = [group[index] for index in range(max((len(group) for group in groups.values()), default=0))
                   for group in groups.values() if index < len(group)]
        for cand in ordered:
            cand_tokens = estimate_token_count(cand.content)
            if accumulated_tokens + cand_tokens <= limit:
                selected.append(cand)
                accumulated_tokens += cand_tokens
            # Skip oversized candidates rather than exceeding the total budget or
            # blocking smaller, relevant candidates later in the ranked groups.

        return selected, accumulated_tokens


    def _select_document_balanced(self, groups, limit):
        """Reserve one whole source per document, then rotate documents and chapters."""
        costs = {candidate.chunk_id: estimate_token_count(candidate.content)
                 for group in groups.values() for candidate in group}
        minimums = {key: min(costs[candidate.chunk_id] for candidate in group)
                    for key, group in groups.items()}
        if sum(minimums.values()) > limit:
            raise TokenBudgetError(
                "MULTI_DOCUMENT_BUDGET_TOO_SMALL",
                "Ngân sách ngữ cảnh không đủ để giữ ít nhất một phân đoạn nguyên vẹn của mỗi học liệu đã chọn.",
            )
        selected, selected_ids, used = [], set(), 0
        reserved = sum(minimums.values())
        for key, group in groups.items():
            reserved -= minimums[key]
            ranked = sorted(group, key=lambda item: item.cosine_similarity, reverse=True)
            candidate = next(item for item in ranked if used + costs[item.chunk_id] + reserved <= limit)
            selected.append(candidate)
            selected_ids.add(candidate.chunk_id)
            used += costs[candidate.chunk_id]

        # A document with many chapters receives one turn, just like a short document.
        # Once a short document is exhausted its unused share is available to others.
        ordered_groups = []
        for group in groups.values():
            chapters = {}
            for candidate in sorted(group, key=lambda item: item.cosine_similarity, reverse=True):
                chapters.setdefault(candidate.metadata.get("chapter_id", "unclassified"), []).append(candidate)
            ordered_groups.append([
                chapter[index]
                for index in range(max((len(items) for items in chapters.values()), default=0))
                for chapter in chapters.values() if index < len(chapter)
            ])
        for index in range(max((len(group) for group in ordered_groups), default=0)):
            for group in ordered_groups:
                if index >= len(group):
                    continue
                candidate = group[index]
                if candidate.chunk_id in selected_ids or used + costs[candidate.chunk_id] > limit:
                    continue
                selected.append(candidate)
                selected_ids.add(candidate.chunk_id)
                used += costs[candidate.chunk_id]
        return selected, used


token_budget_manager = TokenBudgetManager()
