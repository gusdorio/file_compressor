# PDF Toolkit

A comprehensive web-based PDF manipulation tool with **compression optimized for LLM workflows**, plus merge, split, edit, extract, and text editing capabilities.

> **Version 2.1** - Full-featured PDF toolkit with modular architecture

## Features

### Core Capabilities

| Feature | Description |
|---------|-------------|
| **Compress** | Hybrid two-pass compression (Ghostscript + PyMuPDF) with LLM-optimized modes |
| **Merge** | Combine multiple PDFs into a single document |
| **Split** | Split PDFs by page ranges, intervals, or extract/remove specific pages |
| **Edit** | Rotate pages, add watermarks, add page numbers, delete pages |
| **Extract** | Extract text (plain, markdown, JSON) or images from PDFs |
| **Text Edit** | Visual PDF text editor - click on text to edit it directly *(experimental)* |

### Highlights

- **Batch Processing**: Upload and process multiple files at once
- **LLM-Optimized Compression**: Aggressive presets for text extraction workflows
- **Text-Only Mode**: Remove ALL images for maximum compression (perfect for RAG)
- **Markdown Export**: Extract text in markdown format optimized for LLMs
- **Docker-Ready**: One-command deployment
- **No Rate Limits**: Designed for internal use with large files (up to 500MB)
- **Tab-Based UI**: Clean, organized interface with CSS variables for theming

## Quick Start

```bash
# Clone and navigate to project
cd pdf_compressor

# Build and run with Docker Compose
docker compose up -d

# Access the web interface
open http://localhost:8080
```

## Feature Details

### Compression Modes

| Mode | DPI | Images | Best For |
|------|-----|--------|----------|
| **Text Only** | N/A | Removed | Maximum compression, RAG pipelines, pure text extraction |
| **LLM Aggressive** (default) | 72 | Tiny | Best balance for LLM workflows |
| **LLM Balanced** | 120 | Readable | When you need some visual context |
| **Quality** | 300 | Preserved | Technical docs with important diagrams |

#### Two-Pass Hybrid Compression

**Pass 1 - Ghostscript (Lossy)**:
- Image downsampling (72-300 DPI based on mode)
- JPEG compression with configurable quality
- Font subsetting and compression
- Optional complete image removal (`-dFILTERIMAGE`)

**Pass 2 - PyMuPDF (Lossless)**:
- Garbage collection (`garbage=4`)
- Stream compression (`deflate=True`)
- Font and image stream optimization

### Merge & Split

**Merge**: Upload multiple PDFs and combine them in order. Drag to reorder before merging.

**Split Modes**:
- **By Ranges**: Split into specific page ranges (e.g., "1-5, 10-15")
- **By Interval**: Split every N pages
- **Extract Pages**: Extract only specified pages
- **Remove Pages**: Remove specified pages, keep the rest

### Edit Operations

- **Rotate**: Rotate pages by 90°, 180°, or 270°
- **Watermark**: Add text watermarks with position, opacity, and font size options
- **Page Numbers**: Add page numbers in various formats and positions
- **Delete Pages**: Remove specific pages from a PDF

### Text Extraction

- **Plain Text**: Simple text extraction
- **Markdown**: Structured output with headers, optimized for LLMs (uses pymupdf4llm)
- **JSON**: Structured data with page info and text block positions

### Text Edit *(Experimental)*

Visual PDF text editor that allows clicking on text blocks to edit them directly.

**Current Limitations** (see `documents/TEXT_EDITOR_ROADMAP.md`):
- Font substitution (edited text uses Helvetica)
- No automatic text wrapping
- Basic positioning only

