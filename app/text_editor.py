"""
PDF Text Editor using PyMuPDF.

This module handles:
- Extracting text with position information
- Replacing/editing existing text in PDFs
- Maintaining text formatting where possible

Uses PyMuPDF's redaction and text insertion capabilities.
"""

import os
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import base64

import fitz  # PyMuPDF


@dataclass
class TextBlock:
    """Represents a text block in the PDF."""
    id: str
    page: int
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    font_size: float
    font_name: str
    color: Tuple[float, float, float]


@dataclass
class TextEditResult:
    """Result of text editing operation."""
    success: bool
    output_path: Optional[str] = None
    error_message: Optional[str] = None
    edits_applied: int = 0


def extract_text_blocks(
    input_path: str,
    scale: float = 1.5,
) -> Dict[str, Any]:
    """
    Extract all text blocks from a PDF with their positions.

    Returns text blocks that can be displayed as editable overlays
    in the UI.

    Args:
        input_path: Path to the PDF file
        scale: Scale factor for coordinates (to match rendered image)

    Returns:
        Dictionary with pages, text blocks, and rendered images
    """
    if not os.path.exists(input_path):
        return {"success": False, "error": f"File not found: {input_path}"}

    try:
        doc = fitz.open(input_path)
        pages_data = []

        for page_num in range(doc.page_count):
            page = doc[page_num]
            rect = page.rect

            # Render page as image
            mat = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            png_bytes = pix.tobytes("png")
            b64_image = base64.b64encode(png_bytes).decode('utf-8')

            # Extract text blocks with detailed info
            text_blocks = []
            blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

            block_id = 0
            for block in blocks:
                if block["type"] != 0:  # Skip non-text blocks (images)
                    continue

                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if not text:
                            continue

                        bbox = span["bbox"]

                        # Get font info
                        font_size = span.get("size", 12)
                        font_name = span.get("font", "helv")

                        # Get color (convert from int to RGB)
                        color_int = span.get("color", 0)
                        r = ((color_int >> 16) & 255) / 255
                        g = ((color_int >> 8) & 255) / 255
                        b = (color_int & 255) / 255

                        text_blocks.append({
                            "id": f"p{page_num}_b{block_id}",
                            "page": page_num,
                            "text": text,
                            "x0": bbox[0] * scale,
                            "y0": bbox[1] * scale,
                            "x1": bbox[2] * scale,
                            "y1": bbox[3] * scale,
                            "fontSize": font_size,
                            "fontName": font_name,
                            "color": f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}",
                            # Original PDF coordinates (for editing)
                            "pdfX0": bbox[0],
                            "pdfY0": bbox[1],
                            "pdfX1": bbox[2],
                            "pdfY1": bbox[3],
                        })
                        block_id += 1

            pages_data.append({
                "page": page_num,
                "width": rect.width,
                "height": rect.height,
                "scaledWidth": rect.width * scale,
                "scaledHeight": rect.height * scale,
                "image": b64_image,
                "textBlocks": text_blocks,
            })

        doc.close()

        return {
            "success": True,
            "totalPages": len(pages_data),
            "scale": scale,
            "pages": pages_data,
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


def apply_text_edits(
    input_path: str,
    output_path: str,
    edits: List[Dict[str, Any]],
) -> TextEditResult:
    """
    Apply text edits to a PDF.

    Each edit contains:
    - page: Page number (0-indexed)
    - pdfX0, pdfY0, pdfX1, pdfY1: Original bounding box in PDF coordinates
    - originalText: The original text
    - newText: The replacement text
    - fontSize: Font size
    - color: Hex color string

    Args:
        input_path: Path to the source PDF
        output_path: Path for the edited PDF
        edits: List of text edits to apply

    Returns:
        TextEditResult with operation details
    """
    if not os.path.exists(input_path):
        return TextEditResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if not edits:
        # No edits - just copy the file
        import shutil
        shutil.copy2(input_path, output_path)
        return TextEditResult(
            success=True,
            output_path=output_path,
            edits_applied=0
        )

    try:
        doc = fitz.open(input_path)
        edits_applied = 0

        # Group edits by page
        edits_by_page = {}
        for edit in edits:
            page_num = edit.get("page", 0)
            if page_num not in edits_by_page:
                edits_by_page[page_num] = []
            edits_by_page[page_num].append(edit)

        # Apply edits page by page
        for page_num, page_edits in edits_by_page.items():
            if page_num < 0 or page_num >= doc.page_count:
                continue

            page = doc[page_num]

            for edit in page_edits:
                try:
                    # Get the bounding box
                    x0 = edit.get("pdfX0", 0)
                    y0 = edit.get("pdfY0", 0)
                    x1 = edit.get("pdfX1", 0)
                    y1 = edit.get("pdfY1", 0)

                    new_text = edit.get("newText", "")
                    font_size = edit.get("fontSize", 12)
                    color_hex = edit.get("color", "#000000")

                    # Convert hex color to RGB tuple (0-1 range)
                    color_hex = color_hex.lstrip('#')
                    r = int(color_hex[0:2], 16) / 255
                    g = int(color_hex[2:4], 16) / 255
                    b = int(color_hex[4:6], 16) / 255
                    color = (r, g, b)

                    # Create redaction rectangle (slightly expanded)
                    rect = fitz.Rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1)

                    # Add redaction annotation to remove original text
                    page.add_redact_annot(rect, fill=(1, 1, 1))  # White fill

                    # Apply redactions
                    page.apply_redactions()

                    # Insert new text at the original position
                    if new_text:
                        # Calculate text insertion point (bottom-left of bbox)
                        text_point = fitz.Point(x0, y1 - 2)

                        # Try to use a similar font
                        font_name = "helv"  # Default to Helvetica

                        page.insert_text(
                            text_point,
                            new_text,
                            fontsize=font_size,
                            fontname=font_name,
                            color=color,
                            overlay=True
                        )

                    edits_applied += 1

                except Exception as e:
                    print(f"Error applying edit: {e}")
                    continue

        # Save the modified document
        doc.save(output_path)
        doc.close()

        return TextEditResult(
            success=True,
            output_path=output_path,
            edits_applied=edits_applied
        )

    except Exception as e:
        return TextEditResult(
            success=False,
            error_message=f"Text editing failed: {str(e)}"
        )


