"""Intelligent text chunking service for structured documents."""

import hashlib
import re
import uuid
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.exceptions import ChunkingError
from app.schemas.chunk import ChunkingConfig, TextChunk
from app.schemas.document import DocumentParseResponse, DocumentSegment, SegmentType

# Vietnamese sentence boundary: end punctuation (or newline) followed by whitespace
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.?!…\n])\s+")
_TOKENS_PER_WORD = 1.25


def _words_to_tokens(word_count: int) -> int:
    """Estimate token count from a whitespace-separated word count."""
    if word_count <= 0:
        return 0
    return max(1, int(word_count * _TOKENS_PER_WORD) + 1)


class IntelligentTextChunker:
    """Document-aware intelligent text chunker.
    
    Splits document segments into structured chunks respecting:
    - Headings as atomic context anchors.
    - Paragraphs split by sentence boundaries with configurable overlap.
    - Tables chunked by rows while always preserving table headers.
    - Page mapping, segment metadata, and max token constraints.
    - Document isolation (never mixes content across documents).
    """

    def __init__(self, config: Optional[ChunkingConfig] = None) -> None:
        if config is None:
            self.config = ChunkingConfig(
                chunk_size=settings.CHUNK_SIZE,
                chunk_overlap=settings.CHUNK_OVERLAP,
                min_chunk_size=settings.MIN_CHUNK_SIZE,
                max_tokens=settings.CHUNK_MAX_TOKENS,
                merge_tail_below=settings.CHUNK_MERGE_TAIL_BELOW,
            )
        else:
            self.config = config

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Estimate token count for Vietnamese text (~1.2 - 1.3 tokens per whitespace-separated word)."""
        return _words_to_tokens(len(text.split()))

    @staticmethod
    def generate_document_id(filename: str, content_hash_seed: Optional[str] = None) -> str:
        """Generate a deterministic or unique document identifier."""
        if content_hash_seed:
            digest = hashlib.sha256(f"{filename}_{content_hash_seed}".encode("utf-8")).hexdigest()[:16]
            return f"doc_{digest}"
        return f"doc_{uuid.uuid4().hex[:16]}"

    @classmethod
    def document_id_from_content(cls, filename: str, content: bytes) -> str:
        """Deterministic document id derived from the filename and a SHA-256 of the file bytes."""
        return cls.generate_document_id(filename, hashlib.sha256(content).hexdigest())

    def chunk_document(
        self,
        document: DocumentParseResponse,
        document_id: Optional[str] = None,
    ) -> List[TextChunk]:
        """Split a full DocumentParseResponse into structured TextChunks."""
        try:
            doc_id = document_id or self.generate_document_id(document.filename)
            chunks: List[TextChunk] = []
            chunk_counter = 0

            for segment in document.segments:
                seg_chunks = self.chunk_segment(
                    segment=segment,
                    document_id=doc_id,
                    filename=document.filename,
                    start_index=chunk_counter,
                )
                chunks.extend(seg_chunks)
                chunk_counter += len(seg_chunks)

            return chunks
        except Exception as e:
            raise ChunkingError(f"Failed to chunk document '{document.filename}': {str(e)}") from e

    def _make_chunk(
        self,
        *,
        text: str,
        content_type: str,
        index: int,
        document_id: str,
        filename: str,
        page: Optional[int],
        metadata: Dict[str, Any],
        table_header: Optional[List[str]] = None,
    ) -> TextChunk:
        """Build a TextChunk with a fresh UUID and an estimated token count."""
        return TextChunk(
            chunk_id=str(uuid.uuid4()),
            document_id=document_id,
            filename=filename,
            page=page,
            chunk_index=index,
            content_type=content_type,
            text=text,
            token_count=self.estimate_tokens(text),
            table_header=table_header,
            metadata=metadata,
        )

    def _exceeds_limits(self, text: str) -> bool:
        """True when text is larger than the configured character or token ceiling."""
        return len(text) > self.config.chunk_size or self.estimate_tokens(text) > self.config.max_tokens

    def chunk_segment(
        self,
        segment: DocumentSegment,
        document_id: str,
        filename: str,
        start_index: int = 0,
    ) -> List[TextChunk]:
        """Chunk an individual DocumentSegment according to its type and structure."""
        base_meta = {
            "source": segment.source,
            "confidence": segment.confidence,
            "bbox": segment.bbox,
            "layout_type": segment.layout_type,
            "sheet_name": segment.sheet_name,
            **segment.metadata,
        }
        clean_text = segment.text.strip()

        # 1. Table or Sheet handling: Row-based splitting with preserved headers
        if segment.segment_type in (SegmentType.TABLE, SegmentType.SHEET) or segment.layout_type == "table":
            if segment.table_data and len(segment.table_data) > 0:
                return self._chunk_table_data(
                    table_data=segment.table_data,
                    document_id=document_id,
                    filename=filename,
                    page=segment.page,
                    sheet_name=segment.sheet_name,
                    base_meta=base_meta,
                    start_index=start_index,
                )
            if clean_text:
                return self._chunk_plain_text(
                    text=clean_text,
                    content_type="table",
                    document_id=document_id,
                    filename=filename,
                    page=segment.page,
                    base_meta=base_meta,
                    start_index=start_index,
                )

        # 2. Headings stay atomic when they fit (oversize ones fall through to plain splitting)
        # 3. Regular paragraph / plain text
        if not clean_text:
            return []

        content_type = "heading" if segment.layout_type == "heading" else (segment.layout_type or "paragraph")
        return self._chunk_plain_text(
            text=clean_text,
            content_type=content_type,
            document_id=document_id,
            filename=filename,
            page=segment.page,
            base_meta=base_meta,
            start_index=start_index,
        )

    def _chunk_table_data(
        self,
        table_data: List[List[Any]],
        document_id: str,
        filename: str,
        page: Optional[int],
        sheet_name: Optional[str],
        base_meta: Dict[str, Any],
        start_index: int,
    ) -> List[TextChunk]:
        """Split a 2D table into chunks of rows while retaining the header on every chunk."""
        if not table_data:
            return []

        raw_header = table_data[0]
        header_cols = [str(col).strip() if col is not None else "" for col in raw_header]
        headers = [h if h else f"Cột_{i+1}" for i, h in enumerate(header_cols)]
        rows = table_data[1:]

        chunks: List[TextChunk] = []

        def emit(text: str, row_count: int) -> None:
            chunks.append(
                self._make_chunk(
                    text=text,
                    content_type="table",
                    index=start_index + len(chunks),
                    document_id=document_id,
                    filename=filename,
                    page=page,
                    metadata={**base_meta, "row_count": row_count},
                    table_header=headers,
                )
            )

        title = f"Bảng ({sheet_name or 'Dữ liệu'}):"
        if not rows:
            emit(f"{title}\n| {' | '.join(headers)} |", 0)
            return chunks

        header_line = "| " + " | ".join(headers) + " |"
        separator_line = "| " + " | ".join(["---"] * len(headers)) + " |"
        prefix = f"{title}\n{header_line}\n{separator_line}"

        current_rows: List[str] = []
        current_char_len = len(prefix)

        for row in rows:
            cells = [str(cell).strip() if cell is not None else "" for cell in row]
            if len(cells) < len(headers):
                cells.extend([""] * (len(headers) - len(cells)))
            row_line = "| " + " | ".join(cells[:len(headers)]) + " |"
            row_len = len(row_line) + 1

            # Check both character size limit and estimated token limit
            tentative_text = prefix + "\n" + "\n".join(current_rows + [row_line])
            tentative_tokens = self.estimate_tokens(tentative_text)

            if current_rows and (
                current_char_len + row_len > self.config.chunk_size
                or tentative_tokens > self.config.max_tokens
            ):
                emit(prefix + "\n" + "\n".join(current_rows), len(current_rows))
                current_rows = [row_line]
                current_char_len = len(prefix) + row_len
            else:
                current_rows.append(row_line)
                current_char_len += row_len

        if current_rows:
            emit(prefix + "\n" + "\n".join(current_rows), len(current_rows))

        return chunks

    def _chunk_plain_text(
        self,
        text: str,
        content_type: str,
        document_id: str,
        filename: str,
        page: Optional[int],
        base_meta: Dict[str, Any],
        start_index: int,
    ) -> List[TextChunk]:
        """Split plain text using sentence boundaries, token limits, and overlap.

        No sentence is ever discarded: fragments shorter than ``min_chunk_size`` are merged
        into a neighbouring chunk instead of being dropped.
        """
        clean_text = text.strip()
        if not clean_text:
            return []

        chunks: List[TextChunk] = []

        def emit(chunk_text: str) -> None:
            chunks.append(
                self._make_chunk(
                    text=chunk_text,
                    content_type=content_type,
                    index=start_index + len(chunks),
                    document_id=document_id,
                    filename=filename,
                    page=page,
                    metadata=base_meta,
                )
            )

        if not self._exceeds_limits(clean_text):
            emit(clean_text)
            return chunks

        sentences = [s.strip() for s in _SENTENCE_BOUNDARY.split(clean_text) if s.strip()] or [clean_text]

        current: List[str] = []  # sentences of the chunk being built
        new_from = 0  # current[:new_from] is overlap that was already emitted with the previous chunk
        current_length = 0

        for sentence in sentences:
            # A single sentence beyond the limits is hard-split by words
            if self._exceeds_limits(sentence):
                carry = ""
                if current[new_from:]:
                    full_text = " ".join(current)
                    if len(full_text) >= self.config.min_chunk_size:
                        emit(full_text)
                    else:
                        # Too short to stand alone: merge it into the oversize sentence instead of dropping it
                        carry = " ".join(current[new_from:])
                current, new_from, current_length = [], 0, 0
                for sub in self._hard_split_text(f"{carry} {sentence}".strip()):
                    emit(sub)
                continue

            sentence_len = len(sentence) + (1 if current else 0)
            overflow = (
                current_length + sentence_len > self.config.chunk_size
                or self.estimate_tokens(" ".join(current + [sentence])) > self.config.max_tokens
            )

            if current and overflow:
                full_text = " ".join(current)
                if len(full_text) >= self.config.min_chunk_size:
                    emit(full_text)
                    overlap = self._tail_overlap(current)
                    current = overlap + [sentence]
                    new_from = len(overlap)
                    current_length = len(" ".join(current))
                    continue
                # Too short to stand alone: keep accumulating rather than discarding it

            current.append(sentence)
            current_length += sentence_len

        if current[new_from:]:
            full_text = " ".join(current)
            tail_text = " ".join(current[new_from:])
            keep_separate = len(full_text) >= self.config.min_chunk_size and not (
                chunks and len(tail_text) < self.config.merge_tail_below
            )
            if keep_separate or not chunks:
                emit(full_text)
            else:
                # Short tail (below min_chunk_size or merge_tail_below): append only its
                # non-overlapping part to the previous chunk
                last = chunks[-1]
                last.text = f"{last.text} {tail_text}"
                last.token_count = self.estimate_tokens(last.text)

        return chunks

    def _tail_overlap(self, sentences: List[str]) -> List[str]:
        """Trailing sentences of a finished chunk that fit in ``chunk_overlap`` characters."""
        overlap: List[str] = []
        overlap_len = 0
        for s in reversed(sentences):
            if overlap_len + len(s) + 1 > self.config.chunk_overlap:
                break
            overlap.insert(0, s)
            overlap_len += len(s) + 1
        return overlap

    def _hard_split_text(self, text: str) -> List[str]:
        """Split a long text by word boundaries when sentences exceed chunk_size or max_tokens."""
        words = text.split()
        if not words:
            return []

        sub_chunks: List[str] = []
        current_words: List[str] = []
        current_len = 0

        for w in words:
            w_len = len(w) + (1 if current_words else 0)
            tentative_tokens = _words_to_tokens(len(current_words) + 1)

            if (current_len + w_len > self.config.chunk_size or tentative_tokens > self.config.max_tokens) and current_words:
                sub_chunks.append(" ".join(current_words))
                current_words = [w]
                current_len = len(w)
            else:
                current_words.append(w)
                current_len += w_len

        if current_words:
            sub_chunks.append(" ".join(current_words))

        return sub_chunks
