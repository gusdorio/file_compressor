"""
PDF Merge and Split operations using PyMuPDF.

This module handles:
- Merging multiple PDFs into one
- Splitting PDFs by page ranges
- Extracting specific pages
- Removing specific pages

All operations use PyMuPDF (fitz) for reliable PDF manipulation.
"""

import os
import tempfile
from pathlib import Path
from typing import List, Tuple, Optional

import fitz  # PyMuPDF

from .models import (
    MergeResult,
    SplitResult,
    SplitMode,
    parse_page_ranges,
)
from .compressor import format_size, get_file_size


def merge_pdfs(
    input_paths: List[str],
    output_path: str,
) -> MergeResult:
    """
    Merge multiple PDF files into a single document.

    The PDFs are combined in the order provided. All pages from each
    PDF are included.

    Args:
        input_paths: List of paths to PDF files to merge (in order)
        output_path: Path for the merged output file

    Returns:
        MergeResult with operation details

    Example:
        >>> result = merge_pdfs(["doc1.pdf", "doc2.pdf"], "merged.pdf")
        >>> print(f"Merged {result.source_files} files, {result.total_pages} pages")
    """
    if not input_paths:
        return MergeResult(
            success=False,
            error_message="No input files provided"
        )

    if len(input_paths) < 2:
        return MergeResult(
            success=False,
            error_message="At least 2 files are required for merging"
        )

    # Validate all files exist
    for path in input_paths:
        if not os.path.exists(path):
            return MergeResult(
                success=False,
                error_message=f"File not found: {path}"
            )

    try:
        output_doc = fitz.open()
        total_pages = 0

        for path in input_paths:
            doc = fitz.open(path)
            output_doc.insert_pdf(doc)
            total_pages += doc.page_count
            doc.close()

        # Save the merged document
        output_doc.save(output_path)
        output_doc.close()

        output_size = get_file_size(output_path)

        return MergeResult(
            success=True,
            output_path=output_path,
            total_pages=total_pages,
            source_files=len(input_paths),
            output_size=output_size,
            output_size_formatted=format_size(output_size)
        )

    except Exception as e:
        return MergeResult(
            success=False,
            error_message=f"Merge failed: {str(e)}"
        )


