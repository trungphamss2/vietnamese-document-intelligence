"""Layout processing service for structured document layout analysis.

Analyzes bounding boxes, restores reading order, classifies layout elements
(heading, paragraph, table, image), and reconstructs table structures.
"""

from typing import Any, Dict, List, Optional, Tuple
import re

from app.schemas.document import DocumentSegment, SegmentType
from app.services.ocr_engine import OCRLine, OCRResult

_UPPER_VI = "A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ"

# Heading patterns are case-sensitive on purpose (ordinary sentences such as "Hợp đồng này có hiệu lực..."
# must stay paragraphs). Only the article keyword of "Điều 1" / "Chương II" is matched case-insensitively.
_HEADING_PATTERNS = (
    re.compile(r"^(?i:ĐIỀU|CHƯƠNG|MỤC|PHẦN)\s+[0-9IVXLCDM]+\b"),
    re.compile(rf"^[0-9]+\.\s+[{_UPPER_VI}]"),
    re.compile(r"^(CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM|ĐỘC LẬP - TỰ DO - HẠNH PHÚC)"),
    re.compile(r"^(HỢP ĐỒNG|BIÊN BẢN|BÁO CÁO|QUY CHẾ|ĐỀ XUẤT|BẢNG BÁO GIÁ|BẢN TIN)"),
)
_NUMBERED_HEADING = _HEADING_PATTERNS[1]
_HEADING_MAX_CHARS = 80

_COLUMN_MARGIN = 30  # px tolerance around the page centre when splitting two columns
_TABLE_X_SEPARATION = 40  # px: cells of one table row start at clearly different x positions
_TABLE_MIN_CELLS = 3  # a row with at least this many cells is always a table row
_TABLE_SHORT_CELL_MAX_CHARS = 25  # a 2-cell row is a table only if one cell is short (label/value, amount...)


