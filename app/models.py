"""
Shared data models for the PDF Toolkit application.

Contains Pydantic models and dataclasses used across multiple modules.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Tuple
from enum import Enum


# =============================================================================
# COMMON RESULT TYPES
# =============================================================================

@dataclass
class OperationResult:
    """Base result class for all PDF operations."""
    success: bool
    error_message: Optional[str] = None
    output_path: Optional[str] = None


@dataclass
class PDFInfo:
    """Information about a PDF file."""
    page_count: int
    file_size: int
    file_size_formatted: str
    is_encrypted: bool
    has_toc: bool
    image_count: int
    metadata: dict = field(default_factory=dict)


# =============================================================================
# MERGE/SPLIT MODELS
# =============================================================================

@dataclass
class MergeResult(OperationResult):
    """Result of a merge operation."""
    total_pages: int = 0
    source_files: int = 0
    output_size: int = 0
    output_size_formatted: str = ""


@dataclass
class SplitResult(OperationResult):
    """Result of a split operation."""
    output_files: List[str] = field(default_factory=list)
    page_ranges: List[Tuple[int, int]] = field(default_factory=list)


class SplitMode(str, Enum):
    """Split operation modes."""
    RANGES = "ranges"           # Split by page ranges: "1-5, 6-10"
    INTERVAL = "interval"       # Split every N pages
    EXTRACT = "extract"         # Extract specific pages
    REMOVE = "remove"           # Remove specific pages (keep rest)


# =============================================================================
# EDITOR MODELS
# =============================================================================

@dataclass
class RotateResult(OperationResult):
    """Result of a rotate operation."""
    pages_rotated: int = 0
    rotation_degrees: int = 0


class WatermarkPosition(str, Enum):
    """Watermark position options."""
    CENTER = "center"
    DIAGONAL = "diagonal"
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_RIGHT = "bottom_right"


@dataclass
class WatermarkResult(OperationResult):
    """Result of a watermark operation."""
    pages_watermarked: int = 0
    watermark_text: str = ""


@dataclass
class PageNumberResult(OperationResult):
    """Result of adding page numbers."""
    pages_numbered: int = 0
    format_used: str = ""


class PageNumberPosition(str, Enum):
    """Page number position options."""
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_RIGHT = "bottom_right"
    TOP_CENTER = "top_center"
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"


class PageNumberFormat(str, Enum):
    """Page number format options."""
    NUMBER_ONLY = "number"           # "1"
    PAGE_N = "page_n"                # "Page 1"
    N_OF_TOTAL = "n_of_total"        # "1 of 10"
    PAGE_N_OF_TOTAL = "page_n_of"    # "Page 1 of 10"


# =============================================================================
# EXTRACTOR MODELS
# =============================================================================

class ExtractionFormat(str, Enum):
    """Text extraction output formats."""
    PLAIN_TEXT = "text"
    MARKDOWN = "markdown"
    JSON = "json"


@dataclass
class ExtractTextResult(OperationResult):
    """Result of text extraction."""
    text_content: str = ""
    page_count: int = 0
    format_used: str = ""
    character_count: int = 0


@dataclass
class ExtractImagesResult(OperationResult):
    """Result of image extraction."""
    image_paths: List[str] = field(default_factory=list)
    image_count: int = 0


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def parse_page_ranges(page_string: str, total_pages: int) -> List[Tuple[int, int]]:
    """
    Parse a page range string into a list of (start, end) tuples.

    Supports formats:
    - "1-5" -> [(1, 5)]
    - "1,3,5" -> [(1, 1), (3, 3), (5, 5)]
    - "1-5, 10-15" -> [(1, 5), (10, 15)]
    - "1-5, 10" -> [(1, 5), (10, 10)]
    - "-5" -> [(1, 5)]  (from start)
    - "10-" -> [(10, total_pages)]  (to end)
    - "end" or "last" -> [(total_pages, total_pages)]

    Args:
        page_string: The page range string to parse
        total_pages: Total number of pages in the PDF

    Returns:
        List of (start_page, end_page) tuples (1-indexed)

    Raises:
        ValueError: If the page string is invalid
    """
    if not page_string or not page_string.strip():
        raise ValueError("Page range string is empty")

    ranges = []
    parts = [p.strip() for p in page_string.split(',')]

    for part in parts:
        if not part:
            continue

        # Handle special keywords
        part_lower = part.lower()
        if part_lower in ('end', 'last'):
            ranges.append((total_pages, total_pages))
            continue
        if part_lower == 'all':
            ranges.append((1, total_pages))
            continue

        # Handle range notation
        if '-' in part:
            # Check if it's just a negative number (shouldn't happen for pages)
            if part.startswith('-') and part.count('-') == 1:
                # Format: "-5" means pages 1-5
                end = int(part[1:])
                ranges.append((1, min(end, total_pages)))
            elif part.endswith('-'):
                # Format: "10-" means pages 10 to end
                start = int(part[:-1])
                ranges.append((start, total_pages))
            else:
                # Format: "1-5"
                start_str, end_str = part.split('-', 1)
                start = int(start_str.strip())
                end = int(end_str.strip())

                # Validate range
                if start > end:
                    raise ValueError(f"Invalid range: {start}-{end} (start > end)")

                ranges.append((start, min(end, total_pages)))
        else:
            # Single page number
            page = int(part)
            ranges.append((page, page))

    # Validate all ranges are within bounds
    for start, end in ranges:
        if start < 1:
            raise ValueError(f"Page number {start} is less than 1")
        if start > total_pages:
            raise ValueError(f"Page {start} exceeds total pages ({total_pages})")

    return ranges


def format_page_ranges(ranges: List[Tuple[int, int]]) -> str:
    """
    Convert a list of page ranges back to a string.

    Args:
        ranges: List of (start, end) tuples

    Returns:
        Formatted string like "1-5, 10-15"
    """
    parts = []
    for start, end in ranges:
        if start == end:
            parts.append(str(start))
        else:
            parts.append(f"{start}-{end}")
    return ", ".join(parts)
