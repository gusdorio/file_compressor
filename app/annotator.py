"""
PDF Annotation module using PyMuPDF.

This module handles:
- Adding text annotations to PDFs
- Adding freehand drawings (ink annotations)
- Adding highlights and rectangles
- Rendering PDF pages as images for the viewer

All operations use PyMuPDF (fitz) for reliable PDF manipulation.
"""

import os
import base64
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import io

import fitz  # PyMuPDF

from .compressor import format_size, get_file_size


class AnnotationType(str, Enum):
    """Types of annotations supported."""
    TEXT = "text"
    FREEHAND = "freehand"
    HIGHLIGHT = "highlight"
    RECTANGLE = "rectangle"
    LINE = "line"


@dataclass
class Annotation:
    """Represents a single annotation on a PDF page."""
    type: AnnotationType
    page: int  # 0-indexed page number
    x: float  # X position (PDF coordinates)
    y: float  # Y position (PDF coordinates)
    width: float = 0  # For rectangles/highlights
    height: float = 0  # For rectangles/highlights
    content: str = ""  # Text content for text annotations
    color: Tuple[float, float, float] = (0, 0, 0)  # RGB (0-1)
    font_size: int = 12
    stroke_width: float = 2.0
    opacity: float = 1.0
    points: List[Tuple[float, float]] = field(default_factory=list)  # For freehand


@dataclass
class AnnotationResult:
    """Result of annotation operation."""
    success: bool
    output_path: Optional[str] = None
    error_message: Optional[str] = None
    annotations_added: int = 0


def hex_to_rgb(hex_color: str) -> Tuple[float, float, float]:
    """Convert hex color (#RRGGBB) to RGB tuple (0-1 range)."""
    hex_color = hex_color.lstrip('#')
    if len(hex_color) == 6:
        r = int(hex_color[0:2], 16) / 255
        g = int(hex_color[2:4], 16) / 255
        b = int(hex_color[4:6], 16) / 255
        return (r, g, b)
    return (0, 0, 0)


def render_page_to_image(
    input_path: str,
    page_number: int,
    scale: float = 1.5,
) -> Optional[str]:
    """
    Render a PDF page to a base64-encoded PNG image.

    Args:
        input_path: Path to the PDF file
        page_number: Page number (0-indexed)
        scale: Zoom scale factor (1.5 = 150% zoom)

    Returns:
        Base64-encoded PNG image string, or None on error
    """
    try:
        doc = fitz.open(input_path)

        if page_number < 0 or page_number >= doc.page_count:
            doc.close()
            return None

        page = doc[page_number]

        # Create transformation matrix for scaling
        mat = fitz.Matrix(scale, scale)

        # Render page to pixmap
        pix = page.get_pixmap(matrix=mat, alpha=False)

        # Convert to PNG bytes
        png_bytes = pix.tobytes("png")

        # Encode to base64
        b64_image = base64.b64encode(png_bytes).decode('utf-8')

        doc.close()
        return b64_image

    except Exception as e:
        print(f"Error rendering page: {e}")
        return None


def get_pdf_page_info(input_path: str) -> Dict[str, Any]:
    """
    Get information about PDF pages for the viewer.

    Args:
        input_path: Path to the PDF file

    Returns:
        Dictionary with page count and dimensions
    """
    try:
        doc = fitz.open(input_path)

        pages_info = []
        for i in range(doc.page_count):
            page = doc[i]
            rect = page.rect
            pages_info.append({
                "page": i,
                "width": rect.width,
                "height": rect.height,
            })

        result = {
            "page_count": doc.page_count,
            "pages": pages_info,
        }

        doc.close()
        return result

    except Exception as e:
        return {"error": str(e), "page_count": 0, "pages": []}


