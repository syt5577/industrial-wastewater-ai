"""Read-only source parsers for document ingestion."""

from pathlib import Path

from ..models import Issue, ParsedDocument
from .pdf import OCR, OCRPage, TesseractOCR, build_ocr, parse_pdf
from .text import parse_text
from .word import parse_docx
from .workbook import parse_xlsx

__all__ = ["OCR", "OCRPage", "TesseractOCR", "build_ocr", "parse"]


def parse(path: Path, options: dict, *, ocr: OCR | None = None) -> ParsedDocument:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path, options, ocr=ocr)
    if suffix == ".docx":
        return parse_docx(path, options)
    if suffix == ".xlsx":
        return parse_xlsx(path, options)
    if suffix in {".txt", ".md", ".markdown"}:
        return parse_text(path, options, markdown=suffix != ".txt")
    return ParsedDocument([], [Issue("unsupported_format", f"Unsupported format: {suffix}")])
