import re
from typing import List
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.services.rag.source_policy import analyze_sources


class TopicPlanner:
    """Plans multiple topic search queries across the document.

    Ensures broad retrieval covering the beginning, middle, and end of the document.
    """

    def plan_topics(
        self,
        document: Document,
        chunks: List[DocumentChunk],
        max_queries: int = 8,
    ) -> List[str]:
        if not chunks:
            return [document.title]

        # Case 1: Short document with 1 chunk
        if len(chunks) == 1:
            first_chunk_text = chunks[0].content[:200].strip()
            # Clean newlines
            first_chunk_clean = re.sub(r"\s+", " ", first_chunk_text)
            queries = [
                document.title,
                f"{document.title} - {first_chunk_clean[:80]}",
            ]
            return list(dict.fromkeys([q for q in queries if q.strip()]))

        policy = analyze_sources(chunks)
        chapter_titles = list(dict.fromkeys(item["chapter_title"] for item in policy.values()
                                           if item["chapter_title"] and item["generation_allowed_ranges"]))
        if chapter_titles:
            count = min(len(chapter_titles), max(1, max_queries - 1))
            indices = [round(i * (len(chapter_titles) - 1) / max(1, count - 1)) for i in range(count)]
            return [document.title] + [chapter_titles[i] for i in indices]

        # Case 2: Multi-chunk document without explicit chapter headings
        queries = [document.title]

        # Sample chunks across the document (stratified sampling)
        count = max(1, max_queries - 1)
        sampled_indices = [round(i * (len(chunks) - 1) / max(1, count - 1)) for i in range(count)]

        for idx in sampled_indices:
            chunk = chunks[idx]
            # Extract first sentence or title-like line from chunk
            lines = [l.strip() for l in chunk.content.split("\n") if l.strip()]
            if lines:
                candidate_line = lines[0]
                # If too long, truncate
                if len(candidate_line) > 100:
                    candidate_line = candidate_line[:100]
                queries.append(candidate_line)

        # Deduplicate while preserving order
        unique_queries = list(dict.fromkeys(queries))
        return unique_queries[:max_queries]


topic_planner = TopicPlanner()
