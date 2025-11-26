"""
PDF Compression module using Ghostscript.

Quality presets optimized for LLM text extraction:
- ebook: 150 DPI, good balance for text-heavy PDFs (recommended for books)
- printer: 300 DPI, better for diagrams/charts
- prepress: 300 DPI, highest quality, moderate compression
- screen: 72 DPI, maximum compression (not recommended for LLM use)
"""

import subprocess
import os
from pathlib import Path
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class QualityPreset(str, Enum):
    EBOOK = "ebook"
    PRINTER = "printer"
    PREPRESS = "prepress"
    SCREEN = "screen"


@dataclass
class CompressionResult:
    success: bool
    input_size: int
    output_size: int
    compression_ratio: float
    output_path: str
    error_message: Optional[str] = None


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


def compress_pdf(
    input_path: str,
    output_path: str,
    quality: QualityPreset = QualityPreset.EBOOK
) -> CompressionResult:
    """
    Compress a PDF file using Ghostscript.

    Args:
        input_path: Path to the input PDF file
        output_path: Path for the compressed output file
        quality: Quality preset (ebook recommended for LLM workflows)

    Returns:
        CompressionResult with compression statistics
    """
    input_path = str(Path(input_path).resolve())
    output_path = str(Path(output_path).resolve())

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

    # Ghostscript command for PDF compression
    # -dPDFSETTINGS controls compression level:
    #   /screen   - 72 dpi (lowest quality, smallest size)
    #   /ebook    - 150 dpi (good for text, recommended for LLMs)
    #   /printer  - 300 dpi (good for diagrams)
    #   /prepress - 300 dpi (highest quality)
    gs_command = [
        'gs',
        '-sDEVICE=pdfwrite',
        '-dCompatibilityLevel=1.4',
        f'-dPDFSETTINGS=/{quality.value}',
        '-dNOPAUSE',
        '-dQUIET',
        '-dBATCH',
        '-dAutoRotatePages=/None',  # Preserve page orientation
        '-dColorImageDownsampleType=/Bicubic',
        '-dGrayImageDownsampleType=/Bicubic',
        f'-sOutputFile={output_path}',
        input_path
    ]

    try:
        result = subprocess.run(
            gs_command,
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout for large files
        )

        if result.returncode != 0:
            return CompressionResult(
                success=False,
                input_size=input_size,
                output_size=0,
                compression_ratio=0,
                output_path=output_path,
                error_message=f"Ghostscript error: {result.stderr}"
            )

        output_size = get_file_size(output_path)
        compression_ratio = (1 - output_size / input_size) * 100 if input_size > 0 else 0

        return CompressionResult(
            success=True,
            input_size=input_size,
            output_size=output_size,
            compression_ratio=compression_ratio,
            output_path=output_path
        )

    except subprocess.TimeoutExpired:
        return CompressionResult(
            success=False,
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            output_path=output_path,
            error_message="Compression timed out (exceeded 5 minutes)"
        )
    except Exception as e:
        return CompressionResult(
            success=False,
            input_size=input_size,
            output_size=0,
            compression_ratio=0,
            output_path=output_path,
            error_message=str(e)
        )
