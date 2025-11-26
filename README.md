# PDF Compressor

A web-based PDF compression tool with **aggressive compression modes optimized for LLM workflows**. Compress book PDFs and documents while preserving text quality for AI-assisted study, RAG pipelines, and information extraction.

> **Architecture**: Hybrid two-pass compression using Ghostscript (lossy) + PyMuPDF (lossless optimization)

## Features

- **Batch Upload**: Compress multiple PDFs at once with ZIP download
- **LLM-Optimized Modes**: Aggressive compression presets specifically designed for text extraction
- **Text-Only Mode**: Remove ALL images for maximum compression (perfect for RAG)
- **Ghostscript Engine**: Industry-standard PDF processing with advanced settings
- **Docker-Ready**: One-command deployment with no local dependencies
- **No Rate Limits**: Designed for internal use with large files (up to 500MB)

## Quick Start

```bash
# Navigate to the project directory
cd pdf_compressor

# Build and run with Docker Compose
docker compose up -d

# Access the web interface
open http://localhost:8080
```

## Compression Modes

| Mode | DPI | Images | Best For |
|------|-----|--------|----------|
| **Text Only** | N/A | Removed | Maximum compression, RAG pipelines, pure text extraction |
| **LLM Aggressive** (default) | 72 | Tiny | Best balance for LLM workflows |
| **LLM Balanced** | 120 | Readable | When you need some visual context |
| **Quality** | 300 | Preserved | Technical docs with important diagrams |

### Recommended for LLM Workflows

**Text Only** - Use when:
- You only need text content for RAG/LLM processing
- Images in the PDF are irrelevant to your use case
- You want maximum file size reduction (often 90%+ smaller)

**LLM Aggressive** (default) - Use when:
- You primarily need text but might occasionally reference images
- Best balance between compression and utility
- Images are downsampled to 72 DPI with aggressive JPEG compression

### Two-Pass Hybrid Compression

The compressor uses a sophisticated two-pass approach:

**Pass 1 - Ghostscript (Lossy)**:
- Image downsampling (72-300 DPI based on mode)
- JPEG compression with configurable quality
- Font subsetting and compression
- Optional complete image removal (`-dFILTERIMAGE`)

**Pass 2 - PyMuPDF (Lossless)**:
- Garbage collection (`garbage=4` - removes unused objects, deduplicates)
- Stream compression (`deflate=True`)
- Font and image stream optimization
- Only applied if it reduces size further

### Why These Settings Work

