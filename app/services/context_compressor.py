"""Contextual compression of retrieved evidence before answer generation (Milestone 06).

Each evidence chunk is split into small units (sentences for prose, rows for tables). The cross-encoder
reranker scores every unit against the question and the sub-queries that retrieved the chunk, and only the
units that score at least ``threshold`` (plus the ``min_keep_units`` best ones) are sent to the LLM. Table
titles and header rows are always kept so the remaining rows stay interpretable.

The compressed text is used only in the generation prompt; citations and returned evidence keep the original
chunk text. If scoring fails, the chunk is sent uncompressed: the answer stays correct, only larger.
"""

import logging
import re
from typing import Callable, List, Optional, Sequence, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)

Scorer = Callable[[List[Tuple[str, str]]], List[float]]

# Split only after sentence punctuation or at blank lines. Single line breaks are not boundaries: text
# extracted from PDFs breaks lines inside sentences and between a table label and its values.
_SENTENCE_BREAK = re.compile(r"(?<=[.?!…])\s+|\n\s*\n")
# A piece ending in a list number ("7.", "II.", "a.") belongs to the item that follows it.
_TRAILING_LIST_MARKER = re.compile(r"(?:^|\s)(?:\d{1,2}|[IVX]{1,4}|[a-zđ])\.$")
_TABLE_SEPARATOR = re.compile(r"^\|(\s*-{3,}\s*\|)+$")
_MIN_UNIT_CHARS = 25  # shorter pieces ("Điều 1.", "TP.") are merged into the following sentence
_GAP_MARKER = " … "


def _prose_spans(text: str) -> List[Tuple[int, int]]:
    """Split prose into sentence spans (start, end) over ``text``; very short pieces join the next one."""
    spans: List[Tuple[int, int]] = []
    start = 0
    for match in _SENTENCE_BREAK.finditer(text):
        if text[start:match.start()].strip():
            spans.append((start, match.start()))
        start = match.end()
    if text[start:].strip():
        spans.append((start, len(text)))

    merged: List[Tuple[int, int]] = []
    for span in spans:
        previous = text[merged[-1][0]:merged[-1][1]].strip() if merged else ""
        if merged and (len(previous) < _MIN_UNIT_CHARS or _TRAILING_LIST_MARKER.search(previous)):
            merged[-1] = (merged[-1][0], span[1])
        else:
            merged.append(span)
    return merged


class ContextCompressor:
    """Keeps only the parts of each evidence chunk that the reranker finds relevant to the queries."""

    def __init__(
        self,
        scorer: Scorer,
        threshold: float,
        min_keep_units: int,
        min_chunk_chars: int,
    ) -> None:
        self.scorer = scorer
        self.threshold = threshold
        self.min_keep_units = max(1, min_keep_units)
        self.min_chunk_chars = min_chunk_chars

    def _keep_mask(self, queries: Sequence[str], units: List[str]) -> List[bool]:
        pairs = [(query, unit) for query in queries for unit in units]
        scores = self.scorer(pairs)
        best = [max(scores[q * len(units) + i] for q in range(len(queries))) for i in range(len(units))]
        top = set(sorted(range(len(units)), key=lambda i: best[i], reverse=True)[: self.min_keep_units])
        return [i in top or best[i] >= self.threshold for i in range(len(units))]

    def compress(self, queries: Sequence[str], text: str) -> str:
        """Return ``text`` reduced to the units relevant to any of ``queries``."""
        queries = [q for q in dict.fromkeys(q.strip() for q in queries if q) if q]
        if not queries or len(text) < self.min_chunk_chars:
            return text
        try:
            lines = text.split("\n")
            if len(lines) > 3 and _TABLE_SEPARATOR.match(lines[2].strip()):
                return self._compress_table(queries, lines) or text
            return self._compress_prose(queries, text)
        except Exception as exc:  # scoring is an optimisation: never lose evidence because of it
            logger.warning("Context compression failed (%s); sending the chunk uncompressed.", exc)
            return text

    def _compress_table(self, queries: Sequence[str], lines: List[str]) -> Optional[str]:
        header, rows = lines[:3], [line for line in lines[3:] if line.strip()]
        if len(rows) <= self.min_keep_units:
            return None
        # Score each row together with the column names, so values such as "40.000.000" carry their meaning.
        mask = self._keep_mask(queries, [f"{header[1]}\n{row}" for row in rows])
        return "\n".join(header + [row for row, keep in zip(rows, mask) if keep])

    def _compress_prose(self, queries: Sequence[str], text: str) -> str:
        spans = _prose_spans(text)
        if len(spans) <= self.min_keep_units:
            return text
        mask = self._keep_mask(queries, [text[s:e].strip() for s, e in spans])

        parts: List[str] = []
        previous_index: Optional[int] = None
        for index, ((start, end), keep) in enumerate(zip(spans, mask)):
            if not keep:
                continue
            if previous_index is not None:
                adjacent = previous_index == index - 1
                parts.append(text[spans[previous_index][1]:start] if adjacent else _GAP_MARKER)
            parts.append(text[start:end])
            previous_index = index
        return "".join(parts).strip()


def get_context_compressor() -> Optional[ContextCompressor]:
    """Build the compressor from settings, or return None when compression is disabled."""
    if not settings.RAG_ENABLE_CONTEXT_COMPRESSION:
        return None

    def rerank_pairs(pairs: List[Tuple[str, str]]) -> List[float]:
        from app.services.reranker_service import get_reranker_service

        return get_reranker_service().predict_pairs(pairs)

    return ContextCompressor(
        scorer=rerank_pairs,
        threshold=settings.RAG_COMPRESSION_THRESHOLD,
        min_keep_units=settings.RAG_COMPRESSION_MIN_KEEP_UNITS,
        min_chunk_chars=settings.RAG_COMPRESSION_MIN_CHUNK_CHARS,
    )
