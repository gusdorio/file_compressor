"""
FastAPI application for PDF Toolkit - Compress, Merge, Split, Edit, Extract.

A comprehensive PDF manipulation tool optimized for LLM workflows.
"""

import os
import uuid
import shutil
import zipfile
from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor, as_completed

# Compression module
from .compressor import compress_pdf, CompressionMode, format_size, MODE_DESCRIPTIONS

# New modules
from .merger import merge_pdfs, split_pdf, get_page_count
from .editor import rotate_pages, add_watermark, add_page_numbers, delete_pages
from .extractor import extract_text, extract_images, get_pdf_info, get_page_thumbnails
from .annotator import render_all_pages, apply_annotations, get_pdf_page_info
from .text_editor import extract_text_blocks, apply_text_edits, search_and_replace
from .models import (
    SplitMode,
    WatermarkPosition,
    PageNumberPosition,
    PageNumberFormat,
    ExtractionFormat,
)


# =============================================================================
# CONFIGURATION
# =============================================================================

UPLOAD_DIR = Path("/tmp/pdf_toolkit/uploads")
OUTPUT_DIR = Path("/tmp/pdf_toolkit/outputs")
THUMBNAIL_DIR = Path("/tmp/pdf_toolkit/thumbnails")
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle - create/cleanup temp directories."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    THUMBNAIL_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="PDF Toolkit",
    description="Compress, merge, split, edit, and extract PDF content. Optimized for LLM workflows.",
    version="2.0.0",
    lifespan=lifespan
)

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def save_upload_file(file: UploadFile, job_id: str) -> Path:
    """Save an uploaded file and return its path."""
    safe_filename = "".join(c for c in file.filename if c.isalnum() or c in "._- ").strip()
    if not safe_filename:
        safe_filename = "document.pdf"

    input_path = UPLOAD_DIR / f"{job_id}_{safe_filename}"

    with open(input_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    return input_path


async def save_upload_file_async(file: UploadFile, job_id: str) -> Path:
    """Save an uploaded file asynchronously."""
    safe_filename = "".join(c for c in file.filename if c.isalnum() or c in "._- ").strip()
    if not safe_filename:
        safe_filename = "document.pdf"

    input_path = UPLOAD_DIR / f"{job_id}_{safe_filename}"
    content = await file.read()

    with open(input_path, "wb") as buffer:
        buffer.write(content)

    return input_path


# =============================================================================
# WEB INTERFACE
# =============================================================================

@app.get("/", response_class=HTMLResponse)
async def home():
    """Serve the main web interface."""
    index_path = Path(__file__).parent / "static" / "index.html"
    if index_path.exists():
        return index_path.read_text()
    return "<html><body><h1>PDF Toolkit</h1><p>Static files not found.</p></body></html>"


# =============================================================================
# COMPRESSION ENDPOINTS
# =============================================================================

@app.post("/compress")
async def compress_file(
    file: UploadFile = File(...),
    quality: str = Form(default="llm_aggressive")
):
    """Compress a single PDF file."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    try:
        compression_mode = CompressionMode(quality)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid compression mode. Use: {[m.value for m in CompressionMode]}"
        )

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)

    output_filename = f"{Path(file.filename).stem}_compressed.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = compress_pdf(str(input_path), str(output_path), compression_mode)
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=f"Compression failed: {result.error_message}")

        return {
            "success": True,
            "original_size": format_size(result.input_size),
            "compressed_size": format_size(result.output_size),
            "compression_ratio": f"{result.compression_ratio:.1f}%",
            "original_bytes": result.input_size,
            "compressed_bytes": result.output_size,
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/compress-batch")
async def compress_batch(
    files: List[UploadFile] = File(...),
    quality: str = Form(default="llm_aggressive")
):
    """Compress multiple PDF files."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    try:
        compression_mode = CompressionMode(quality)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid compression mode. Use: {[m.value for m in CompressionMode]}"
        )

    batch_id = str(uuid.uuid4())[:8]
    batch_output_dir = OUTPUT_DIR / batch_id
    batch_output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    successful_files = []
    total_original = 0
    total_compressed = 0

    def process_single_file(file_data: tuple) -> dict:
        idx, filename, content = file_data

        if not filename.lower().endswith('.pdf'):
            return {"index": idx, "filename": filename, "success": False, "error": "Not a PDF file"}

        safe_filename = "".join(c for c in filename if c.isalnum() or c in "._- ").strip()
        if not safe_filename:
            safe_filename = f"document_{idx}.pdf"

        file_id = str(uuid.uuid4())[:6]
        input_path = UPLOAD_DIR / f"{batch_id}_{file_id}_{safe_filename}"
        output_filename = f"{Path(safe_filename).stem}_compressed.pdf"
        output_path = batch_output_dir / output_filename

        try:
            with open(input_path, "wb") as buffer:
                buffer.write(content)

            result = compress_pdf(str(input_path), str(output_path), compression_mode)
            input_path.unlink(missing_ok=True)

            if not result.success:
                return {"index": idx, "filename": filename, "success": False, "error": result.error_message}

            return {
                "index": idx,
                "filename": filename,
                "success": True,
                "original_size": format_size(result.input_size),
                "compressed_size": format_size(result.output_size),
                "compression_ratio": f"{result.compression_ratio:.1f}%",
                "original_bytes": result.input_size,
                "compressed_bytes": result.output_size,
                "output_filename": output_filename,
                "download_url": f"/download/{batch_id}/{output_filename}"
            }

        except Exception as e:
            input_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            return {"index": idx, "filename": filename, "success": False, "error": str(e)}

    # Read all file contents
    file_data_list = []
    for idx, file in enumerate(files):
        content = await file.read()
        file_data_list.append((idx, file.filename, content))

    # Process in parallel
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(process_single_file, fd): fd[1] for fd in file_data_list}
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            if result["success"]:
                successful_files.append(result["output_filename"])
                total_original += result["original_bytes"]
                total_compressed += result["compressed_bytes"]

    results.sort(key=lambda x: x["index"])

    # Create ZIP
    zip_download_url = None
    if successful_files:
        zip_filename = f"compressed_pdfs_{batch_id}.zip"
        zip_path = OUTPUT_DIR / zip_filename

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for filename in successful_files:
                file_path = batch_output_dir / filename
                if file_path.exists():
                    zipf.write(file_path, filename)

        zip_download_url = f"/download-zip/{zip_filename}"

    overall_ratio = (1 - total_compressed / total_original) * 100 if total_original > 0 else 0

    return {
        "success": True,
        "batch_id": batch_id,
        "total_files": len(files),
        "successful": len(successful_files),
        "failed": len(files) - len(successful_files),
        "total_original_size": format_size(total_original),
        "total_compressed_size": format_size(total_compressed),
        "overall_compression_ratio": f"{overall_ratio:.1f}%",
        "zip_download_url": zip_download_url,
        "results": results
    }


