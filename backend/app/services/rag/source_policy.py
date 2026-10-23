"""Restrict generation to lesson prose, preserving immutable chunk offsets.

Chapter/review detection is conservative and text based, not an OCR or pedagogical classifier.
Apply to the full document before retrieval so a review section crossing chunks stays excluded.
"""
import re

CHAPTER = re.compile(r"(?m)^\s*(?:CHƯƠNG|CHAPTER)\s+(\d+)[.:]?\s*([^\n]*)")
REVIEW = re.compile(
    r"(?im)^\s*(?:\d+(?:\.\d+)*\.?\s*)?"
    r"(?:câu hỏi ôn tập(?:\s+và bài tập)?|bài tập(?:\s+ôn tập)?|review questions|exercises)\s*[:.]?\s*$")


def analyze_sources(chunks):
    ordered = sorted(chunks, key=lambda chunk: chunk.chunk_index)
    if not ordered:
        return {}
    size = max(chunk.char_start + len(chunk.content) for chunk in ordered)
    text_chars = [" "] * size
    for chunk in ordered:
        text_chars[chunk.char_start:chunk.char_start + len(chunk.content)] = chunk.content
    text = "".join(text_chars)
    chapters, seen = [], set()
    for match in CHAPTER.finditer(text):
        if re.search(r"\.{3,}", match.group()) or match.group(1) in seen:
            continue
        seen.add(match.group(1))
        chapters.append((match.start(), match.group(1), match.group().strip()))
    excluded = []
    if chapters and re.search(r"mục lục|table of contents", text[:chapters[0][0]], re.I):
        excluded.append((0, chapters[0][0]))
    for match in REVIEW.finditer(text):
        end = next((position for position, _, _ in chapters if position > match.start()), size)
        excluded.append((match.start(), end))
    policy = {}
    for chunk in ordered:
        begin, end = chunk.char_start, chunk.char_start + len(chunk.content)
        ranges = [(begin, end)]
        for left, right in excluded:
            updated = []
            for a, b in ranges:
                if right <= a or left >= b:
                    updated.append((a, b))
                else:
                    if a < left:
                        updated.append((a, left))
                    if right < b:
                        updated.append((right, b))
            ranges = updated
        ranges = [(a, b) for a, b in ranges if text[a:b].strip()]
        center = (ranges[0][0] + ranges[0][1]) // 2 if ranges else begin
        chapter = next(((number, title) for position, number, title in reversed(chapters)
                        if position <= center), ("unclassified", ""))
        policy[chunk.id] = {
            "generation_allowed_ranges": [(a - begin, b - begin) for a, b in ranges],
            "chapter_id": chapter[0], "chapter_title": chapter[1],
        }
    return policy
