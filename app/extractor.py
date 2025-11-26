"""
PDF Content Extraction using PyMuPDF.

This module handles:
- Text extraction (plain text, markdown, JSON)
- Image extraction
- PDF information retrieval

All operations use PyMuPDF (fitz) and pymupdf4llm for LLM-optimized extraction.
"""

import os
import json
from pathlib import Path
from typing import List, Optional, Dict, Any

import fitz  # PyMuPDF

from .models import (
    ExtractionFormat,
    ExtractTextResult,
    ExtractImagesResult,
    PDFInfo,
    parse_page_ranges,
)
from .compressor import format_size, get_file_size


def extract_text(
    input_path: str,
    format_type: ExtractionFormat = ExtractionFormat.PLAIN_TEXT,
    pages: Optional[str] = None,
) -> ExtractTextResult:
    """
    Extract text from a PDF file.

    Supports multiple output formats:
    - PLAIN_TEXT: Simple text extraction
    - MARKDOWN: Structured markdown (requires pymupdf4llm)
    - JSON: Structured JSON with page information

    Args:
        input_path: Path to the PDF file
        format_type: Output format (text, markdown, json)
        pages: Page specification (e.g., "1-5"). None means all pages.

    Returns:
        ExtractTextResult with extracted content

    Example:
        >>> result = extract_text("book.pdf", ExtractionFormat.MARKDOWN)
        >>> print(result.text_content)
    """
    if not os.path.exists(input_path):
        return ExtractTextResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to extract
        if pages is None:
            pages_to_extract = list(range(total_pages))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_extract = []
            for start, end in ranges:
                pages_to_extract.extend(range(start - 1, end))

        if format_type == ExtractionFormat.MARKDOWN:
            # Use pymupdf4llm for better markdown output
            text_content = _extract_markdown(doc, pages_to_extract)

        elif format_type == ExtractionFormat.JSON:
            # Structured JSON with page information
            text_content = _extract_json(doc, pages_to_extract)

        else:
            # Plain text extraction
            text_parts = []
            for page_idx in pages_to_extract:
                page = doc[page_idx]
                text_parts.append(page.get_text())

            text_content = "\n\n".join(text_parts)

        doc.close()

        return ExtractTextResult(
            success=True,
            text_content=text_content,
            page_count=len(pages_to_extract),
            format_used=format_type.value,
            character_count=len(text_content)
        )

    except ValueError as e:
        return ExtractTextResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return ExtractTextResult(
            success=False,
            error_message=f"Text extraction failed: {str(e)}"
        )


def _extract_markdown(doc: fitz.Document, pages: List[int]) -> str:
    """
    Extract text as markdown using pymupdf4llm if available,
    otherwise fall back to enhanced plain text.
    """
    try:
        import pymupdf4llm

        # pymupdf4llm works on the whole document or page ranges
        # We need to create a subset document if specific pages requested
        if len(pages) == doc.page_count:
            # All pages - use directly
            return pymupdf4llm.to_markdown(doc)
        else:
            # Specific pages - create temp doc
            temp_doc = fitz.open()
            for page_idx in pages:
                temp_doc.insert_pdf(doc, from_page=page_idx, to_page=page_idx)

            result = pymupdf4llm.to_markdown(temp_doc)
            temp_doc.close()
            return result

    except ImportError:
        # Fallback: Enhanced text extraction without pymupdf4llm
        return _extract_enhanced_text(doc, pages)


def _extract_enhanced_text(doc: fitz.Document, pages: List[int]) -> str:
    """
    Enhanced text extraction that preserves some structure.
    Used as fallback when pymupdf4llm is not available.
    """
    parts = []

    for page_idx in pages:
        page = doc[page_idx]
        page_num = page_idx + 1

        # Get text blocks for better structure
        blocks = page.get_text("blocks")

        page_parts = [f"## Page {page_num}\n"]

        for block in blocks:
            # block format: (x0, y0, x1, y1, "text", block_no, block_type)
            if len(block) >= 5:
                text = block[4]
                if isinstance(text, str) and text.strip():
                    # Clean up text
                    text = text.strip()
                    page_parts.append(text)

        parts.append("\n\n".join(page_parts))

    return "\n\n---\n\n".join(parts)


def _extract_json(doc: fitz.Document, pages: List[int]) -> str:
    """
    Extract text as structured JSON with page information.
    """
    result = {
        "total_pages_in_document": doc.page_count,
        "pages_extracted": len(pages),
        "pages": []
    }

    for page_idx in pages:
        page = doc[page_idx]
        page_num = page_idx + 1

        # Get text with position information
        blocks = page.get_text("dict")["blocks"]

        page_data = {
            "page_number": page_num,
            "width": page.rect.width,
            "height": page.rect.height,
            "text_blocks": [],
            "images": []
        }

        for block in blocks:
            if block["type"] == 0:  # Text block
                block_text = ""
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        block_text += span.get("text", "")
                    block_text += "\n"

                if block_text.strip():
                    page_data["text_blocks"].append({
                        "text": block_text.strip(),
                        "bbox": block["bbox"]
                    })

            elif block["type"] == 1:  # Image block
                page_data["images"].append({
                    "bbox": block["bbox"],
                    "width": block.get("width", 0),
                    "height": block.get("height", 0)
                })

        result["pages"].append(page_data)

    return json.dumps(result, indent=2, ensure_ascii=False)