def apply_annotations(
    input_path: str,
    output_path: str,
    annotations: List[Dict[str, Any]],
    scale: float = 1.5,
) -> AnnotationResult:
    """
    Apply annotations to a PDF file.

    The annotations come from the frontend with coordinates in the
    scaled canvas space. We need to convert them back to PDF coordinates.

    Args:
        input_path: Path to the source PDF
        output_path: Path for the annotated PDF
        annotations: List of annotation dictionaries from frontend
        scale: The scale factor used in the viewer (to convert coordinates)

    Returns:
        AnnotationResult with operation details
    """
    if not os.path.exists(input_path):
        return AnnotationResult(
            success=False,
            error_message=f"File not found: {input_path}"
        )

    if not annotations:
        # No annotations - just copy the file
        import shutil
        shutil.copy2(input_path, output_path)
        return AnnotationResult(
            success=True,
            output_path=output_path,
            annotations_added=0
        )

    try:
        doc = fitz.open(input_path)
        annotations_added = 0

        for ann_data in annotations:
            ann_type = ann_data.get('type', '')
            page_num = ann_data.get('page', 0)

            if page_num < 0 or page_num >= doc.page_count:
                continue

            page = doc[page_num]

            # Convert coordinates from scaled canvas to PDF space
            # The frontend sends coordinates in scaled pixel space
            x = ann_data.get('x', 0) / scale
            y = ann_data.get('y', 0) / scale
            width = ann_data.get('width', 0) / scale
            height = ann_data.get('height', 0) / scale

            # Get color
            color_hex = ann_data.get('color', '#000000')
            color = hex_to_rgb(color_hex)

            opacity = ann_data.get('opacity', 1.0)
            stroke_width = ann_data.get('strokeWidth', 2.0)

            if ann_type == 'text':
                content = ann_data.get('content', '')
                font_size = ann_data.get('fontSize', 12) / scale

                if content:
                    # Insert text at position
                    # PyMuPDF y-coordinate is from top
                    text_point = fitz.Point(x, y + font_size)  # Adjust for baseline

                    page.insert_text(
                        text_point,
                        content,
                        fontsize=font_size,
                        fontname="helv",
                        color=color,
                        overlay=True
                    )
                    annotations_added += 1

            elif ann_type == 'freehand':
                points = ann_data.get('points', [])

                if len(points) >= 2:
                    # Convert points from scaled to PDF coordinates
                    pdf_points = [(p['x'] / scale, p['y'] / scale) for p in points]

                    # Draw the freehand path as connected lines
                    shape = page.new_shape()

                    # Move to first point
                    shape.draw_line(
                        fitz.Point(pdf_points[0][0], pdf_points[0][1]),
                        fitz.Point(pdf_points[1][0], pdf_points[1][1])
                    )

                    # Draw lines between subsequent points
                    for i in range(1, len(pdf_points) - 1):
                        shape.draw_line(
                            fitz.Point(pdf_points[i][0], pdf_points[i][1]),
                            fitz.Point(pdf_points[i + 1][0], pdf_points[i + 1][1])
                        )

                    # Apply styling
                    shape.finish(
                        color=color,
                        width=stroke_width / scale,
                        closePath=False,
                    )
                    shape.commit(overlay=True)
                    annotations_added += 1

            elif ann_type == 'highlight':
                # Create a semi-transparent rectangle (highlight)
                rect = fitz.Rect(x, y, x + width, y + height)

                # Use yellow for highlights if no color specified
                if color == (0, 0, 0):
                    color = (1, 1, 0)  # Yellow

                # Add highlight annotation
                highlight = page.add_highlight_annot(rect)
                if highlight:
                    highlight.set_colors(stroke=color)
                    highlight.set_opacity(opacity if opacity < 1 else 0.3)
                    highlight.update()
                    annotations_added += 1

            elif ann_type == 'rectangle':
                rect = fitz.Rect(x, y, x + width, y + height)

                # Draw rectangle
                shape = page.new_shape()
                shape.draw_rect(rect)

                fill_color = None
                if ann_data.get('fill', False):
                    fill_opacity = ann_data.get('fillOpacity', 0.2)
                    fill_color = color

                shape.finish(
                    color=color,
                    fill=fill_color,
                    width=stroke_width / scale,
                )
                shape.commit(overlay=True)
                annotations_added += 1

            elif ann_type == 'line':
                x2 = ann_data.get('x2', x) / scale
                y2 = ann_data.get('y2', y) / scale

                shape = page.new_shape()
                shape.draw_line(fitz.Point(x, y), fitz.Point(x2, y2))
                shape.finish(
                    color=color,
                    width=stroke_width / scale,
                )
                shape.commit(overlay=True)
                annotations_added += 1

        # Save the modified document
        doc.save(output_path)
        doc.close()

        return AnnotationResult(
            success=True,
            output_path=output_path,
            annotations_added=annotations_added
        )

    except Exception as e:
        return AnnotationResult(
            success=False,
            error_message=f"Annotation failed: {str(e)}"
        )


def render_all_pages(
    input_path: str,
    scale: float = 1.5,
    max_pages: int = 50,
) -> Dict[str, Any]:
    """
    Render all pages of a PDF as base64 images.

    For performance, limits to max_pages.

    Args:
        input_path: Path to the PDF file
        scale: Zoom scale factor
        max_pages: Maximum number of pages to render

    Returns:
        Dictionary with page images and metadata
    """
    try:
        doc = fitz.open(input_path)
        total_pages = doc.page_count
        pages_to_render = min(total_pages, max_pages)

        pages = []
        for i in range(pages_to_render):
            page = doc[i]
            rect = page.rect

            # Render to pixmap
            mat = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            png_bytes = pix.tobytes("png")
            b64_image = base64.b64encode(png_bytes).decode('utf-8')

            pages.append({
                "page": i,
                "width": rect.width,
                "height": rect.height,
                "scaledWidth": rect.width * scale,
                "scaledHeight": rect.height * scale,
                "image": b64_image,
            })

        doc.close()

        return {
            "success": True,
            "totalPages": total_pages,
            "renderedPages": pages_to_render,
            "scale": scale,
            "pages": pages,
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "totalPages": 0,
            "pages": [],
        }
