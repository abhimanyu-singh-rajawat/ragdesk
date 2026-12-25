"""Turn documents into page-level text records. Digital text first, OCR as fallback."""
import csv
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import settings

SUPPORTED = {".pdf", ".docx", ".pptx", ".ppt", ".txt", ".md", ".py", ".java", ".c", ".cpp", ".csv", ".xlsx",
             ".png", ".jpg", ".jpeg", ".webp", ".bmp"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
MIN_PAGE_CHARS = 50      # below this, a PDF page is treated as scanned
OCR_DPI = 200

_reader = None


def ocr_available():
    if not settings.ocr_enabled:
        return False
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def _ocr_reader():
    global _reader
    if _reader is None:
        import easyocr
        import torch
        _reader = easyocr.Reader(settings.ocr_langs, gpu=torch.cuda.is_available(), verbose=False)
    return _reader


def ocr_image(img) -> str:
    """OCR a PIL image. Returns '' when OCR is disabled or unavailable."""
    if not ocr_available():
        return ""
    import numpy as np
    from PIL import ImageOps
    img = ImageOps.exif_transpose(img).convert("RGB")
    max_side = 2500
    if max(img.size) > max_side:
        s = max_side / max(img.size)
        img = img.resize((int(img.width * s), int(img.height * s)))
    res = _ocr_reader().readtext(np.array(img), detail=0, paragraph=True)
    return "\n".join(r.strip() for r in res if r.strip())


def clean(t: str) -> str:
    t = t.replace("\x00", "").replace("\r", "\n")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _pdf(path):
    import fitz
    from PIL import Image
    with fitz.open(path) as doc:
        for i, page in enumerate(doc):
            txt = page.get_text("text")
            if len(txt.strip()) >= MIN_PAGE_CHARS or not ocr_available():
                yield i + 1, txt, "text"
            else:
                pix = page.get_pixmap(dpi=OCR_DPI)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                yield i + 1, ocr_image(img), "ocr"


def _image(path):
    from PIL import Image
    with Image.open(path) as im:
        yield 1, ocr_image(im), "ocr"


def _docx(path):
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    yield 1, "\n\n".join(parts), "text"


def _pptx(path):
    from pptx import Presentation

    def shape_text(sh):
        out = []
        if sh.has_text_frame:
            out.append(sh.text_frame.text)
        if getattr(sh, "has_table", False) and sh.has_table:
            for row in sh.table.rows:
                out.append(" | ".join(c.text for c in row.cells))
        if sh.shape_type == 6:  # group
            for s in sh.shapes:
                out.extend(shape_text(s))
        return out

    for i, slide in enumerate(Presentation(path).slides):
        parts = []
        for sh in slide.shapes:
            parts.extend(shape_text(sh))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text
            if notes.strip():
                parts.append("Notes: " + notes)
        yield i + 1, "\n".join(p for p in parts if p.strip()), "text"


def _ppt(path):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("legacy .ppt needs LibreOffice installed (soffice on PATH)")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([soffice, "--headless", "--convert-to", "pptx", "--outdir", tmp, str(path)],
                       check=True, timeout=180, capture_output=True)
        yield from _pptx(Path(tmp) / (Path(path).stem + ".pptx"))


def _table_lines(rows):
    """Use the first nonempty row as headers, retaining context for each value."""
    headers = None
    for row in rows:
        values = ["" if cell is None else str(cell).strip() for cell in row]
        if not any(values):
            continue
        if headers is None:
            headers = values
            continue
        fields = []
        for i, value in enumerate(values):
            if not value:
                continue
            label = (headers[i] if i < len(headers) else "") or f"Column {i + 1}"
            fields.append(f"{label}: {value}")
        if fields:
            yield " | ".join(fields)


def _csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        yield 1, "\n".join(_table_lines(csv.reader(f))), "text"


def _xlsx(path):
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for i, sheet in enumerate(book.worksheets, 1):
            text = "\n".join(_table_lines(sheet.iter_rows(values_only=True)))
            if text:
                yield i, f"Sheet: {sheet.title}\n{text}", "text"
    finally:
        book.close()


def _raw(path):
    yield 1, Path(path).read_text(encoding="utf-8", errors="ignore"), "text"


def extract(path):
    """Yield (page, text, method) for one file. Raises for unsupported/broken files."""
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        fn = _pdf
    elif ext in IMAGE_EXT:
        fn = _image
    elif ext == ".docx":
        fn = _docx
    elif ext == ".pptx":
        fn = _pptx
    elif ext == ".ppt":
        fn = _ppt
    elif ext == ".csv":
        fn = _csv
    elif ext == ".xlsx":
        fn = _xlsx
    elif ext in SUPPORTED:
        fn = _raw
    else:
        raise ValueError(f"unsupported file type: {ext}")
    for page, text, method in fn(path):
        text = clean(text)
        if text:
            yield page, text, method


def chunk_text(text, words=None, overlap=None):
    """Pack paragraphs into ~`words`-word windows with a word overlap."""
    words = words or settings.chunk_words
    overlap = overlap if overlap is not None else settings.chunk_overlap
    paras = [p.split() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units = []
    for w in paras:
        step = max(1, words - overlap)
        for i in range(0, len(w), step):
            units.append(w[i:i + words])
            if i + words >= len(w):
                break
    chunks, cur = [], []
    for u in units:
        if cur and len(cur) + len(u) > words:
            chunks.append(" ".join(cur))
            cur = cur[-overlap:] if overlap else []
        cur = cur + u
    if cur:
        chunks.append(" ".join(cur))
    return [c for c in chunks if len(c) >= 20]