def extract_images(
    input_path: str,
    output_dir: str,
    pages: Optional[str] = None,
    min_size: int = 100,
) -> ExtractImagesResult:
    """
    Extract images from a PDF file.

    Args:
        input_path: Path to the PDF file
        output_dir: Directory to save extracted images
        pages: Page specification (e.g., "1-5"). None means all pages.
        min_size: Minimum image dimension (width or height) to extract

    Returns:
        ExtractImagesResult with paths to extracted images

    Example:
        >>> result = extract_images("book.pdf", "./images")
        >>> print(f"Extracted {result.image_count} images")
    """
    if not os.path.exists(input_path):
        return ExtractImagesResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to process
        if pages is None:
            pages_to_process = list(range(total_pages))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_process = []
            for start, end in ranges:
                pages_to_process.extend(range(start - 1, end))

        base_name = Path(input_path).stem
        image_paths = []
        image_counter = 0

        for page_idx in pages_to_process:
            page = doc[page_idx]
            images = page.get_images()

            for img_idx, img in enumerate(images):
                xref = img[0]

                try:
                    base_image = doc.extract_image(xref)

                    if base_image:
                        # Check minimum size
                        width = base_image.get("width", 0)
                        height = base_image.get("height", 0)

                        if width < min_size and height < min_size:
                            continue

                        # Determine file extension
                        ext = base_image.get("ext", "png")
                        if ext not in ("png", "jpg", "jpeg", "bmp", "gif"):
                            ext = "png"

                        # Save image
                        image_counter += 1
                        filename = f"{base_name}_page{page_idx + 1}_img{image_counter}.{ext}"
                        output_path = os.path.join(output_dir, filename)

                        with open(output_path, "wb") as f:
                            f.write(base_image["image"])

                        image_paths.append(output_path)

                except Exception:
                    # Skip problematic images
                    continue

        doc.close()

        return ExtractImagesResult(
            success=True,
            image_paths=image_paths,
            image_count=len(image_paths)
        )

    except ValueError as e:
        return ExtractImagesResult(
            success=False,
            error_message=str(e)
        )
    except Exception as e:
        return ExtractImagesResult(
            success=False,
            error_message=f"Image extraction failed: {str(e)}"
        )


def get_pdf_info(input_path: str) -> PDFInfo:
    """
    Get detailed information about a PDF file.

    Args:
        input_path: Path to the PDF file

    Returns:
        PDFInfo with document details
    """
    if not os.path.exists(input_path):
        return PDFInfo(
            page_count=0,
            file_size=0,
            file_size_formatted="0 B",
            is_encrypted=False,
            has_toc=False,
            image_count=0,
            metadata={"error": f"File not found: {input_path}"}
        )

    try:
        doc = fitz.open(input_path)
        file_size = get_file_size(input_path)

        # Count images across all pages
        image_count = 0
        for page in doc:
            image_count += len(page.get_images())

        info = PDFInfo(
            page_count=doc.page_count,
            file_size=file_size,
            file_size_formatted=format_size(file_size),
            is_encrypted=doc.is_encrypted,
            has_toc=len(doc.get_toc()) > 0,
            image_count=image_count,
            metadata=dict(doc.metadata) if doc.metadata else {}
        )

        doc.close()
        return info

    except Exception as e:
        return PDFInfo(
            page_count=0,
            file_size=0,
            file_size_formatted="0 B",
            is_encrypted=False,
            has_toc=False,
            image_count=0,
            metadata={"error": str(e)}
        )


def get_page_thumbnails(
    input_path: str,
    output_dir: str,
    max_dimension: int = 150,
    pages: Optional[str] = None,
) -> List[str]:
    """
    Generate thumbnail images for PDF pages.

    Useful for page previews in the UI.

    Args:
        input_path: Path to the PDF file
        output_dir: Directory to save thumbnails
        max_dimension: Maximum width or height for thumbnails
        pages: Page specification. None means all pages.

    Returns:
        List of paths to generated thumbnail images
    """
    if not os.path.exists(input_path):
        return []

    os.makedirs(output_dir, exist_ok=True)

    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count

        # Determine which pages to thumbnail
        if pages is None:
            pages_to_process = list(range(total_pages))
        else:
            ranges = parse_page_ranges(pages, total_pages)
            pages_to_process = []
            for start, end in ranges:
                pages_to_process.extend(range(start - 1, end))

        base_name = Path(input_path).stem
        thumbnail_paths = []

        for page_idx in pages_to_process:
            page = doc[page_idx]

            # Calculate zoom to fit max dimension
            zoom = max_dimension / max(page.rect.width, page.rect.height)
            mat = fitz.Matrix(zoom, zoom)

            # Render page to pixmap
            pix = page.get_pixmap(matrix=mat)

            # Save as PNG
            filename = f"{base_name}_thumb_page{page_idx + 1}.png"
            output_path = os.path.join(output_dir, filename)
            pix.save(output_path)

            thumbnail_paths.append(output_path)

        doc.close()
        return thumbnail_paths

    except Exception:
        return []