Based on research from [Ghostscript documentation](https://ghostscript.com/blog/optimizing-pdfs.html) and [PyMuPDF optimization guide](https://artifex.com/blog/optimizing-pdf-file-size-with-pymupdf-three-essential-techniques):

1. **`-dFILTERIMAGE`**: Completely removes raster images (Text Only mode)
2. **`-dDownsampleThreshold=1.0`**: Forces downsampling of ALL images (default 1.5 skips many)
3. **`-dDetectDuplicateImages`**: Finds and reuses duplicate images
4. **`-dCompressFonts`**: Compresses embedded fonts
5. **`-dJPEGQ=40`**: Aggressive JPEG quality for LLM modes
6. **PyMuPDF `garbage=4`**: Maximum garbage collection for lossless size reduction

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Host Machine                         │
│                                                         │
│    Browser ──────► localhost:8080                       │
│                         │                               │
│    ┌────────────────────▼────────────────────────┐     │
│    │           Docker Container                   │     │
│    │                                              │     │
│    │  ┌──────────────────────────────────────┐   │     │
│    │  │         FastAPI Application          │   │     │
│    │  │                                      │   │     │
│    │  │  /compress-batch ──► Ghostscript     │   │     │
│    │  │  /download-zip   ──► ZIP Response    │   │     │
│    │  └──────────────────────────────────────┘   │     │
│    │                                              │     │
│    └──────────────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────┘
```

## Project Structure

```
pdf_compressor/
├── Dockerfile              # Container image definition
├── docker-compose.yml      # Service orchestration
├── requirements.txt        # Python dependencies
├── app/
│   ├── __init__.py
│   ├── main.py            # FastAPI endpoints (batch support)
│   ├── compressor.py      # Ghostscript wrapper with LLM modes
│   └── static/
│       └── index.html     # Web interface with batch upload
└── README.md
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web interface |
| `/compress` | POST | Compress single PDF |
| `/compress-batch` | POST | Compress multiple PDFs |
| `/download-zip/{filename}` | GET | Download batch as ZIP |
| `/download/{batch_id}/{filename}` | GET | Download individual file from batch |
| `/modes` | GET | List available compression modes |
| `/health` | GET | Health check |

### Example API Usage

```bash
# Compress a single PDF with text-only mode (maximum compression)
curl -X POST http://localhost:8080/compress \
  -F "file=@book.pdf" \
  -F "quality=text_only"

# Compress multiple PDFs with default LLM aggressive mode
curl -X POST http://localhost:8080/compress-batch \
  -F "files=@book1.pdf" \
  -F "files=@book2.pdf" \
  -F "quality=llm_aggressive"

# Response includes ZIP download URL:
# {
#   "success": true,
#   "total_files": 2,
#   "successful": 2,
#   "total_original_size": "104.68 MB",
#   "total_compressed_size": "8.23 MB",
#   "overall_compression_ratio": "92.1%",
#   "zip_download_url": "/download-zip/compressed_pdfs_abc123.zip"
# }
```

## Design Decisions

### Why These Aggressive Compression Settings?

Initial testing showed that standard presets like `/ebook` (150 DPI) provided **illusory compression** for many PDFs. Research revealed:

1. **Default thresholds skip images**: Ghostscript's default `DownsampleThreshold=1.5` means images need to be 50% over target resolution before downsampling kicks in. We set it to `1.0` to always downsample.

2. **For LLM workflows, images are often irrelevant**: When using PDFs for text extraction (RAG, study, research), the images add size without adding value. The Text Only mode addresses this directly.

3. **72 DPI is sufficient for reference images**: When images ARE needed, 72 DPI provides enough visual context while dramatically reducing size.

Sources:
- [Ghostscript PDF Optimization](https://ghostscript.com/blog/optimizing-pdfs.html)
- [Advanced Ghostscript Settings](https://gist.github.com/ahmed-musallam/27de7d7c5ac68ecbd1ed65b6b48416f9)
- [Stripping Images with -dFILTERIMAGE](https://www.fogbound.net/archives/2025/03/11/stripping-images-from-pdfs-using-ghostscript/)

### Why Web Interface over CLI?

Given the requirement for **daily use with different files**, a web interface provides:

1. **Lower friction**: Drag-and-drop workflow
2. **Batch processing**: Upload multiple files at once
3. **Visual feedback**: Progress indication and compression statistics
4. **ZIP download**: Get all compressed files in one click

### Why Docker?

1. **Ghostscript dependency isolation**: No need to install Ghostscript on host
2. **Reproducible environment**: Works identically across machines
3. **Easy deployment**: Single `docker compose up` command

## Configuration

### Port Configuration

Default: `8080` (host) -> `8000` (container)

Change in `docker-compose.yml`:
```yaml
ports:
  - "3000:8000"  # Use port 3000 instead
```

### Volume Mounts (Optional)

Uncomment in `docker-compose.yml` to persist files:

```yaml
volumes:
  - ./data/outputs:/tmp/pdf_compressor/outputs
```

## Development

### Run Locally (without Docker)

```bash
# Install Ghostscript
# Ubuntu/Debian: sudo apt install ghostscript
# macOS: brew install ghostscript

# Install dependencies
pip install -r requirements.txt

# Run development server
uvicorn app.main:app --reload --port 8000
```

### Hot Reload (Development)

Uncomment in `docker-compose.yml`:
```yaml
volumes:
  - ./app:/app/app
```

## Troubleshooting

### "Compression failed" error

1. Check Ghostscript is installed: `docker compose exec pdf-compressor gs --version`
2. Verify file is a valid PDF (not corrupted)
3. Check container logs: `docker compose logs -f`

### Files getting larger after compression

This can happen with already-compressed PDFs or PDFs without images. Try:
- Use "Text Only" mode if you don't need images
- For already-optimized PDFs, compression may not help further

### Large files timing out

The timeout is 10 minutes per file. For very large files (>300MB), consider splitting them first.

## References

- [Ghostscript PDF Optimization](https://ghostscript.com/blog/optimizing-pdfs.html)
- [Ghostscript Compression Settings Gist](https://gist.github.com/ahmed-musallam/27de7d7c5ac68ecbd1ed65b6b48416f9)
- [RAG/LLM and PDF: Enhanced Text Extraction](https://artifex.com/blog/rag-llm-and-pdf-enhanced-text-extraction)
- [PDF Compression for LLMs (Reddit)](https://www.reddit.com/r/pdf/comments/1hm29bw/pdf_compression_for_llms/)