def split_pdf(
    input_path: str,
    output_dir: str,
    mode: SplitMode,
    pages: str = "",
    interval: int = 1,
    base_filename: Optional[str] = None,
) -> SplitResult:
    """
    Split a PDF into multiple files.

    Supports multiple split modes:
    - RANGES: Split by page ranges (e.g., "1-5, 6-10")
    - INTERVAL: Split every N pages
    - EXTRACT: Extract specific pages into a single PDF
    - REMOVE: Remove specific pages (keep the rest)

    Args:
        input_path: Path to the PDF file to split
        output_dir: Directory to save split files
        mode: Split mode (RANGES, INTERVAL, EXTRACT, REMOVE)
        pages: Page specification string (for RANGES, EXTRACT, REMOVE)
        interval: Number of pages per split (for INTERVAL mode)
        base_filename: Base name for output files (defaults to input filename)

    Returns:
        SplitResult with paths to created files

    Examples:
        # Split into ranges
        >>> result = split_pdf("book.pdf", "./output", SplitMode.RANGES, "1-5, 6-10")

        # Split every 10 pages
        >>> result = split_pdf("book.pdf", "./output", SplitMode.INTERVAL, interval=10)

        # Extract specific pages
        >>> result = split_pdf("book.pdf", "./output", SplitMode.EXTRACT, "1,5,10")
    """
    if not os.path.exists(input_path):
        return SplitResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    # Create output directory if needed
    os.makedirs(output_dir, exist_ok=True)

    # Determine base filename
    if base_filename is None:
        base_filename = Path(input_path).stem

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count
        output_files = []
        page_ranges = []

        if mode == SplitMode.RANGES:
            # Split by specified page ranges
            if not pages:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="Page ranges required for RANGES mode"
                )

            ranges = parse_page_ranges(pages, total_pages)

            for idx, (start, end) in enumerate(ranges, 1):
                output_path = os.path.join(
                    output_dir,
                    f"{base_filename}_pages_{start}-{end}.pdf"
                )

                new_doc = fitz.open()
                # PyMuPDF uses 0-indexed pages
                new_doc.insert_pdf(doc, from_page=start - 1, to_page=end - 1)
                new_doc.save(output_path)
                new_doc.close()

                output_files.append(output_path)
                page_ranges.append((start, end))

        elif mode == SplitMode.INTERVAL:
            # Split every N pages
            if interval < 1:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="Interval must be at least 1"
                )

            part_num = 1
            for start_page in range(0, total_pages, interval):
                end_page = min(start_page + interval - 1, total_pages - 1)

                output_path = os.path.join(
                    output_dir,
                    f"{base_filename}_part_{part_num}.pdf"
                )

                new_doc = fitz.open()
                new_doc.insert_pdf(doc, from_page=start_page, to_page=end_page)
                new_doc.save(output_path)
                new_doc.close()

                output_files.append(output_path)
                page_ranges.append((start_page + 1, end_page + 1))  # 1-indexed for result
                part_num += 1

        elif mode == SplitMode.EXTRACT:
            # Extract specific pages into a single PDF
            if not pages:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="Page specification required for EXTRACT mode"
                )

            ranges = parse_page_ranges(pages, total_pages)

            # Flatten ranges to individual pages and sort
            all_pages = set()
            for start, end in ranges:
                for p in range(start, end + 1):
                    all_pages.add(p)

            sorted_pages = sorted(all_pages)

            if not sorted_pages:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="No valid pages to extract"
                )

            output_path = os.path.join(
                output_dir,
                f"{base_filename}_extracted.pdf"
            )

            new_doc = fitz.open()
            for page_num in sorted_pages:
                # PyMuPDF uses 0-indexed
                new_doc.insert_pdf(doc, from_page=page_num - 1, to_page=page_num - 1)

            new_doc.save(output_path)
            new_doc.close()

            output_files.append(output_path)
            # Convert to ranges for result
            if sorted_pages:
                page_ranges.append((sorted_pages[0], sorted_pages[-1]))

        elif mode == SplitMode.REMOVE:
            # Remove specific pages (keep the rest)
            if not pages:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="Page specification required for REMOVE mode"
                )

            ranges = parse_page_ranges(pages, total_pages)

            # Get pages to remove
            pages_to_remove = set()
            for start, end in ranges:
                for p in range(start, end + 1):
                    pages_to_remove.add(p)

            # Get pages to keep
            pages_to_keep = [p for p in range(1, total_pages + 1) if p not in pages_to_remove]

            if not pages_to_keep:
                doc.close()
                return SplitResult(
                    success=False,
                    error_message="Cannot remove all pages"
                )

            output_path = os.path.join(
                output_dir,
                f"{base_filename}_reduced.pdf"
            )

            new_doc = fitz.open()
            for page_num in pages_to_keep:
                new_doc.insert_pdf(doc, from_page=page_num - 1, to_page=page_num - 1)

            new_doc.save(output_path)
            new_doc.close()

            output_files.append(output_path)
            page_ranges.append((1, len(pages_to_keep)))

        else:
            doc.close()
            return SplitResult(
                success=False,
                error_message=f"Unknown split mode: {mode}"
            )

        doc.close()

        return SplitResult(
            success=True,
            output_files=output_files,
            page_ranges=page_ranges
        )

    except ValueError as e:
        return SplitResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return SplitResult(
            success=False,
            error_message=f"Split failed: {str(e)}"
        )


def reorder_pages(
    input_path: str,
    output_path: str,
    new_order: List[int],
) -> MergeResult:
    """
    Reorder pages in a PDF according to the specified order.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the reordered PDF
        new_order: List of page numbers in the desired order (1-indexed)

    Returns:
        MergeResult with operation details

    Example:
        >>> result = reorder_pages("doc.pdf", "reordered.pdf", [3, 1, 2])
        # Creates PDF with page 3 first, then page 1, then page 2
    """
    if not os.path.exists(input_path):
        return MergeResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Validate page numbers
        for page_num in new_order:
            if page_num < 1 or page_num > total_pages:
                doc.close()
                return MergeResult(
                    success=False,
                    error_message=f"Invalid page number: {page_num} (total: {total_pages})"
                )

        new_doc = fitz.open()

        for page_num in new_order:
            # PyMuPDF is 0-indexed
            new_doc.insert_pdf(doc, from_page=page_num - 1, to_page=page_num - 1)

        new_doc.save(output_path)
        new_doc.close()
        doc.close()

        output_size = get_file_size(output_path)

        return MergeResult(
            success=True,
            output_path=output_path,
            total_pages=len(new_order),
            source_files=1,
            output_size=output_size,
            output_size_formatted=format_size(output_size)
        )

    except Exception as e:
        return MergeResult(
            success=False,
            error_message=f"Reorder failed: {str(e)}"
        )


def get_page_count(input_path: str) -> int:
    """
    Get the number of pages in a PDF.

    Args:
        input_path: Path to the PDF file

    Returns:
        Number of pages, or -1 if the file cannot be opened
    """
    try:
        doc = fitz.open(input_path)
        count = doc.page_count
        doc.close()
        return count
    except Exception:
        return -1
