# PDF Editor Extension Plan

## Overview

This document outlines the plan to extend the PDF Compressor application with comprehensive PDF editing capabilities using PyMuPDF (fitz).

**Current State**: PDF compression with hybrid Ghostscript + PyMuPDF approach
**Target State**: Full-featured PDF toolkit (compress, merge, split, edit, extract)

---

## Phase 1: Core Editing Operations

### 1.1 Merge PDFs
**Priority**: High
**Complexity**: Low

Combine multiple PDF files into a single document.

**Implementation**:
```python
def merge_pdfs(input_paths: List[str], output_path: str) -> MergeResult:
    output = fitz.open()
    for path in input_paths:
        doc = fitz.open(path)
        output.insert_pdf(doc)
        doc.close()
    output.save(output_path)
    output.close()
```

**API Endpoint**:
```
POST /merge
- files: List[UploadFile] (multiple PDFs)
- Returns: merged PDF download URL
```

**UI Requirements**:
- Drag-and-drop multiple files
- Reorder files before merging (drag to sort)
- Preview page count for each file
- Single "Merge" button

---

### 1.2 Split PDF
**Priority**: High
**Complexity**: Medium

Extract specific pages or split into multiple documents.

**Implementation**:
```python
def split_pdf(input_path: str, ranges: List[Tuple[int, int]]) -> List[str]:
    """
    Split PDF by page ranges.
    ranges: [(1, 5), (6, 10)] -> creates 2 PDFs
    """
    doc = fitz.open(input_path)
    output_paths = []
    for start, end in ranges:
        new_doc = fitz.open()
        new_doc.insert_pdf(doc, from_page=start-1, to_page=end-1)
        # save and track
    return output_paths
```

**Split Modes**:
1. **By page ranges**: "1-5, 6-10, 11-end"
2. **By fixed intervals**: "Every 10 pages"
3. **Extract single pages**: Select specific pages
4. **Remove pages**: Keep all except selected

**API Endpoint**:
```
POST /split
- file: UploadFile (single PDF)
- mode: "ranges" | "interval" | "extract" | "remove"
- pages: str (e.g., "1-5,10,15-20")
- Returns: ZIP with split PDFs or single PDF
```

**UI Requirements**:
- Page thumbnail preview (small images of each page)
- Click to select/deselect pages
- Visual range selector
- Preview result before splitting

---

### 1.3 Rotate Pages
**Priority**: Medium
**Complexity**: Low

Rotate individual pages or all pages.

**Implementation**:
```python
def rotate_pages(input_path: str, pages: List[int], degrees: int) -> str:
    doc = fitz.open(input_path)
    for page_num in pages:
        page = doc[page_num - 1]
        page.set_rotation(page.rotation + degrees)
    doc.save(output_path)
```

**API Endpoint**:
```
POST /rotate
- file: UploadFile
- pages: List[int] (1-indexed, empty = all)
- degrees: int (90, 180, 270)
```

---

## Phase 2: Content Editing

### 2.1 Add Text Annotations
**Priority**: Medium
**Complexity**: Medium

Add text overlays to PDF pages.

**Implementation**:
```python
def add_text(input_path: str, annotations: List[TextAnnotation]) -> str:
    doc = fitz.open(input_path)
    for ann in annotations:
        page = doc[ann.page - 1]
        # Insert text at position
        text_point = fitz.Point(ann.x, ann.y)
        page.insert_text(
            text_point,
            ann.text,
            fontsize=ann.font_size,
            fontname=ann.font,
            color=ann.color
        )
    doc.save(output_path)
```

**TextAnnotation Model**:
```python
@dataclass
class TextAnnotation:
    page: int
    x: float
    y: float
    text: str
    font_size: int = 12
    font: str = "helv"
    color: Tuple[float, float, float] = (0, 0, 0)
```

**UI Requirements**:
- Visual PDF preview with click-to-place
- Text input field
- Font selector (limited to PDF-native fonts)
- Color picker
- Size slider

---

### 2.2 Add Watermarks
**Priority**: Medium
**Complexity**: Low

Add text or image watermarks across pages.

**Implementation**:
```python
def add_watermark(
    input_path: str,
    text: str,
    opacity: float = 0.3,
    rotation: int = 45,
    pages: List[int] = None  # None = all pages
) -> str:
    doc = fitz.open(input_path)
    for page in doc:
        if pages and page.number + 1 not in pages:
            continue
        # Calculate center position
        rect = page.rect
        # Add diagonal watermark text
        page.insert_text(
            center_point,
            text,
            fontsize=60,
            rotate=rotation,
            color=(0.5, 0.5, 0.5),
            overlay=True
        )
```

**API Endpoint**:
```
POST /watermark
- file: UploadFile
- text: str
- opacity: float (0-1)
- position: "center" | "corner" | "diagonal"
- pages: str (optional, e.g., "1-5")
```

---

### 2.3 Add Page Numbers
**Priority**: Low
**Complexity**: Low

Add page numbers to PDF.

**Positions**: bottom-left, bottom-center, bottom-right, top-left, top-center, top-right

**Format Options**: "1", "Page 1", "1 of N", "Page 1 of N"

---

## Phase 3: Extraction Features

### 3.1 Extract Text
**Priority**: High (for LLM workflows)
**Complexity**: Low

Already partially implemented in `compressor.py`. Extend with options.

