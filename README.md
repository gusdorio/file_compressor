# PDF Compressor

A web-based PDF compression tool optimized for LLM workflows. Compress book PDFs and documents while preserving text quality for better AI-assisted study and information extraction.

## Features

- **Web Interface**: Simple drag-and-drop upload with instant download
- **LLM-Optimized**: Compression presets that preserve text fidelity for RAG and LLM pipelines
- **Ghostscript Engine**: Industry-standard PDF processing with configurable quality levels
- **Docker-Ready**: One-command deployment with no local dependencies
- **No Rate Limits**: Designed for internal use with large files (up to 500MB)

## Quick Start

```bash
# Clone or navigate to the project directory
cd pdf_compressor

# Build and run with Docker Compose
docker compose up -d

# Access the web interface
open http://localhost:8080
```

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
│    │  │  /compress ──► Ghostscript ──► PDF   │   │     │
│    │  │  /download ──► File Response         │   │     │
│    │  └──────────────────────────────────────┘   │     │
│    │                                              │     │
│    └──────────────────────────────────────────────┘     │
└─────────────────────────────────────────────────────────┘
```

## Quality Presets

| Preset | DPI | Use Case | Compression |
|--------|-----|----------|-------------|
| **ebook** (default) | 150 | Books, text-heavy PDFs, LLM workflows | High |
| printer | 300 | Documents with diagrams/charts | Medium |
| prepress | 300 | High-quality originals | Low |
| screen | 72 | Maximum compression (not for LLM use) | Maximum |

### Recommended for LLM Workflows

Use **ebook** preset (default) for:
- Book PDFs for RAG applications
- Study materials for AI-assisted learning
- Documents where text extraction is primary goal

The ebook setting compresses images to 150 DPI while preserving full text fidelity, which is ideal for LLM text extraction using tools like PyMuPDF or pdfplumber.

## Project Structure

```
pdf_compressor/
├── Dockerfile              # Container image definition
├── docker-compose.yml      # Service orchestration
├── requirements.txt        # Python dependencies
├── app/
│   ├── __init__.py
│   ├── main.py            # FastAPI endpoints
│   ├── compressor.py      # Ghostscript wrapper
│   └── static/
│       └── index.html     # Web interface
└── README.md
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web interface |
| `/compress` | POST | Upload and compress PDF |
| `/download/{filename}` | GET | Download compressed file |
| `/health` | GET | Health check |
| `/cleanup/{filename}` | DELETE | Remove temporary file |

### Example API Usage

```bash
# Compress a PDF via curl
curl -X POST http://localhost:8080/compress \
  -F "file=@book.pdf" \
  -F "quality=ebook"

# Response:
# {
#   "success": true,
#   "original_size": "52.34 MB",
#   "compressed_size": "12.45 MB",
#   "compression_ratio": "76.2%",
#   "download_url": "/download/abc123_book_compressed.pdf"
# }
```

## Design Decisions

### Why Web Interface over CLI?

The original blueprint proposed a CLI tool, but given the requirement for **daily use with different files**, a web interface provides:

1. **Lower friction**: No command line needed, drag-and-drop workflow
2. **Visual feedback**: Progress indication and compression statistics
3. **Accessibility**: Any team member can use it without technical setup
4. **Always running**: Container stays up, ready for instant use

### Why Ghostscript?

Per the Perplexity research, Ghostscript offers the best compression for LLM workflows:

- **`/ebook` preset**: Specifically designed for readable documents, reduces images to 150 DPI while preserving text
- **Better than pure Python libraries** (pypdf, pikepdf) for image-heavy PDFs
- **Industry standard**: Reliable, well-maintained, handles edge cases

### Why Docker?

From the Claude architecture analysis:

1. **Ghostscript dependency isolation**: No need to install Ghostscript on host
2. **Reproducible environment**: Works identically across machines
3. **Easy deployment**: Single `docker compose up` command
4. **Portability**: Move to any server without reconfiguration

### Why No Upload/Download Limits?

This is an internal tool. Rate limiting and file size restrictions make sense for public services but add unnecessary friction for personal/team use. The 500MB limit is a practical ceiling, not a hard security requirement.

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PYTHONUNBUFFERED` | `1` | Enable real-time logging |

### Volume Mounts (Optional)

Uncomment in `docker-compose.yml` to persist files:

```yaml
volumes:
  - ./data/uploads:/tmp/pdf_compressor/uploads
  - ./data/outputs:/tmp/pdf_compressor/outputs
```

### Port Configuration

Default: `8080` (host) -> `8000` (container)

Change in `docker-compose.yml`:
```yaml
ports:
  - "3000:8000"  # Use port 3000 instead
```

## Development

### Run Locally (without Docker)

```bash
# Install Ghostscript
# Ubuntu/Debian: sudo apt install ghostscript
# macOS: brew install ghostscript
# Windows: Download from ghostscript.com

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

Then restart:
```bash
docker compose down && docker compose up -d
```

## Troubleshooting

### "Compression failed" error

1. Check Ghostscript is installed: `docker compose exec pdf-compressor gs --version`
2. Verify file is a valid PDF (not corrupted)
3. Check container logs: `docker compose logs -f`

### Large files timing out

The default timeout is 5 minutes. For very large files (>200MB), you may need to adjust `timeout` in `compressor.py`.

### Files not downloading

Browser may block downloads. Check popup blocker settings or try right-click > "Save as".

## Future Enhancements

Potential improvements for later:

- [ ] Batch upload (multiple files at once)
- [ ] Text extraction endpoint (using PyMuPDF)
- [ ] Compression history/statistics
- [ ] OCR integration for scanned PDFs
- [ ] Support for other formats (EPUB, DOCX)

## References

- [Ghostscript PDF Optimization](https://ghostscript.com/blog/optimizing-pdfs.html)
- [pypdf File Size Documentation](https://pypdf.readthedocs.io/en/latest/user/file-size.html)
- [PDF Processing for LLMs](https://www.datavise.ai/blog/extracting-pdf-data-for-llm-processing)
