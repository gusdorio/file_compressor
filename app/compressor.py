"""
PDF Compression module with hybrid two-pass approach optimized for LLM workflows.

This module uses a combination of:
1. Ghostscript (Pass 1): Lossy compression - image downsampling, JPEG compression, image removal
2. PyMuPDF (Pass 2): Lossless optimization - garbage collection, deflate, object streams

Compression modes:
- text_only: Removes ALL images, keeps only text (maximum compression)
- llm_aggressive: 72 DPI, very aggressive - best balance for LLM workflows
- llm_balanced: 120 DPI, moderate compression with decent image quality
- quality: 300 DPI, preserves diagrams and charts

Sources:
- https://ghostscript.com/blog/optimizing-pdfs.html
- https://gist.github.com/ahmed-musallam/27de7d7c5ac68ecbd1ed65b6b48416f9
- https://artifex.com/blog/optimizing-pdf-file-size-with-pymupdf-three-essential-techniques
- https://pymupdf.readthedocs.io/en/latest/document.html#Document.save
"""

import subprocess
import os
import tempfile
from pathlib import Path
from dataclasses import dataclass
from enum import Enum
from typing import Optional, List

import fitz  # PyMuPDF


class CompressionMode(str, Enum):
    """
    Compression modes optimized for different use cases.

    For LLM workflows where you need text extraction:
    - TEXT_ONLY: Maximum compression, removes all images
    - LLM_AGGRESSIVE: Best balance - 72 DPI, aggressive settings

    For general use:
    - LLM_BALANCED: 120 DPI, decent images
    - QUALITY: 300 DPI, preserves visual quality
    """
    TEXT_ONLY = "text_only"           # Remove all images - MAXIMUM compression
    LLM_AGGRESSIVE = "llm_aggressive" # 72 DPI - Best for LLM text extraction
    LLM_BALANCED = "llm_balanced"     # 120 DPI - Good compression, some image quality
    QUALITY = "quality"               # 300 DPI - Preserves diagrams/charts


# Legacy alias for backward compatibility
QualityPreset = CompressionMode


@dataclass
class CompressionResult:
    success: bool
    input_size: int
    output_size: int
    compression_ratio: float
    output_path: str
    error_message: Optional[str] = None
    mode_used: Optional[str] = None
    passes_applied: Optional[List[str]] = None


def get_file_size(path: str) -> int:
    """Get file size in bytes."""
    return os.path.getsize(path)