class LayoutProcessor:
    """Processes OCR lines or raw text blocks into structured layout segments."""

    @classmethod
    def process_ocr_page(
        cls,
        ocr_result: OCRResult,
        page_number: int,
        start_segment_id: int = 1,
        image_count: int = 0,
    ) -> Tuple[List[DocumentSegment], int]:
        """Convert OCR results of a single page into structured DocumentSegments.

        Args:
            ocr_result: OCRResult containing detected lines and bounding boxes.
            page_number: 1-based page number.
            start_segment_id: Current sequential segment ID.
            image_count: Number of images on the source page.

        Returns:
            Tuple of (list of DocumentSegments, next segment ID).
        """
        if not ocr_result.lines:
            # Empty page or no text detected
            empty_segment = DocumentSegment(
                segment_id=start_segment_id,
                segment_type=SegmentType.TEXT,
                page=page_number,
                text="",
                table_data=None,
                source="ocr",
                confidence=0.0,
                bbox=None,
                layout_type="unknown",
                words=[],
                metadata={
                    "page": page_number,
                    "requires_ocr": True,
                    "has_text": False,
                    "line_count": 0,
                    "image_count": image_count,
                    "char_count": 0,
                },
            )
            return [empty_segment], start_segment_id + 1

        # 1. Sort lines into natural reading order
        sorted_lines = cls._sort_reading_order(ocr_result.lines)

        # 2. Group lines into candidate regions (tables vs paragraphs/headings)
        regions = cls._group_regions(sorted_lines)

        segments: List[DocumentSegment] = []
        current_id = start_segment_id

        for region in regions:
            layout_type = region["type"]
            region_lines: List[OCRLine] = region["lines"]

            if not region_lines:
                continue

            # Compute bounding box enclosing all lines in region
            x_min = min(line.bbox[0] for line in region_lines)
            y_min = min(line.bbox[1] for line in region_lines)
            x_max = max(line.bbox[2] for line in region_lines)
            y_max = max(line.bbox[3] for line in region_lines)
            region_bbox = [round(x_min, 2), round(y_min, 2), round(x_max, 2), round(y_max, 2)]

            avg_conf = sum(line.confidence for line in region_lines) / len(region_lines)
            words_data = [line.to_dict() for line in region_lines]

            if layout_type == "table":
                # Reconstruct table rows and columns
                table_data, table_text = cls._reconstruct_table(region_lines)
                segment = DocumentSegment(
                    segment_id=current_id,
                    segment_type=SegmentType.TABLE,
                    page=page_number,
                    text=table_text,
                    table_data=table_data,
                    source="ocr",
                    confidence=round(avg_conf, 4),
                    bbox=region_bbox,
                    layout_type="table",
                    words=words_data,
                    metadata={
                        "page": page_number,
                        "row_count": len(table_data),
                        "col_count": max((len(r) for r in table_data), default=0),
                        "requires_ocr": False,
                        "has_text": True,
                        "image_count": image_count,
                    },
                )
            else:
                region_text = "\n".join(line.text for line in region_lines)
                segment = DocumentSegment(
                    segment_id=current_id,
                    segment_type=SegmentType.TEXT,
                    page=page_number,
                    text=region_text,
                    table_data=None,
                    source="ocr",
                    confidence=round(avg_conf, 4),
                    bbox=region_bbox,
                    layout_type=layout_type,
                    words=words_data,
                    metadata={
                        "page": page_number,
                        "char_count": len(region_text),
                        "requires_ocr": False,
                        "has_text": True,
                        "image_count": image_count,
                    },
                )

            segments.append(segment)
            current_id += 1

        return segments, current_id

    @classmethod
    def _sort_reading_order(cls, lines: List[OCRLine]) -> List[OCRLine]:
        """Sort lines respecting natural reading order (detecting 2-column if present)."""
        if len(lines) <= 1:
            return lines

        # Check for 2-column layout by inspecting x-coordinates
        min_x = min(line.bbox[0] for line in lines)
        max_x = max(line.bbox[2] for line in lines)
        mid_x = (min_x + max_x) / 2

        # A 2-column layout typically has clear left and right clusters
        left_lines = [line for line in lines if line.bbox[2] <= mid_x + _COLUMN_MARGIN]
        right_lines = [line for line in lines if line.bbox[0] >= mid_x - _COLUMN_MARGIN]

        # Narrow lines centred on the gutter (e.g. a page number) fit both clusters: they belong to neither
        in_both = {id(line) for line in left_lines} & {id(line) for line in right_lines}
        left_lines = [line for line in left_lines if id(line) not in in_both]
        right_lines = [line for line in right_lines if id(line) not in in_both]

        is_two_column = (
            len(left_lines) >= len(lines) * 0.25 and
            len(right_lines) >= len(lines) * 0.25 and
            (len(left_lines) + len(right_lines)) >= len(lines) * 0.6
        )

        if not is_two_column:
            return cls._sort_rows(lines)

        # Full-width lines (crossing or centred on the gutter) stay where they are and cut the page into
        # horizontal bands. A band is read left column then right column only when it really is two columns
        # of prose; a band of table cells (left and right cells of the same rows) is read row by row.
        # Treating the whole page as one pair of columns moved every full-width line between them (party
        # headers of a contract, an invoice title) below the columns.
        left_ids = {id(line) for line in left_lines}
        right_ids = {id(line) for line in right_lines}
        ordered: List[OCRLine] = []
        band: List[OCRLine] = []

        def flush_band() -> None:
            band_left = [l for l in band if id(l) in left_ids]
            band_right = [l for l in band if id(l) in right_ids]
            table_cells = cls._detect_table_line_indices(band)
            if band_left and band_right and len(table_cells) * 2 < len(band):
                ordered.extend(sorted(band_left, key=lambda l: (l.bbox[1], l.bbox[0])))
                ordered.extend(sorted(band_right, key=lambda l: (l.bbox[1], l.bbox[0])))
            else:
                ordered.extend(cls._sort_rows(band))
            band.clear()

        for line in sorted(lines, key=lambda l: (l.bbox[1], l.bbox[0])):
            if id(line) in left_ids or id(line) in right_ids:
                band.append(line)
            else:
                flush_band()
                ordered.append(line)
        flush_band()
        return ordered

    @classmethod
    def _sort_rows(cls, lines: List[OCRLine]) -> List[OCRLine]:
        """Single-column order: top to bottom, left to right within a line height tolerance."""
        if not lines:
            return []
        avg_height = sum(l.bbox[3] - l.bbox[1] for l in lines) / len(lines)
        tolerance = max(avg_height * 0.6, 8.0)

        def line_sort_key(line: OCRLine) -> Tuple[int, float]:
            y_bucket = int(line.bbox[1] / tolerance)
            return (y_bucket, line.bbox[0])

        return sorted(lines, key=line_sort_key)

    @classmethod
    def _group_regions(cls, sorted_lines: List[OCRLine]) -> List[Dict[str, Any]]:
        """Classify lines into headings, paragraphs, and tables."""
        if not sorted_lines:
            return []

        regions: List[Dict[str, Any]] = []
        current_region_type: Optional[str] = None
        current_lines: List[OCRLine] = []

        # Detect table clusters: lines that share overlapping y-intervals (multiple cells on same row)
        table_line_indices = cls._detect_table_line_indices(sorted_lines)

        for idx, line in enumerate(sorted_lines):
            line_type = "table" if idx in table_line_indices else cls._classify_single_line(line)

            if current_region_type is None:
                current_region_type = line_type
                current_lines.append(line)
            elif current_region_type == line_type:
                # Same type: group together unless heading
                if line_type == "heading":
                    # Headings are generally standalone segments
                    regions.append({"type": current_region_type, "lines": current_lines})
                    current_lines = [line]
                else:
                    current_lines.append(line)
            else:
                # Transition to new region
                regions.append({"type": current_region_type, "lines": current_lines})
                current_region_type = line_type
                current_lines = [line]

        if current_lines:
            regions.append({"type": current_region_type or "paragraph", "lines": current_lines})

        return regions

    @classmethod
    def _detect_table_line_indices(cls, lines: List[OCRLine]) -> set[int]:
        """Identify line indices that belong to table structures based on horizontal coexistence.

        A line is a table cell when other lines share its row (vertical overlap, clearly different x)
        and the row looks like a table: 3+ cells, or 2 cells where one is short (label/value pairs).
        Two long text lines side by side are columns of prose, not a table.
        """
        table_indices = set()

        for i, line_a in enumerate(lines):
            y_a_mid = (line_a.bbox[1] + line_a.bbox[3]) / 2
            row = [line_a]
            for j, line_b in enumerate(lines):
                if i == j:
                    continue
                if line_b.bbox[1] <= y_a_mid <= line_b.bbox[3] and abs(line_a.bbox[0] - line_b.bbox[0]) > _TABLE_X_SEPARATION:
                    row.append(line_b)

            if len(row) >= _TABLE_MIN_CELLS:
                table_indices.add(i)
            elif len(row) == 2 and min(len(l.text.strip()) for l in row) <= _TABLE_SHORT_CELL_MAX_CHARS:
                table_indices.add(i)

        return table_indices

    @classmethod
    def _classify_single_line(cls, line: OCRLine) -> str:
        """Classify a non-table line as heading or paragraph."""
        text = line.text.strip()
        length = len(text)

        if length <= _HEADING_MAX_CHARS:
            for pattern in _HEADING_PATTERNS:
                if not pattern.search(text):
                    continue
                # "3. Thanh toán trong 30 ngày." is a list item (ends like a sentence), not a heading
                if pattern is _NUMBERED_HEADING and text[-1] in ".;,":
                    continue
                return "heading"

        # Uppercase heuristic for short texts
        if length <= 60 and text.isupper() and len(text.split()) <= 8:
            return "heading"

        return "paragraph"

    @classmethod
    def _reconstruct_table(cls, table_lines: List[OCRLine]) -> Tuple[List[List[str]], str]:
        """Reconstruct rows and columns from table OCR lines."""
        if not table_lines:
            return [], ""

        # Cluster lines into rows based on y-midpoint proximity
        rows: List[List[OCRLine]] = []
        sorted_by_y = sorted(table_lines, key=lambda l: (l.bbox[1], l.bbox[0]))

        for line in sorted_by_y:
            y_mid = (line.bbox[1] + line.bbox[3]) / 2
            placed = False
            for row in rows:
                row_y_mid = sum((l.bbox[1] + l.bbox[3]) / 2 for l in row) / len(row)
                row_height = sum(l.bbox[3] - l.bbox[1] for l in row) / len(row)
                if abs(y_mid - row_y_mid) <= max(row_height * 0.6, 12.0):
                    row.append(line)
                    placed = True
                    break
            if not placed:
                rows.append([line])

        # Sort cells in each row by x-coordinate (left to right)
        table_matrix: List[List[str]] = []
        for row in rows:
            sorted_row = sorted(row, key=lambda l: l.bbox[0])
            table_matrix.append([l.text.strip() for l in sorted_row if l.text.strip()])

        # Build markdown-compatible pipe text
        text_lines = [" | ".join(row) for row in table_matrix]
        table_text = "\n".join(text_lines)

        return table_matrix, table_text