**Output Formats**:
1. **Plain text**: Simple `.txt` file
2. **Markdown**: Using `pymupdf4llm` package
3. **JSON**: Structured with page numbers and positions

**Implementation** (Markdown):
```python
import pymupdf4llm

def extract_text_markdown(input_path: str) -> str:
    return pymupdf4llm.to_markdown(input_path)
```

**API Endpoint**:
```
POST /extract-text
- file: UploadFile
- format: "text" | "markdown" | "json"
- pages: str (optional)
```

---

### 3.2 Extract Images
**Priority**: Low
**Complexity**: Medium

Extract all images from a PDF.

**Implementation**:
```python
def extract_images(input_path: str) -> List[str]:
    doc = fitz.open(input_path)
    image_paths = []
    for page in doc:
        images = page.get_images()
        for img_index, img in enumerate(images):
            xref = img[0]
            base_image = doc.extract_image(xref)
            # Save image to file
            image_paths.append(save_path)
    return image_paths
```

---

## Phase 4: Advanced Features

### 4.1 OCR Integration
**Priority**: Low
**Complexity**: High

Add text layer to scanned PDFs using Tesseract.

**Requirements**:
- Add `tesseract-ocr` to Dockerfile
- Add `pytesseract` to requirements

**Use Case**: Make scanned books searchable and extractable for LLMs.

---

### 4.2 PDF Security
**Priority**: Low
**Complexity**: Medium

Add/remove password protection.

**Features**:
- Add password (user password for opening)
- Add permissions password (for printing, editing)
- Remove password (requires existing password)

---

## UI Architecture

### Navigation Structure
```
┌─────────────────────────────────────────┐
│  PDF Toolkit                            │
├─────────────────────────────────────────┤
│  [Compress] [Merge] [Split] [Edit] [Extract]
├─────────────────────────────────────────┤
│                                         │
│            Active Tool Area             │
│                                         │
└─────────────────────────────────────────┘
```

### Tab-Based Interface

Each major feature gets its own tab:

1. **Compress** (current) - Batch compression with modes
2. **Merge** - Combine multiple PDFs
3. **Split** - Extract/remove pages
4. **Edit** - Annotations, watermarks, rotate
5. **Extract** - Text extraction for LLMs

### Shared Components

- **File Upload Zone**: Reusable drag-and-drop component
- **PDF Preview**: Page thumbnails (use PyMuPDF `page.get_pixmap()`)
- **Download Handler**: Consistent download UX

---

## Backend Architecture

### New Module Structure
```
app/
├── __init__.py
├── main.py              # FastAPI app with all routes
├── compressor.py        # Compression logic (existing)
├── editor.py            # NEW: Edit operations (rotate, watermark, text)
├── merger.py            # NEW: Merge/split logic
├── extractor.py         # NEW: Text/image extraction
├── models.py            # NEW: Shared data models
└── static/
    └── index.html       # Updated with tabs
```

### API Route Groups
```python
# main.py
from fastapi import APIRouter

compress_router = APIRouter(prefix="/compress", tags=["Compression"])
merge_router = APIRouter(prefix="/merge", tags=["Merge/Split"])
edit_router = APIRouter(prefix="/edit", tags=["Editing"])
extract_router = APIRouter(prefix="/extract", tags=["Extraction"])

app.include_router(compress_router)
app.include_router(merge_router)
app.include_router(edit_router)
app.include_router(extract_router)
```

---

## Dependencies to Add

### Python Packages
```
# requirements.txt additions
pymupdf4llm>=0.0.10     # Markdown extraction for LLMs
```

### System Packages (Dockerfile)
```dockerfile
# Only if OCR is implemented
RUN apt-get install -y tesseract-ocr
```

---

## Implementation Order

### Sprint 1: Core Operations (Recommended First)
1. ✅ Compression (DONE)
2. Merge PDFs
3. Split PDFs
4. Extract Text (Markdown format)

### Sprint 2: Editing
5. Rotate pages
6. Add watermarks
7. Add text annotations

### Sprint 3: Advanced
8. Page numbers
9. Image extraction
10. OCR (optional)

---

## Estimated Effort

| Feature | Backend | Frontend | Total |
|---------|---------|----------|-------|
| Merge | 1-2 hours | 2-3 hours | 3-5 hours |
| Split | 2-3 hours | 4-5 hours | 6-8 hours |
| Rotate | 1 hour | 2 hours | 3 hours |
| Watermark | 1-2 hours | 2-3 hours | 3-5 hours |
| Text Extract | 1 hour | 1-2 hours | 2-3 hours |
| Add Text | 2-3 hours | 4-5 hours | 6-8 hours |
| UI Tabs | - | 3-4 hours | 3-4 hours |

**Total Estimated: 26-36 hours**

---

## Success Criteria

1. **Merge**: Can combine 10+ PDFs into one with correct page order
2. **Split**: Can extract any page range and download as ZIP
3. **Text Extract**: Markdown output works with LLMs (Claude, ChatGPT)
4. **Edit**: Can add watermark to all pages in under 5 seconds for 100-page PDF
5. **Performance**: Operations complete in reasonable time for 50MB+ files

---

## Notes

- PyMuPDF handles all operations in-memory, which is efficient but watch for large files
- Consider adding file size warnings for operations on very large PDFs
- The current compression module already uses PyMuPDF, so no new dependencies for basic operations
- For text extraction targeting LLMs, the `pymupdf4llm` package provides excellent Markdown output with proper heading detection
