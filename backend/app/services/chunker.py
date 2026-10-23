import re
import hashlib
from typing import List, Tuple, Optional
from dataclasses import dataclass

from app.services.extractor import PageTextSpan


@dataclass
class ChunkResult:
    chunk_index: int
    content: str
    token_count: int
    token_count_is_estimate: bool
    page_start: Optional[int]
    page_end: Optional[int]
    char_start: int
    char_end: int
    content_sha256: str


def estimate_token_count(text: str) -> int:
    """Heuristic: 1 token ≈ 3.5 characters per SRS v1.4 / Architecture v1.3."""
    if not text:
        return 0
    return max(1, int(round(len(text) / 3.5)))


def find_page_for_char(char_pos: int, page_spans: List[PageTextSpan]) -> Optional[int]:
    if not page_spans:
        return None
    for span in page_spans:
        if span.char_start <= char_pos < span.char_end:
            return span.page_number
    # Edge case: exactly at the end
    if char_pos >= page_spans[-1].char_end:
        return page_spans[-1].page_number
    return page_spans[0].page_number


def split_text_hierarchical(
    raw_text: str,
    target_tokens: int = 800,
    overlap_tokens: int = 150,
    page_spans: Optional[List[PageTextSpan]] = None,
) -> List[ChunkResult]:
    """Hierarchical chunking (Paragraph -> Sentence -> Word).

    Preserves exact Unicode character offsets so that:
        raw_text[char_start:char_end] == chunk.content
    Documents shorter than target_tokens result in exactly 1 chunk.
    """
    if not raw_text:
        return []

    page_spans = page_spans or []
    total_tokens = estimate_token_count(raw_text)

    # Rule: Short documents remain a single chunk (eliminate >= 3 chunks rule)
    if total_tokens <= target_tokens:
        c_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        p_start = find_page_for_char(0, page_spans)
        p_end = find_page_for_char(max(0, len(raw_text) - 1), page_spans)
        return [
            ChunkResult(
                chunk_index=0,
                content=raw_text,
                token_count=total_tokens,
                token_count_is_estimate=True,
                page_start=p_start,
                page_end=p_end,
                char_start=0,
                char_end=len(raw_text),
                content_sha256=c_sha,
            )
        ]

    # Target character lengths from tokens
    target_chars = int(target_tokens * 3.5)
    overlap_chars = int(overlap_tokens * 3.5)

    # 1. Break text into atomic text spans (paragraphs or sentences) with exact offsets
    # Regex find paragraph breaks
    para_spans: List[Tuple[int, int]] = []
    current_idx = 0
    # Split on double newline or newline
    pattern = re.compile(r"\n\s*\n")
    for match in pattern.finditer(raw_text):
        m_start, m_end = match.span()
        if m_start > current_idx:
            para_spans.append((current_idx, m_start))
        current_idx = m_end
    if current_idx < len(raw_text):
        para_spans.append((current_idx, len(raw_text)))

    # If paragraph is too large, break down to sentences
    atom_spans: List[Tuple[int, int]] = []
    sentence_pattern = re.compile(r"([.?!;:\n]+(?:\s+|$))")

    for p_start, p_end in para_spans:
        p_text = raw_text[p_start:p_end]
        if len(p_text) <= target_chars:
            atom_spans.append((p_start, p_end))
        else:
            # Sub-split paragraph into sentences
            s_idx = p_start
            for s_match in sentence_pattern.finditer(p_text):
                sm_start = p_start + s_match.start()
                sm_end = p_start + s_match.end()
                if sm_end > s_idx:
                    atom_spans.append((s_idx, sm_end))
                s_idx = sm_end
            if s_idx < p_end:
                atom_spans.append((s_idx, p_end))

    # Fallback: If any atom is still larger than target_chars, break by words/whitespace
    refined_atoms: List[Tuple[int, int]] = []
    word_pattern = re.compile(r"(\s+)")
    for a_start, a_end in atom_spans:
        a_text = raw_text[a_start:a_end]
        if len(a_text) <= target_chars:
            refined_atoms.append((a_start, a_end))
        else:
            w_idx = a_start
            for w_match in word_pattern.finditer(a_text):
                wm_start = a_start + w_match.start()
                wm_end = a_start + w_match.end()
                if wm_start - w_idx >= target_chars // 2:
                    refined_atoms.append((w_idx, wm_start))
                    w_idx = wm_end
            if w_idx < a_end:
                refined_atoms.append((w_idx, a_end))

    if not refined_atoms:
        refined_atoms = [(0, len(raw_text))]

    # 2. Window grouping with overlap
    chunks: List[ChunkResult] = []
    atom_count = len(refined_atoms)
    current_atom_idx = 0
    chunk_idx = 0

    while current_atom_idx < atom_count:
        c_start = refined_atoms[current_atom_idx][0]
        end_atom_idx = current_atom_idx
        c_end = refined_atoms[end_atom_idx][1]

        while end_atom_idx < atom_count:
            next_end = refined_atoms[end_atom_idx][1]
            chunk_str = raw_text[c_start:next_end]
            if len(chunk_str) > target_chars and end_atom_idx > current_atom_idx:
                break
            c_end = next_end
            end_atom_idx += 1

        chunk_content = raw_text[c_start:c_end]
        t_count = estimate_token_count(chunk_content)
        c_sha = hashlib.sha256(chunk_content.encode("utf-8")).hexdigest()
        p_start = find_page_for_char(c_start, page_spans)
        p_end = find_page_for_char(max(c_start, c_end - 1), page_spans)

        chunks.append(
            ChunkResult(
                chunk_index=chunk_idx,
                content=chunk_content,
                token_count=t_count,
                token_count_is_estimate=True,
                page_start=p_start,
                page_end=p_end,
                char_start=c_start,
                char_end=c_end,
                content_sha256=c_sha,
            )
        )
        chunk_idx += 1

        if end_atom_idx >= atom_count:
            break

        # Calculate overlap step: step backwards from end_atom_idx until accumulated overlap chars ~ overlap_chars
        back_idx = end_atom_idx - 1
        accum_overlap = 0
        while back_idx > current_atom_idx:
            accum_overlap += refined_atoms[back_idx][1] - refined_atoms[back_idx][0]
            if accum_overlap >= overlap_chars:
                break
            back_idx -= 1

        if back_idx <= current_atom_idx:
            current_atom_idx = current_atom_idx + 1
        else:
            current_atom_idx = back_idx

    return chunks