def format_size(size_bytes: int) -> str:
    """Format bytes to human readable string."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} TB"


def _build_ghostscript_command(
    input_path: str,
    output_path: str,
    mode: CompressionMode
) -> List[str]:
    """
    Build Ghostscript command with optimized settings for each mode.

    Key optimizations applied:
    - DetectDuplicateImages: Finds and reuses duplicate images
    - CompressFonts: Compresses embedded fonts
    - DownsampleThreshold=1.0: Always downsample (default 1.5 skips many images)
    - Bicubic downsampling: Best quality for the size
    """

    # Base command - common to all modes
    base_cmd = [
        'gs',
        '-sDEVICE=pdfwrite',
        '-dCompatibilityLevel=1.4',
        '-dNOPAUSE',
        '-dQUIET',
        '-dBATCH',
        '-dAutoRotatePages=/None',
        '-dDetectDuplicateImages=true',
        '-dCompressFonts=true',
        '-dSubsetFonts=true',
        '-dEmbedAllFonts=true',
    ]

    if mode == CompressionMode.TEXT_ONLY:
        # MAXIMUM COMPRESSION: Remove ALL images, keep only text
        # This is ideal for LLM text extraction where images are irrelevant
        # Uses -dFILTERIMAGE to strip all raster images
        mode_specific = [
            '-dFILTERIMAGE',  # Remove all images!
            '-dPDFSETTINGS=/screen',
        ]

    elif mode == CompressionMode.LLM_AGGRESSIVE:
        # AGGRESSIVE: 72 DPI with maximum compression settings
        # Best for LLM workflows - preserves text perfectly, tiny images
        mode_specific = [
            '-dPDFSETTINGS=/screen',
            # Force downsampling of ALL images
            '-dDownsampleColorImages=true',
            '-dDownsampleGrayImages=true',
            '-dDownsampleMonoImages=true',
            # Target resolution: 72 DPI (very small)
            '-dColorImageResolution=72',
            '-dGrayImageResolution=72',
            '-dMonoImageResolution=72',
            # Threshold 1.0 = always downsample (default 1.5 skips many)
            '-dColorImageDownsampleThreshold=1.0',
            '-dGrayImageDownsampleThreshold=1.0',
            '-dMonoImageDownsampleThreshold=1.0',
            # Bicubic for best quality at small size
            '-dColorImageDownsampleType=/Bicubic',
            '-dGrayImageDownsampleType=/Bicubic',
            # JPEG compression for color/gray
            '-dAutoFilterColorImages=false',
            '-dAutoFilterGrayImages=false',
            '-dColorImageFilter=/DCTEncode',
            '-dGrayImageFilter=/DCTEncode',
            # JPEG quality (0-100, lower = smaller)
            '-dJPEGQ=40',
        ]

    elif mode == CompressionMode.LLM_BALANCED:
        # BALANCED: 120 DPI - reasonable images, good compression
        # Use when you need some image quality but still want size reduction
        mode_specific = [
            '-dPDFSETTINGS=/ebook',
            '-dDownsampleColorImages=true',
            '-dDownsampleGrayImages=true',
            '-dDownsampleMonoImages=true',
            # Target resolution: 120 DPI
            '-dColorImageResolution=120',
            '-dGrayImageResolution=120',
            '-dMonoImageResolution=120',
            # Always downsample
            '-dColorImageDownsampleThreshold=1.0',
            '-dGrayImageDownsampleThreshold=1.0',
            '-dMonoImageDownsampleThreshold=1.0',
            '-dColorImageDownsampleType=/Bicubic',
            '-dGrayImageDownsampleType=/Bicubic',
            '-dAutoFilterColorImages=false',
            '-dAutoFilterGrayImages=false',
            '-dColorImageFilter=/DCTEncode',
            '-dGrayImageFilter=/DCTEncode',
            '-dJPEGQ=60',
        ]

    elif mode == CompressionMode.QUALITY:
        # QUALITY: 300 DPI - preserves diagrams and charts
        # Use for technical documents where visuals matter
        mode_specific = [
            '-dPDFSETTINGS=/printer',
            '-dDownsampleColorImages=true',
            '-dDownsampleGrayImages=true',
            '-dDownsampleMonoImages=true',
            '-dColorImageResolution=300',
            '-dGrayImageResolution=300',
            '-dMonoImageResolution=300',
            '-dColorImageDownsampleThreshold=1.0',
            '-dGrayImageDownsampleThreshold=1.0',
            '-dMonoImageDownsampleThreshold=1.0',
            '-dColorImageDownsampleType=/Bicubic',
            '-dGrayImageDownsampleType=/Bicubic',
            '-dJPEGQ=85',
        ]
    else:
        # Fallback to aggressive
        mode_specific = ['-dPDFSETTINGS=/screen']

    # Output file specification (must come last before input)
    output_spec = [f'-sOutputFile={output_path}', input_path]

    return base_cmd + mode_specific + output_spec


def _optimize_with_pymupdf(input_path: str, output_path: str) -> bool:
    """
    Apply PyMuPDF lossless optimization to a PDF.

    This pass applies:
    - garbage=4: Maximum garbage collection (removes unused objects, compacts xref,
                 merges duplicate objects, checks stream object duplication)
    - deflate=True: Applies zlib compression to uncompressed streams
    - deflate_images=True: Compress image streams
    - deflate_fonts=True: Compress font streams

    Returns:
        True if optimization was successful and reduced file size, False otherwise
    """
    try:
        input_size = get_file_size(input_path)

        # Open and optimize with PyMuPDF
        doc = fitz.open(input_path)

        # Save with maximum optimization settings
        # garbage=4: Maximum garbage collection
        #   - 1: remove unused objects
        #   - 2: compact xref table
        #   - 3: merge duplicate objects
        #   - 4: check stream objects for duplication (thorough but slower)
        # deflate=True: compress uncompressed streams
        # deflate_images=True: also compress image streams
        # deflate_fonts=True: also compress font streams
        doc.save(
            output_path,
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            linear=False,  # Don't linearize (adds overhead)
            clean=True,    # Clean content streams
        )
        doc.close()

        # Check if we actually reduced size
        output_size = get_file_size(output_path)

        # If PyMuPDF made the file larger, this pass wasn't helpful
        return output_size < input_size

    except Exception as e:
        # If PyMuPDF fails, we'll just use the Ghostscript output
        print(f"PyMuPDF optimization failed: {e}")
        return False


def compress_pdf(
    input_path: str,
    output_path: str,
    quality: CompressionMode = CompressionMode.LLM_AGGRESSIVE
) -> CompressionResult:
    """
    Compress a PDF file using a hybrid two-pass approach.

    Pass 1 (Ghostscript): Lossy compression
        - Image downsampling/removal
        - JPEG compression
        - Font subsetting

    Pass 2 (PyMuPDF): Lossless optimization
        - Garbage collection (removes unused objects)
        - Stream compression (deflate)
        - Object deduplication

    Args:
        input_path: Path to the input PDF file
        output_path: Path for the compressed output file
        quality: Compression mode (default: LLM_AGGRESSIVE for best results)

    Returns:
        CompressionResult with compression statistics

    Recommended modes for LLM workflows:
        - TEXT_ONLY: Use when you only need text extraction (maximum compression)
        - LLM_AGGRESSIVE: Best balance for most LLM use cases (recommended default)
    """
    input_path = str(Path(input_path).resolve())
    output_path = str(Path(output_path).resolve())
    passes_applied = []

    if not os.path.exists(input_path):
        return CompressionResult(
            success=False,
            input_size=0,
            output_size=0,
            compression_ratio=0,
            output_path=output_path,
            error_message=f"Input file not found: {input_path}"
        )

    input_size = get_file_size(input_path)

    # Create a temporary file for intermediate result
    temp_fd, temp_path = tempfile.mkstemp(suffix='.pdf')
    os.close(temp_fd)

    try:
        # ==========================================
        # PASS 1: Ghostscript (Lossy Compression)
        # ==========================================
        gs_command = _build_ghostscript_command(input_path, temp_path, quality)

        result = subprocess.run(
            gs_command,
            capture_output=True,
            text=True,
            timeout=600  # 10 minute timeout for large files
        )

        if result.returncode != 0:
            error_msg = result.stderr.strip() if result.stderr else "Unknown Ghostscript error"
            # Clean up temp file
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            return CompressionResult(
                success=False,
                input_size=input_size,
                output_size=0,
                compression_ratio=0,
                output_path=output_path,
                error_message=f"Ghostscript error: {error_msg}",
                mode_used=quality.value
            )

        # Check if Ghostscript output was created
        if not os.path.exists(temp_path):
            return CompressionResult(
                success=False,
                input_size=input_size,
                output_size=0,
                compression_ratio=0,
                output_path=output_path,
                error_message="Ghostscript output file was not created",
                mode_used=quality.value
            )

        passes_applied.append("ghostscript")
        gs_output_size = get_file_size(temp_path)

        # ==========================================
        # PASS 2: PyMuPDF (Lossless Optimization)
        # ==========================================
        pymupdf_success = _optimize_with_pymupdf(temp_path, output_path)

        if pymupdf_success:
            passes_applied.append("pymupdf")
            # PyMuPDF reduced size further, use its output
            final_size = get_file_size(output_path)
        else:
            # PyMuPDF didn't help or failed, use Ghostscript output directly
            # Copy temp file to output path
            import shutil
            shutil.copy2(temp_path, output_path)
            final_size = gs_output_size

        # Clean up temp file
        if os.path.exists(temp_path):
            os.unlink(temp_path)

        # Calculate compression ratio
        compression_ratio = (1 - final_size / input_size) * 100 if input_size > 0 else 0

        return CompressionResult(
            success=True,
            input_size=input_size,
            output_size=final_size,
            compression_ratio=compression_ratio,
            output_path=output_path,
            mode_used=quality.value,
            passes_applied=passes_applied
        )

    except subprocess.TimeoutExpired:
        # Clean up temp file
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return CompressionResult(
            success=False,
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            output_path=output_path,
            error_message="Compression timed out (exceeded 10 minutes)",
            mode_used=quality.value
        )
    except Exception as e:
        # Clean up temp file
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        return CompressionResult(
            success=False,
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            output_path=output_path,
            error_message=str(e),
            mode_used=quality.value
        )


def extract_text(input_path: str) -> str:
    """
    Extract text from a PDF using PyMuPDF.

    This is useful for preparing content for LLM processing.

    Args:
        input_path: Path to the PDF file

    Returns:
        Extracted text as a string
    """
    doc = fitz.open(input_path)
    text_parts = []

    for page in doc:
        text_parts.append(page.get_text())

    doc.close()
    return "\n".join(text_parts)


def get_pdf_info(input_path: str) -> dict:
    """
    Get information about a PDF file.

    Args:
        input_path: Path to the PDF file

    Returns:
        Dictionary with PDF metadata and statistics
    """
    doc = fitz.open(input_path)

    info = {
        "page_count": doc.page_count,
        "metadata": doc.metadata,
        "file_size": get_file_size(input_path),
        "file_size_formatted": format_size(get_file_size(input_path)),
        "is_encrypted": doc.is_encrypted,
        "has_toc": len(doc.get_toc()) > 0,
    }

    # Count images across all pages
    image_count = 0
    for page in doc:
        image_count += len(page.get_images())

    info["image_count"] = image_count

    doc.close()
    return info


# Compression mode descriptions for UI
MODE_DESCRIPTIONS = {
    CompressionMode.TEXT_ONLY: {
        "name": "Text Only (Maximum)",
        "description": "Removes ALL images. Maximum compression for pure text extraction with LLMs.",
        "dpi": "N/A",
        "best_for": "LLM text extraction, RAG pipelines, maximum size reduction"
    },
    CompressionMode.LLM_AGGRESSIVE: {
        "name": "LLM Aggressive (72 DPI)",
        "description": "Very aggressive compression. Keeps tiny images, perfect text quality.",
        "dpi": "72",
        "best_for": "LLM workflows where some images might be referenced"
    },
    CompressionMode.LLM_BALANCED: {
        "name": "LLM Balanced (120 DPI)",
        "description": "Good compression with readable images. Balanced approach.",
        "dpi": "120",
        "best_for": "Documents with diagrams you want to keep somewhat visible"
    },
    CompressionMode.QUALITY: {
        "name": "Quality (300 DPI)",
        "description": "Preserves image quality. Moderate compression.",
        "dpi": "300",
        "best_for": "Technical documents where visual fidelity matters"
    },
}
