import os
import hashlib
import io
import zipfile
from typing import List, Tuple, Optional
from dataclasses import dataclass
import pdfplumber
import docx

from app.core.config import settings


class ExtractionError(Exception):
    pass


class InvalidFileTypeError(ExtractionError):
    pass


class FileSizeExceededError(ExtractionError):
    pass


class DuplicateDocumentError(ExtractionError):
    pass


class InsufficientTextError(ExtractionError):
    pass


@dataclass
class PageTextSpan:
    page_number: int  # 1-indexed
    char_start: int   # Inclusive start in raw_text
    char_end: int     # Exclusive end in raw_text


@dataclass
class ExtractedContent:
    raw_text: str
    page_count: int
    page_spans: List[PageTextSpan]
    non_whitespace_char_count: int


def detect_file_type(filename: str, file_bytes: bytes) -> str:
    """Detects and validates file type by extension and magic bytes. Returns 'pdf', 'docx', or 'txt'."""
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".pdf":
        if not file_bytes.startswith(b"%PDF-"):
            raise InvalidFileTypeError("Tệp không phải là định dạng PDF hợp lệ (sai chữ ký tệp).")
        return "pdf"
    elif ext == ".docx":
        # Check zip container with word document part
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                namelist = zf.namelist()
                if not any("word/document.xml" in name or "[Content_Types].xml" in name for name in namelist):
                    raise InvalidFileTypeError("Tệp DOCX không hợp lệ hoặc bị hỏng.")
        except Exception:
            raise InvalidFileTypeError("Tệp DOCX không hợp lệ (không phải định dạng zip).")
        return "docx"
    elif ext == ".txt":
        try:
            file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise InvalidFileTypeError("Tệp TXT phải sử dụng mã hóa UTF-8 hợp lệ.")
        return "txt"
    else:
        raise InvalidFileTypeError(f"Định dạng tệp không được hỗ trợ: {ext}. Chỉ hỗ trợ .pdf, .docx, .txt.")


def compute_sha256(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()


def extract_text_from_pdf(file_bytes: bytes) -> ExtractedContent:
    raw_text_parts: List[str] = []
    page_spans: List[PageTextSpan] = []
    current_char_offset = 0

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        page_count = len(pdf.pages)
        for page_idx, page in enumerate(pdf.pages, 1):
            page_text = page.extract_text(layout=False) or ""
            # Do NOT strip or modify whitespace destructively so offsets match exact raw text
            page_len = len(page_text)
            char_start = current_char_offset
            char_end = current_char_offset + page_len

            page_spans.append(
                PageTextSpan(
                    page_number=page_idx,
                    char_start=char_start,
                    char_end=char_end,
                )
            )

            raw_text_parts.append(page_text)
            current_char_offset = char_end

            # Append newline between pages if not ending with newline
            if page_idx < page_count:
                raw_text_parts.append("\n")
                current_char_offset += 1

    full_text = "".join(raw_text_parts)
    non_ws_count = len([c for c in full_text if not c.isspace()])

    return ExtractedContent(
        raw_text=full_text,
        page_count=page_count,
        page_spans=page_spans,
        non_whitespace_char_count=non_ws_count,
    )


def extract_text_from_docx(file_bytes: bytes) -> ExtractedContent:
    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs_text = []
    for p in doc.paragraphs:
        paragraphs_text.append(p.text)

    # Also extract text from tables
    for table in doc.tables:
        for row in table.rows:
            row_texts = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_texts:
                paragraphs_text.append(" | ".join(row_texts))

    full_text = "\n\n".join(paragraphs_text)
    non_ws_count = len([c for c in full_text if not c.isspace()])

    # DOCX does not have fixed physical page count in headless mode; default 1 or estimated
    return ExtractedContent(
        raw_text=full_text,
        page_count=1,
        page_spans=[],
        non_whitespace_char_count=non_ws_count,
    )


def extract_text_from_txt(file_bytes: bytes) -> ExtractedContent:
    full_text = file_bytes.decode("utf-8")
    non_ws_count = len([c for c in full_text if not c.isspace()])

    return ExtractedContent(
        raw_text=full_text,
        page_count=1,
        page_spans=[],
        non_whitespace_char_count=non_ws_count,
    )


def extract_content(file_type: str, file_bytes: bytes) -> ExtractedContent:
    if file_type == "pdf":
        return extract_text_from_pdf(file_bytes)
    elif file_type == "docx":
        return extract_text_from_docx(file_bytes)
    elif file_type == "txt":
        return extract_text_from_txt(file_bytes)
    else:
        raise InvalidFileTypeError(f"Loại tệp không được hỗ trợ: {file_type}")
