"""Load a document for the readers: plain text, a PDF (pypdf), or a scanned page or image (Tesseract OCR), keeping
the text page by page so every quote can be traced to its page.

Optional libraries, imported only when needed (the rest of the toolkit has no third-party requirements):
- PDFs with a text layer: `pip install pypdf`
- Scans and images: `pip install pytesseract pillow`, the Tesseract program (for example `apt install
  tesseract-ocr` or `brew install tesseract`), and `pdftoppm` (poppler-utils) to turn scanned PDF pages into images.

OCR makes mistakes. Check every quote taken from an OCR page against the page itself.
"""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif"}
MIN_PAGE_TEXT = 20  # a PDF page with fewer characters than this is treated as a scan
PDF_HELP = "Reading PDFs needs pypdf: pip install pypdf"
OCR_HELP = ("Reading scans needs Tesseract OCR: pip install pytesseract pillow, and install the Tesseract program "
            "(apt install tesseract-ocr, or brew install tesseract)")


@dataclass
class Document:
    path: str
    pages: list[str]
    method: str  # "text", "pdf", "ocr", or "pdf+ocr"
    ocr_pages: list[int] = field(default_factory=list)  # 1-based
    notes: list[str] = field(default_factory=list)
    _text: str | None = None

    @property
    def text(self) -> str:
        return self._text if self._text is not None else "\n\n".join(self.pages)

    def page_of(self, snippet: str) -> int | None:
        """The 1-based page a quote appears on, comparing with whitespace collapsed."""
        needle = " ".join(snippet.split()).lower()
        if not needle:
            return None
        for n, page in enumerate(self.pages, 1):
            if needle in " ".join(page.split()).lower():
                return n
        return None

    def page_of_pattern(self, pattern: str) -> int | None:
        for n, page in enumerate(self.pages, 1):
            if re.search(pattern, page, re.I):
                return n
        return None

    def cite(self, snippet: str) -> str:
        """' (p. N)' for a quote found in a multi-page document, marked when the page was read by OCR."""
        n = self.page_of(snippet)
        if n is None or len(self.pages) < 2 and self.method == "text":
            return ""
        return f" (p. {n}{', OCR' if n in self.ocr_pages else ''})"

    def summary(self) -> str:
        if self.method == "text":
            return ""
        ocr = f"; OCR on page(s) {', '.join(map(str, self.ocr_pages))}" if self.ocr_pages else ""
        return f"Read from {Path(self.path).suffix.lstrip('.').upper() or 'file'}: {len(self.pages)} page(s){ocr}."


def _ocr_image(image_path: str) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as e:
        raise RuntimeError(OCR_HELP) from e
    try:
        return pytesseract.image_to_string(Image.open(image_path))
    except pytesseract.TesseractNotFoundError as e:
        raise RuntimeError(OCR_HELP) from e


def ocr_available() -> bool:
    from importlib.util import find_spec

    return bool(find_spec("pytesseract") and find_spec("PIL") and shutil.which("tesseract"))


def _ocr_pdf_page(path: Path, number: int) -> str | None:
    """OCR one page of a PDF, or None when the OCR tools are not installed."""
    if not ocr_available() or not shutil.which("pdftoppm"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        prefix = str(Path(tmp) / "page")
        # About 300 dpi for a letter-size page, whatever size the PDF declares.
        subprocess.run(["pdftoppm", "-f", str(number), "-l", str(number), "-scale-to", "3300", "-png", str(path), prefix],
                       check=True, capture_output=True)
        images = sorted(Path(tmp).glob("page*.png"))
        return _ocr_image(str(images[0])) if images else None


def load(path: str | Path) -> Document:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as e:
            raise RuntimeError(PDF_HELP) from e
        pages, ocr_pages, notes = [], [], []
        for n, page in enumerate(PdfReader(str(path)).pages, 1):
            text = page.extract_text() or ""
            if len(text.strip()) < MIN_PAGE_TEXT:
                scanned = _ocr_pdf_page(path, n)
                if scanned is None:
                    notes.append(f"Page {n} has no text layer (a scan). {OCR_HELP}, and pdftoppm.")
                else:
                    text = scanned
                    ocr_pages.append(n)
            pages.append(text)
        if ocr_pages:
            notes.append("OCR makes mistakes; check every quote from an OCR page against the page itself.")
        method = "pdf+ocr" if ocr_pages and len(ocr_pages) < len(pages) else "ocr" if ocr_pages else "pdf"
        return Document(str(path), pages, method, ocr_pages, notes)
    if suffix in IMAGE_SUFFIXES:
        return Document(str(path), [_ocr_image(str(path))], "ocr", [1],
                        ["OCR makes mistakes; check every quote against the image itself."])
    text = path.read_text(encoding="utf-8", errors="replace")
    return Document(str(path), text.split("\f"), "text", _text=text)


def load_text(path: str | Path) -> str:
    return load(path).text