def search_and_replace(
    input_path: str,
    output_path: str,
    search_text: str,
    replace_text: str,
    case_sensitive: bool = False,
    pages: Optional[str] = None,
) -> TextEditResult:
    """
    Search and replace text throughout a PDF.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the edited PDF
        search_text: Text to search for
        replace_text: Replacement text
        case_sensitive: Whether search is case-sensitive
        pages: Page specification (e.g., "1-5"). None means all pages.

    Returns:
        TextEditResult with operation details
    """
    if not os.path.exists(input_path):
        return TextEditResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if not search_text:
        return TextEditResult(
            success=False,
            error_message="Search text cannot be empty"
        )

    try:
        doc = fitz.open(input_path)
        edits_applied = 0

        # Determine which pages to process
        if pages is None:
            pages_to_process = list(range(doc.page_count))
        else:
            from .models import parse_page_ranges
            ranges = parse_page_ranges(pages, doc.page_count)
            pages_to_process = []
            for start, end in ranges:
                pages_to_process.extend(range(start - 1, end))

        for page_num in pages_to_process:
            page = doc[page_num]

            # Search for text instances
            if case_sensitive:
                text_instances = page.search_for(search_text)
            else:
                text_instances = page.search_for(search_text, quads=False)

            for rect in text_instances:
                # Add redaction
                page.add_redact_annot(rect, fill=(1, 1, 1))

            if text_instances:
                # Apply all redactions for this page
                page.apply_redactions()

                # Re-search to find positions for replacement
                # (positions may have shifted after redaction)
                # Insert replacement text at each location
                for rect in text_instances:
                    if replace_text:
                        # Estimate font size from rect height
                        font_size = rect.height * 0.8
                        text_point = fitz.Point(rect.x0, rect.y1 - 2)

                        page.insert_text(
                            text_point,
                            replace_text,
                            fontsize=font_size,
                            fontname="helv",
                            color=(0, 0, 0),
                            overlay=True
                        )

                    edits_applied += 1

        doc.save(output_path)
        doc.close()

        return TextEditResult(
            success=True,
            output_path=output_path,
            edits_applied=edits_applied
        )

    except Exception as e:
        return TextEditResult(
            success=False,
            error_message=f"Search and replace failed: {str(e)}"
        )
