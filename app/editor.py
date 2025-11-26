"""
PDF Editing operations using PyMuPDF.

This module handles:
- Page rotation
- Watermarks (text-based)
- Page numbers

All operations use PyMuPDF (fitz) for reliable PDF manipulation.
"""

import os
from pathlib import Path
from typing import List, Optional, Tuple

import fitz  # PyMuPDF

from .models import (
    RotateResult,
    WatermarkResult,
    WatermarkPosition,
    PageNumberResult,
    PageNumberPosition,
    PageNumberFormat,
    parse_page_ranges,
)
from .compressor import format_size, get_file_size


def rotate_pages(
    input_path: str,
    output_path: str,
    degrees: int,
    pages: Optional[str] = None,
) -> RotateResult:
    """
    Rotate pages in a PDF.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the rotated PDF
        degrees: Rotation angle (90, 180, or 270)
        pages: Page specification (e.g., "1-5, 10"). None means all pages.

    Returns:
        RotateResult with operation details

    Example:
        >>> result = rotate_pages("doc.pdf", "rotated.pdf", 90, "1,3,5")
    """
    if not os.path.exists(input_path):
        return RotateResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if degrees not in (90, 180, 270):
        return RotateResult(
            success=False,
            error_message=f"Invalid rotation angle: {degrees}. Use 90, 180, or 270."
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to rotate
        if pages is None:
            pages_to_rotate = list(range(1, total_pages + 1))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_rotate = []
            for start, end in ranges:
                pages_to_rotate.extend(range(start, end + 1))

        # Rotate each specified page
        for page_num in pages_to_rotate:
            page = doc[page_num - 1]  # 0-indexed
            current_rotation = page.rotation
            page.set_rotation((current_rotation + degrees) % 360)

        doc.save(output_path)
        doc.close()

        return RotateResult(
            success=True,
            output_path=output_path,
            pages_rotated=len(pages_to_rotate),
            rotation_degrees=degrees
        )

    except ValueError as e:
        return RotateResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return RotateResult(
            success=False,
            error_message=f"Rotation failed: {str(e)}"
        )


def add_watermark(
    input_path: str,
    output_path: str,
    text: str,
    position: WatermarkPosition = WatermarkPosition.DIAGONAL,
    opacity: float = 0.3,
    font_size: int = 60,
    color: Tuple[float, float, float] = (0.5, 0.5, 0.5),
    pages: Optional[str] = None,
) -> WatermarkResult:
    """
    Add a text watermark to PDF pages.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the watermarked PDF
        text: Watermark text
        position: Where to place the watermark
        opacity: Transparency (0-1, where 0 is invisible, 1 is opaque)
        font_size: Font size for watermark
        color: RGB color tuple (values 0-1)
        pages: Page specification (e.g., "1-5"). None means all pages.

    Returns:
        WatermarkResult with operation details

    Example:
        >>> result = add_watermark("doc.pdf", "marked.pdf", "CONFIDENTIAL")
    """
    if not os.path.exists(input_path):
        return WatermarkResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if not text:
        return WatermarkResult(
            success=False,
            error_message="Watermark text cannot be empty"
        )

    if not (0 <= opacity <= 1):
        return WatermarkResult(
            success=False,
            error_message=f"Opacity must be between 0 and 1, got {opacity}"
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to watermark
        if pages is None:
            pages_to_watermark = list(range(total_pages))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_watermark = []
            for start, end in ranges:
                pages_to_watermark.extend(range(start - 1, end))  # 0-indexed

        # Apply color with opacity
        watermark_color = tuple(c * opacity + (1 - opacity) for c in color)

        for page_idx in pages_to_watermark:
            page = doc[page_idx]
            rect = page.rect
            center_x = rect.width / 2
            center_y = rect.height / 2

            # Calculate position and rotation based on position setting
            if position == WatermarkPosition.CENTER:
                x, y = center_x, center_y
                rotation = 0
            elif position == WatermarkPosition.DIAGONAL:
                x, y = center_x, center_y
                rotation = 45
            elif position == WatermarkPosition.TOP_LEFT:
                x, y = 50, 50
                rotation = 0
            elif position == WatermarkPosition.TOP_RIGHT:
                x, y = rect.width - 50, 50
                rotation = 0
            elif position == WatermarkPosition.BOTTOM_LEFT:
                x, y = 50, rect.height - 50
                rotation = 0
            elif position == WatermarkPosition.BOTTOM_RIGHT:
                x, y = rect.width - 50, rect.height - 50
                rotation = 0
            else:
                x, y = center_x, center_y
                rotation = 45

            # For diagonal/centered text, we need to adjust for text width
            # PyMuPDF's insert_text uses bottom-left as reference
            if position in (WatermarkPosition.CENTER, WatermarkPosition.DIAGONAL):
                # Create a text writer for better positioning
                tw = fitz.TextWriter(page.rect)
                font = fitz.Font("helv")

                # Calculate text width for centering
                text_width = font.text_length(text, fontsize=font_size)
                text_height = font_size

                # Adjust position for center alignment
                if rotation == 0:
                    x -= text_width / 2
                    y += text_height / 2

                # For diagonal, use page center and rotate
                if rotation != 0:
                    # Insert rotated text at center
                    page.insert_text(
                        fitz.Point(center_x - text_width / 2, center_y),
                        text,
                        fontsize=font_size,
                        fontname="helv",
                        color=watermark_color,
                        rotate=rotation,
                        overlay=True
                    )
                else:
                    page.insert_text(
                        fitz.Point(x, y),
                        text,
                        fontsize=font_size,
                        fontname="helv",
                        color=watermark_color,
                        overlay=True
                    )
            else:
                # Corner positions - simpler placement
                page.insert_text(
                    fitz.Point(x, y),
                    text,
                    fontsize=min(font_size, 30),  # Smaller for corners
                    fontname="helv",
                    color=watermark_color,
                    overlay=True
                )

        doc.save(output_path)
        doc.close()

        return WatermarkResult(
            success=True,
            output_path=output_path,
            pages_watermarked=len(pages_to_watermark),
            watermark_text=text
        )

    except ValueError as e:
        return WatermarkResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return WatermarkResult(
            success=False,
            error_message=f"Watermark failed: {str(e)}"
        )


def add_page_numbers(
    input_path: str,
    output_path: str,
    position: PageNumberPosition = PageNumberPosition.BOTTOM_CENTER,
    format_type: PageNumberFormat = PageNumberFormat.NUMBER_ONLY,
    start_number: int = 1,
    font_size: int = 10,
    pages: Optional[str] = None,
    skip_first: bool = False,
) -> PageNumberResult:
    """
    Add page numbers to a PDF.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the numbered PDF
        position: Where to place page numbers
        format_type: Format for page numbers (e.g., "1", "Page 1", "1 of 10")
        start_number: Starting number for first page
        font_size: Font size for page numbers
        pages: Page specification. None means all pages.
        skip_first: If True, don't number the first page (but count it)

    Returns:
        PageNumberResult with operation details

    Example:
        >>> result = add_page_numbers("doc.pdf", "numbered.pdf",
        ...     position=PageNumberPosition.BOTTOM_CENTER,
        ...     format_type=PageNumberFormat.N_OF_TOTAL)
    """
    if not os.path.exists(input_path):
        return PageNumberResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to number
        if pages is None:
            pages_to_number = list(range(total_pages))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_number = []
            for start, end in ranges:
                pages_to_number.extend(range(start - 1, end))

        # Calculate position margins
        margin_x = 40
        margin_y = 30

        pages_numbered = 0

        for page_idx in pages_to_number:
            # Skip first page if requested
            if skip_first and page_idx == 0:
                continue

            page = doc[page_idx]
            rect = page.rect

            # Calculate current page number
            current_num = start_number + page_idx

            # Format the page number text
            if format_type == PageNumberFormat.NUMBER_ONLY:
                text = str(current_num)
            elif format_type == PageNumberFormat.PAGE_N:
                text = f"Page {current_num}"
            elif format_type == PageNumberFormat.N_OF_TOTAL:
                text = f"{current_num} of {total_pages + start_number - 1}"
            elif format_type == PageNumberFormat.PAGE_N_OF_TOTAL:
                text = f"Page {current_num} of {total_pages + start_number - 1}"
            else:
                text = str(current_num)

            # Calculate position
            if position == PageNumberPosition.BOTTOM_CENTER:
                x = rect.width / 2
                y = rect.height - margin_y
            elif position == PageNumberPosition.BOTTOM_LEFT:
                x = margin_x
                y = rect.height - margin_y
            elif position == PageNumberPosition.BOTTOM_RIGHT:
                x = rect.width - margin_x
                y = rect.height - margin_y
            elif position == PageNumberPosition.TOP_CENTER:
                x = rect.width / 2
                y = margin_y + font_size
            elif position == PageNumberPosition.TOP_LEFT:
                x = margin_x
                y = margin_y + font_size
            elif position == PageNumberPosition.TOP_RIGHT:
                x = rect.width - margin_x
                y = margin_y + font_size
            else:
                x = rect.width / 2
                y = rect.height - margin_y

            # Adjust x for centering if needed
            font = fitz.Font("helv")
            text_width = font.text_length(text, fontsize=font_size)

            if position in (PageNumberPosition.BOTTOM_CENTER, PageNumberPosition.TOP_CENTER):
                x -= text_width / 2
            elif position in (PageNumberPosition.BOTTOM_RIGHT, PageNumberPosition.TOP_RIGHT):
                x -= text_width

            # Insert the page number
            page.insert_text(
                fitz.Point(x, y),
                text,
                fontsize=font_size,
                fontname="helv",
                color=(0, 0, 0),
                overlay=True
            )

            pages_numbered += 1

        doc.save(output_path)
        doc.close()

        return PageNumberResult(
            success=True,
            output_path=output_path,
            pages_numbered=pages_numbered,
            format_used=format_type.value
        )

    except ValueError as e:
        return PageNumberResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return PageNumberResult(
            success=False,
            error_message=f"Page numbering failed: {str(e)}"
        )


def delete_pages(
    input_path: str,
    output_path: str,
    pages: str,
) -> RotateResult:
    """
    Delete specific pages from a PDF.

    This is a convenience wrapper around the split module's REMOVE mode.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the output PDF
        pages: Pages to delete (e.g., "1,3,5-10")

    Returns:
        RotateResult (reused for simplicity) with operation details
    """
    if not os.path.exists(input_path):
        return RotateResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if not pages:
        return RotateResult(
            success=False,
            error_message="No pages specified for deletion"
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Parse pages to delete
        ranges = parse_page_ranges(pages, total_pages)
        pages_to_delete = set()
        for start, end in ranges:
            pages_to_delete.update(range(start, end + 1))

        if len(pages_to_delete) >= total_pages:
            doc.close()
            return RotateResult(
                success=False,
                error_message="Cannot delete all pages"
            )

        # Get pages to keep (1-indexed)
        pages_to_keep = [p for p in range(1, total_pages + 1) if p not in pages_to_delete]

        # Create new document with kept pages
        new_doc = fitz.open()
        for page_num in pages_to_keep:
            new_doc.insert_pdf(doc, from_page=page_num - 1, to_page=page_num - 1)

        new_doc.save(output_path)
        new_doc.close()
        doc.close()

        return RotateResult(
            success=True,
            output_path=output_path,
            pages_rotated=len(pages_to_delete),  # Repurposing field for count
            rotation_degrees=0
        )

    except ValueError as e:
        return RotateResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return RotateResult(
            success=False,
            error_message=f"Delete failed: {str(e)}"
        )