@app.get("/modes")
async def get_compression_modes():
    """Get available compression modes."""
    return {
        "modes": [
            {
                "value": mode.value,
                "name": MODE_DESCRIPTIONS[mode]["name"],
                "description": MODE_DESCRIPTIONS[mode]["description"],
                "dpi": MODE_DESCRIPTIONS[mode]["dpi"],
                "best_for": MODE_DESCRIPTIONS[mode]["best_for"],
            }
            for mode in CompressionMode
        ],
        "default": "llm_aggressive"
    }


# =============================================================================
# MERGE ENDPOINTS
# =============================================================================

@app.post("/merge")
async def merge_files(files: List[UploadFile] = File(...)):
    """Merge multiple PDF files into one."""
    if len(files) < 2:
        raise HTTPException(status_code=400, detail="At least 2 files required for merging")

    for file in files:
        if not file.filename.lower().endswith('.pdf'):
            raise HTTPException(status_code=400, detail=f"Not a PDF: {file.filename}")

    job_id = str(uuid.uuid4())[:8]
    input_paths = []

    try:
        # Save all uploaded files
        for idx, file in enumerate(files):
            content = await file.read()
            safe_name = "".join(c for c in file.filename if c.isalnum() or c in "._- ").strip()
            input_path = UPLOAD_DIR / f"{job_id}_{idx}_{safe_name}"
            with open(input_path, "wb") as f:
                f.write(content)
            input_paths.append(str(input_path))

        output_path = OUTPUT_DIR / f"{job_id}_merged.pdf"
        result = merge_pdfs(input_paths, str(output_path))

        # Cleanup input files
        for path in input_paths:
            Path(path).unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "total_pages": result.total_pages,
            "source_files": result.source_files,
            "output_size": result.output_size_formatted,
            "download_url": f"/download/{job_id}_merged.pdf",
            "filename": "merged.pdf"
        }

    except HTTPException:
        raise
    except Exception as e:
        for path in input_paths:
            Path(path).unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# SPLIT ENDPOINTS
# =============================================================================

