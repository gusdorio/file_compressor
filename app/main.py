"""
FastAPI application for PDF compression web interface.

Provides endpoints for:
- Single and batch file upload and compression
- ZIP download for batch operations
- Direct download of compressed files
- Compression statistics
"""

import os
import uuid
import shutil
import zipfile
from pathlib import Path
from typing import List
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor, as_completed

from .compressor import compress_pdf, CompressionMode, format_size, MODE_DESCRIPTIONS


# Configuration
UPLOAD_DIR = Path("/tmp/pdf_compressor/uploads")
OUTPUT_DIR = Path("/tmp/pdf_compressor/outputs")
MAX_FILE_SIZE = 500 * 1024 * 1024  # 500MB max (no practical limit for internal use)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle - create/cleanup temp directories."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    yield
    # Cleanup on shutdown (optional - comment out to preserve files)
    # shutil.rmtree(UPLOAD_DIR, ignore_errors=True)
    # shutil.rmtree(OUTPUT_DIR, ignore_errors=True)


app = FastAPI(
    title="PDF Compressor",
    description="Compress PDF files for LLM workflows while preserving text quality",
    version="1.0.0",
    lifespan=lifespan
)

# Mount static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/", response_class=HTMLResponse)
async def home():
    """Serve the main web interface."""
    index_path = Path(__file__).parent / "static" / "index.html"
    if index_path.exists():
        return index_path.read_text()
    return """
    <html>
        <body>
            <h1>PDF Compressor</h1>
            <p>Static files not found. Please check the installation.</p>
        </body>
    </html>
    """


@app.post("/compress")
async def compress_file(
    file: UploadFile = File(...),
    quality: str = Form(default="llm_aggressive")
):
    """
    Upload and compress a PDF file.

    Args:
        file: PDF file to compress
        quality: Compression mode (text_only, llm_aggressive, llm_balanced, quality)

    Returns:
        JSON with compression results and download URL
    """
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported"
        )

    # Validate compression mode
    try:
        compression_mode = CompressionMode(quality)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid compression mode. Use: {[m.value for m in CompressionMode]}"
        )

    # Generate unique ID for this compression job
    job_id = str(uuid.uuid4())[:8]

    # Create safe filename
    safe_filename = "".join(c for c in file.filename if c.isalnum() or c in "._- ").strip()
    if not safe_filename:
        safe_filename = "document.pdf"

    input_path = UPLOAD_DIR / f"{job_id}_{safe_filename}"
    output_filename = f"{Path(safe_filename).stem}_compressed.pdf"
    output_path = OUTPUT_DIR / f"{job_id}_{output_filename}"

    try:
        # Save uploaded file
        with open(input_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        # Compress the PDF
        result = compress_pdf(
            str(input_path),
            str(output_path),
            compression_mode
        )

        # Clean up input file
        input_path.unlink(missing_ok=True)

        if not result.success:
            raise HTTPException(
                status_code=500,
                detail=f"Compression failed: {result.error_message}"
            )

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
        # Clean up on error
        input_path.unlink(missing_ok=True)
        output_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/compress-batch")
async def compress_batch(
    files: List[UploadFile] = File(...),
    quality: str = Form(default="llm_aggressive")
):
    """
    Upload and compress multiple PDF files.

    Args:
        files: List of PDF files to compress
        quality: Compression mode (text_only, llm_aggressive, llm_balanced, quality)

    Returns:
        JSON with compression results for each file and ZIP download URL
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    # Validate compression mode
    try:
        compression_mode = CompressionMode(quality)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid compression mode. Use: {[m.value for m in CompressionMode]}"
        )

    # Generate batch ID for this job
    batch_id = str(uuid.uuid4())[:8]
    batch_output_dir = OUTPUT_DIR / batch_id
    batch_output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    successful_files = []
    total_original = 0
    total_compressed = 0

    def process_single_file(file_data: tuple) -> dict:
        """Process a single file - designed for thread pool execution."""
        idx, filename, content = file_data

        # Validate file type
        if not filename.lower().endswith('.pdf'):
            return {
                "index": idx,
                "filename": filename,
                "success": False,
                "error": "Not a PDF file"
            }

        # Create safe filename
        safe_filename = "".join(c for c in filename if c.isalnum() or c in "._- ").strip()
        if not safe_filename:
            safe_filename = f"document_{idx}.pdf"

        file_id = str(uuid.uuid4())[:6]
        input_path = UPLOAD_DIR / f"{batch_id}_{file_id}_{safe_filename}"
        output_filename = f"{Path(safe_filename).stem}_compressed.pdf"
        output_path = batch_output_dir / output_filename

        try:
            # Save uploaded file
            with open(input_path, "wb") as buffer:
                buffer.write(content)

            # Compress the PDF
            result = compress_pdf(
                str(input_path),
                str(output_path),
                compression_mode
            )

            # Clean up input file
            input_path.unlink(missing_ok=True)

            if not result.success:
                return {
                    "index": idx,
                    "filename": filename,
                    "success": False,
                    "error": result.error_message
                }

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
            # Clean up on error
            input_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            return {
                "index": idx,
                "filename": filename,
                "success": False,
                "error": str(e)
            }

    # Read all file contents first (required for async -> sync thread pool)
    file_data_list = []
    for idx, file in enumerate(files):
        content = await file.read()
        file_data_list.append((idx, file.filename, content))

    # Process files in parallel using thread pool
    with ThreadPoolExecutor(max_workers=4) as executor:
        future_to_file = {
            executor.submit(process_single_file, file_data): file_data[1]
            for file_data in file_data_list
        }

        for future in as_completed(future_to_file):
            result = future.result()
            results.append(result)

            if result["success"]:
                successful_files.append(result["output_filename"])
                total_original += result["original_bytes"]
                total_compressed += result["compressed_bytes"]

    # Sort results by original index
    results.sort(key=lambda x: x["index"])

    # Create ZIP file if there are successful compressions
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

    # Calculate overall stats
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


@app.get("/download-zip/{filename}")
async def download_zip(filename: str):
    """
    Download a ZIP file containing compressed PDFs.

    Args:
        filename: Name of the ZIP file to download
    """
    file_path = OUTPUT_DIR / filename

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="ZIP file not found. It may have been cleaned up."
        )

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/zip"
    )


@app.get("/download/{batch_id}/{filename}")
async def download_batch_file(batch_id: str, filename: str):
    """
    Download an individual compressed PDF from a batch job.

    Args:
        batch_id: The batch job ID
        filename: Name of the compressed file to download
    """
    file_path = OUTPUT_DIR / batch_id / filename

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="File not found. It may have been cleaned up."
        )

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/pdf"
    )


@app.get("/download/{filename}")
async def download_file(filename: str):
    """
    Download a compressed PDF file.

    Args:
        filename: Name of the compressed file to download
    """
    file_path = OUTPUT_DIR / filename

    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail="File not found. It may have been cleaned up."
        )

    # Extract original filename (remove job_id prefix)
    download_name = "_".join(filename.split("_")[1:]) if "_" in filename else filename

    return FileResponse(
        path=str(file_path),
        filename=download_name,
        media_type="application/pdf"
    )


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "pdf-compressor"}


@app.get("/modes")
async def get_compression_modes():
    """Get available compression modes with descriptions."""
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


@app.delete("/cleanup/{filename}")
async def cleanup_file(filename: str):
    """
    Delete a compressed file from the server.

    Called automatically by the frontend after download.
    """
    file_path = OUTPUT_DIR / filename
    if file_path.exists():
        file_path.unlink()
        return {"status": "deleted"}
    return {"status": "not_found"}