Best for simple text replacements where exact font matching isn't critical.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Host Machine                             │
│                                                                  │
│    Browser ──────► localhost:8080                                │
│                         │                                        │
│    ┌────────────────────▼──────────────────────────────────┐    │
│    │                Docker Container                        │    │
│    │                                                        │    │
│    │  ┌──────────────────────────────────────────────────┐ │    │
│    │  │              FastAPI Application                  │ │    │
│    │  │                                                   │ │    │
│    │  │  /compress ──────► compressor.py ──► Ghostscript │ │    │
│    │  │  /merge ─────────► merger.py ──────► PyMuPDF     │ │    │
│    │  │  /split ─────────► merger.py ──────► PyMuPDF     │ │    │
│    │  │  /rotate|watermark► editor.py ─────► PyMuPDF     │ │    │
│    │  │  /extract-* ─────► extractor.py ───► PyMuPDF     │ │    │
│    │  │  /edit-text/* ───► text_editor.py ─► PyMuPDF     │ │    │
│    │  └──────────────────────────────────────────────────┘ │    │
│    │                                                        │    │
│    └────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
pdf_compressor/
├── Dockerfile                 # Container image definition
├── docker-compose.yml         # Service orchestration
├── requirements.txt           # Python dependencies
├── documents/
│   └── TEXT_EDITOR_ROADMAP.md # Text editor limitations & roadmap
├── app/
│   ├── __init__.py
│   ├── main.py               # FastAPI endpoints & routing
│   ├── compressor.py         # Ghostscript compression engine
│   ├── merger.py             # Merge & split operations
│   ├── editor.py             # Rotate, watermark, page numbers
│   ├── extractor.py          # Text & image extraction
│   ├── text_editor.py        # Visual text editing
│   ├── annotator.py          # PDF annotation (rendering)
│   ├── models.py             # Shared data models & enums
│   └── static/
│       └── index.html        # Tab-based web interface
└── README.md
```

## API Reference

### Compression

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/compress` | POST | Compress single PDF |
| `/compress-batch` | POST | Compress multiple PDFs (returns ZIP) |
| `/modes` | GET | List available compression modes |

### Merge & Split

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/merge` | POST | Merge multiple PDFs |
| `/split` | POST | Split PDF by mode (ranges/interval/extract/remove) |

### Edit

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/rotate` | POST | Rotate pages (90°, 180°, 270°) |
| `/watermark` | POST | Add text watermark |
| `/page-numbers` | POST | Add page numbers |
| `/delete-pages` | POST | Delete specific pages |

### Extract

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/extract-text` | POST | Extract text (text/markdown/json) |
| `/extract-images` | POST | Extract images (returns ZIP) |
| `/pdf-info` | POST | Get PDF metadata |

### Text Edit

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/edit-text/upload` | POST | Upload PDF, get text blocks with positions |
| `/edit-text/save` | POST | Apply text edits and save |
| `/edit-text/search-replace` | POST | Search and replace text throughout PDF |

### Downloads

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/download/{filename}` | GET | Download processed file |
| `/download/{batch_id}/{filename}` | GET | Download file from batch |
| `/download-zip/{filename}` | GET | Download ZIP archive |

### Utility

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web interface |
| `/health` | GET | Health check |

## Usage Examples

### CLI Examples

```bash
# Compress with text-only mode (maximum compression)
curl -X POST http://localhost:8080/compress \
  -F "file=@document.pdf" \
  -F "quality=text_only"

# Merge multiple PDFs
curl -X POST http://localhost:8080/merge \
  -F "files=@doc1.pdf" \
  -F "files=@doc2.pdf"

# Split by page ranges
curl -X POST http://localhost:8080/split \
  -F "file=@document.pdf" \
  -F "mode=ranges" \
  -F "pages=1-5, 10-15"

# Extract text as markdown
curl -X POST http://localhost:8080/extract-text \
  -F "file=@document.pdf" \
  -F "format_type=markdown"

# Add watermark
curl -X POST http://localhost:8080/watermark \
  -F "file=@document.pdf" \
  -F "text=CONFIDENTIAL" \
  -F "position=diagonal" \
  -F "opacity=0.3"

# Search and replace text
curl -X POST http://localhost:8080/edit-text/search-replace \
  -F "file=@document.pdf" \
  -F "search_text=old text" \
  -F "replace_text=new text"
```

## Configuration

### Port Configuration

Default: `8080` (host) -> `8000` (container)

```yaml
# docker-compose.yml
ports:
  - "3000:8000"  # Use port 3000 instead
```

### Volume Mounts

```yaml
# docker-compose.yml
volumes:
  # Persist processed files
  - ./data/outputs:/tmp/pdf_toolkit/outputs

  # Development: hot-reload
  - ./app:/app/app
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

### Dependencies

- **FastAPI**: Web framework
- **PyMuPDF (fitz)**: PDF manipulation
- **pymupdf4llm**: LLM-optimized text extraction
- **Ghostscript**: PDF compression engine
- **python-multipart**: File uploads

## Known Limitations

### Text Editor
The visual text editor is experimental. See `documents/TEXT_EDITOR_ROADMAP.md` for:
- Current limitations (fonts, text flow, positioning)
- Roadmap for improvements
- Alternative approaches

### Compression
- Already-optimized PDFs may not compress further
- Some encrypted PDFs cannot be processed
- Very large files (>300MB) may timeout

## Troubleshooting

### "Compression failed" error
1. Check Ghostscript: `docker compose exec pdf-toolkit gs --version`
2. Verify PDF is not corrupted
3. Check logs: `docker compose logs -f`

### Files getting larger after compression
- Use "Text Only" mode for maximum compression
- Already-optimized PDFs may not benefit from compression

### Text edit not matching fonts
- This is a known limitation - see `documents/TEXT_EDITOR_ROADMAP.md`
- Use Search & Replace for bulk text changes where font matching isn't critical

## References

- [Ghostscript PDF Optimization](https://ghostscript.com/blog/optimizing-pdfs.html)
- [PyMuPDF Documentation](https://pymupdf.readthedocs.io/)
- [pymupdf4llm for LLM Text Extraction](https://github.com/pymupdf/pymupdf4llm)
- [RAG/LLM and PDF: Enhanced Text Extraction](https://artifex.com/blog/rag-llm-and-pdf-enhanced-text-extraction)

## License

Internal tool - adjust license as needed.