@app.post("/split")
async def split_file(
    file: UploadFile = File(...),
    mode: str = Form(default="ranges"),
    pages: str = Form(default=""),
    interval: int = Form(default=1)
):
    """Split a PDF into multiple files."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    try:
        split_mode = SplitMode(mode)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid split mode. Use: {[m.value for m in SplitMode]}"
        )

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_dir = OUTPUT_DIR / job_id
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        base_name = Path(file.filename).stem
        result = split_pdf(
            str(input_path),
            str(output_dir),
            split_mode,
            pages=pages,
            interval=interval,
            base_filename=base_name
        )

        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        # Create ZIP if multiple files
        output_files = []
        for path in result.output_files:
            filename = Path(path).name
            output_files.append({
                "filename": filename,
                "download_url": f"/download/{job_id}/{filename}"
            })

        zip_download_url = None
        if len(output_files) > 1:
            zip_filename = f"split_{job_id}.zip"
            zip_path = OUTPUT_DIR / zip_filename

            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for path in result.output_files:
                    zipf.write(path, Path(path).name)

            zip_download_url = f"/download-zip/{zip_filename}"

        return {
            "success": True,
            "files": output_files,
            "file_count": len(output_files),
            "zip_download_url": zip_download_url
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# EDIT ENDPOINTS
# =============================================================================

@app.post("/rotate")
async def rotate_file(
    file: UploadFile = File(...),
    degrees: int = Form(default=90),
    pages: Optional[str] = Form(default=None)
):
    """Rotate pages in a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    if degrees not in (90, 180, 270):
        raise HTTPException(status_code=400, detail="Degrees must be 90, 180, or 270")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_filename = f"{Path(file.filename).stem}_rotated.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = rotate_pages(str(input_path), str(output_path), degrees, pages)
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "pages_rotated": result.pages_rotated,
            "degrees": result.rotation_degrees,
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/watermark")
async def watermark_file(
    file: UploadFile = File(...),
    text: str = Form(...),
    position: str = Form(default="diagonal"),
    opacity: float = Form(default=0.3),
    font_size: int = Form(default=60),
    pages: Optional[str] = Form(default=None)
):
    """Add a text watermark to a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    try:
        pos = WatermarkPosition(position)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid position. Use: {[p.value for p in WatermarkPosition]}"
        )

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_filename = f"{Path(file.filename).stem}_watermarked.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = add_watermark(
            str(input_path), str(output_path),
            text=text, position=pos, opacity=opacity,
            font_size=font_size, pages=pages
        )
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "pages_watermarked": result.pages_watermarked,
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/page-numbers")
async def add_page_numbers_endpoint(
    file: UploadFile = File(...),
    position: str = Form(default="bottom_center"),
    format_type: str = Form(default="number"),
    start_number: int = Form(default=1),
    font_size: int = Form(default=10),
    skip_first: bool = Form(default=False)
):
    """Add page numbers to a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    try:
        pos = PageNumberPosition(position)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid position. Use: {[p.value for p in PageNumberPosition]}"
        )

    try:
        fmt = PageNumberFormat(format_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid format. Use: {[f.value for f in PageNumberFormat]}"
        )

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_filename = f"{Path(file.filename).stem}_numbered.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = add_page_numbers(
            str(input_path), str(output_path),
            position=pos, format_type=fmt,
            start_number=start_number, font_size=font_size,
            skip_first=skip_first
        )
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "pages_numbered": result.pages_numbered,
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/delete-pages")
async def delete_pages_endpoint(
    file: UploadFile = File(...),
    pages: str = Form(...)
):
    """Delete specific pages from a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_filename = f"{Path(file.filename).stem}_edited.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = delete_pages(str(input_path), str(output_path), pages)
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "pages_deleted": result.pages_rotated,  # Repurposed field
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# EXTRACTION ENDPOINTS
# =============================================================================

@app.post("/extract-text")
async def extract_text_endpoint(
    file: UploadFile = File(...),
    format_type: str = Form(default="text"),
    pages: Optional[str] = Form(default=None)
):
    """Extract text from a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    try:
        fmt = ExtractionFormat(format_type)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid format. Use: {[f.value for f in ExtractionFormat]}"
        )

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)

    try:
        result = extract_text(str(input_path), fmt, pages)
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        # Determine file extension for download
        ext_map = {"text": "txt", "markdown": "md", "json": "json"}
        ext = ext_map.get(format_type, "txt")
        output_filename = f"{Path(file.filename).stem}_extracted.{ext}"
        output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

        # Save text content for download
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result.text_content)

        return {
            "success": True,
            "page_count": result.page_count,
            "character_count": result.character_count,
            "format": result.format_used,
            "text_preview": result.text_content[:1000] + ("..." if len(result.text_content) > 1000 else ""),
            "download_url": f"/download/{job_id}_{output_filename}",
            "filename": output_filename
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/extract-images")
async def extract_images_endpoint(
    file: UploadFile = File(...),
    pages: Optional[str] = Form(default=None),
    min_size: int = Form(default=100)
):
    """Extract images from a PDF."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_dir = OUTPUT_DIR / f"{job_id}_images"

    try:
        result = extract_images(str(input_path), str(output_dir), pages, min_size)
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        if result.image_count == 0:
            return {
                "success": True,
                "image_count": 0,
                "message": "No images found in the PDF",
                "files": [],
                "zip_download_url": None
            }

        # Create ZIP of images
        zip_filename = f"images_{job_id}.zip"
        zip_path = OUTPUT_DIR / zip_filename

        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for path in result.image_paths:
                zipf.write(path, Path(path).name)

        return {
            "success": True,
            "image_count": result.image_count,
            "files": [Path(p).name for p in result.image_paths],
            "zip_download_url": f"/download-zip/{zip_filename}"
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/pdf-info")
async def get_info_endpoint(file: UploadFile = File(...)):
    """Get information about a PDF file."""
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)

    try:
        info = get_pdf_info(str(input_path))
        input_path.unlink(missing_ok=True)

        return {
            "success": True,
            "filename": file.filename,
            "page_count": info.page_count,
            "file_size": info.file_size_formatted,
            "is_encrypted": info.is_encrypted,
            "has_toc": info.has_toc,
            "image_count": info.image_count,
            "metadata": info.metadata
        }

    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# DOWNLOAD ENDPOINTS
# =============================================================================

@app.get("/download-zip/{filename}")
async def download_zip(filename: str):
    """Download a ZIP file."""
    file_path = OUTPUT_DIR / filename

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="ZIP file not found")

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/zip"
    )


@app.get("/download/{batch_id}/{filename}")
async def download_batch_file(batch_id: str, filename: str):
    """Download a file from a batch job."""
    file_path = OUTPUT_DIR / batch_id / filename

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    # Determine media type
    media_type = "application/pdf"
    if filename.endswith('.txt'):
        media_type = "text/plain"
    elif filename.endswith('.md'):
        media_type = "text/markdown"
    elif filename.endswith('.json'):
        media_type = "application/json"

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type=media_type
    )


@app.get("/download/{filename}")
async def download_file(filename: str):
    """Download a processed file."""
    file_path = OUTPUT_DIR / filename

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    # Extract original filename (remove job_id prefix)
    download_name = "_".join(filename.split("_")[1:]) if "_" in filename else filename

    # Determine media type
    media_type = "application/pdf"
    if filename.endswith('.txt'):
        media_type = "text/plain"
    elif filename.endswith('.md'):
        media_type = "text/markdown"
    elif filename.endswith('.json'):
        media_type = "application/json"

    return FileResponse(
        path=str(file_path),
        filename=download_name,
        media_type=media_type
    )


# =============================================================================
# ANNOTATION ENDPOINTS
# =============================================================================

@app.post("/annotate/upload")
async def upload_for_annotation(file: UploadFile = File(...)):
    """
    Upload a PDF for annotation and render all pages.

    Returns rendered page images and metadata for the annotation UI.
    """
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)

    try:
        # Render all pages as images
        result = render_all_pages(str(input_path), scale=1.5, max_pages=100)

        if not result.get("success", False):
            input_path.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail=result.get("error", "Failed to render PDF"))

        # Keep the file for later annotation saving
        return {
            "success": True,
            "jobId": job_id,
            "filename": file.filename,
            "filePath": str(input_path),
            "totalPages": result["totalPages"],
            "renderedPages": result["renderedPages"],
            "scale": result["scale"],
            "pages": result["pages"],
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/annotate/save")
async def save_annotations(
    job_id: str = Form(...),
    file_path: str = Form(...),
    annotations: str = Form(...),  # JSON string of annotations
    scale: float = Form(default=1.5),
):
    """
    Save annotations to the PDF.

    Receives the job_id, file path, and annotations as JSON.
    Applies annotations and returns the modified PDF.
    """
    import json

    # Validate file path
    input_path = Path(file_path)
    if not input_path.exists():
        raise HTTPException(status_code=404, detail="Source file not found. Please re-upload.")

    # Parse annotations
    try:
        annotations_list = json.loads(annotations)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid annotations JSON")

    # Generate output path
    output_filename = f"{job_id}_annotated.pdf"
    output_path = OUTPUT_DIR / output_filename

    try:
        result = apply_annotations(
            str(input_path),
            str(output_path),
            annotations_list,
            scale=scale
        )

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "annotationsAdded": result.annotations_added,
            "downloadUrl": f"/download/{output_filename}",
            "filename": "annotated.pdf",
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/annotate/render-page")
async def render_single_page(
    file_path: str = Form(...),
    page: int = Form(...),
    scale: float = Form(default=1.5),
):
    """
    Render a single page of a PDF.

    Used for lazy loading of pages in the viewer.
    """
    from .annotator import render_page_to_image

    input_path = Path(file_path)
    if not input_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    try:
        image_data = render_page_to_image(str(input_path), page, scale)

        if image_data is None:
            raise HTTPException(status_code=400, detail="Failed to render page")

        # Get page dimensions
        info = get_pdf_page_info(str(input_path))
        page_info = info.get("pages", [])[page] if page < len(info.get("pages", [])) else {}

        return {
            "success": True,
            "page": page,
            "width": page_info.get("width", 0),
            "height": page_info.get("height", 0),
            "scaledWidth": page_info.get("width", 0) * scale,
            "scaledHeight": page_info.get("height", 0) * scale,
            "image": image_data,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# TEXT EDITING ENDPOINTS
# =============================================================================

@app.post("/edit-text/upload")
async def upload_for_text_editing(file: UploadFile = File(...)):
    """
    Upload a PDF for text editing and extract all text blocks.

    Returns rendered page images with text blocks that can be edited.
    """
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)

    try:
        # Extract text blocks with positions
        result = extract_text_blocks(str(input_path), scale=1.5)

        if not result.get("success", False):
            input_path.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail=result.get("error", "Failed to extract text"))

        # Keep the file for later editing
        return {
            "success": True,
            "jobId": job_id,
            "filename": file.filename,
            "filePath": str(input_path),
            "totalPages": result["totalPages"],
            "scale": result["scale"],
            "pages": result["pages"],
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/edit-text/save")
async def save_text_edits(
    job_id: str = Form(...),
    file_path: str = Form(...),
    edits: str = Form(...),  # JSON string of edits
):
    """
    Save text edits to the PDF.

    Receives edits as JSON array with each edit containing:
    - page: Page number (0-indexed)
    - pdfX0, pdfY0, pdfX1, pdfY1: Bounding box
    - originalText: Original text
    - newText: Replacement text
    - fontSize: Font size
    - color: Hex color
    """
    import json

    # Validate file path
    input_path = Path(file_path)
    if not input_path.exists():
        raise HTTPException(status_code=404, detail="Source file not found. Please re-upload.")

    # Parse edits
    try:
        edits_list = json.loads(edits)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid edits JSON")

    # Generate output path
    output_filename = f"{job_id}_edited.pdf"
    output_path = OUTPUT_DIR / output_filename

    try:
        result = apply_text_edits(
            str(input_path),
            str(output_path),
            edits_list
        )

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "editsApplied": result.edits_applied,
            "downloadUrl": f"/download/{output_filename}",
            "filename": "edited.pdf",
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/edit-text/search-replace")
async def search_replace_text(
    file: UploadFile = File(...),
    search_text: str = Form(...),
    replace_text: str = Form(default=""),
    case_sensitive: bool = Form(default=False),
    pages: Optional[str] = Form(default=None),
):
    """
    Search and replace text throughout a PDF.
    """
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    if not search_text:
        raise HTTPException(status_code=400, detail="Search text is required")

    job_id = str(uuid.uuid4())[:8]
    input_path = await save_upload_file_async(file, job_id)
    output_filename = f"{Path(file.filename).stem}_edited.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        result = search_and_replace(
            str(input_path),
            str(output_path),
            search_text=search_text,
            replace_text=replace_text,
            case_sensitive=case_sensitive,
            pages=pages
        )

        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(status_code=500, detail=result.error_message)

        return {
            "success": True,
            "replacements": result.edits_applied,
            "downloadUrl": f"/download/{job_id}_{output_filename}",
            "filename": output_filename,
        }

    except HTTPException:
        raise
    except Exception as e:
        input_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# UTILITY ENDPOINTS
# =============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "pdf-toolkit", "version": "2.1.0"}


@app.delete("/cleanup/{filename}")
async def cleanup_file(filename: str):
    """Delete a file from the server."""
    file_path = OUTPUT_DIR / filename
    if file_path.exists():
        file_path.unlink()
        return {"status": "deleted"}
    return {"status": "not_found"}
