import hashlib
import re
from io import BytesIO
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.core.config import settings


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def validate_document(filename: str, content: bytes):
    extension = Path(filename).suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported document format")

    if not content:
        raise ValueError("Empty document")

    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    if len(content) > max_bytes:
        raise ValueError("Document exceeds maximum upload size")

    return extension


def extract_document(filename: str, content: bytes):
    extension = validate_document(filename, content)
    sections = []

    if extension == ".pdf":
        reader = PdfReader(BytesIO(content))

        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported")

        for page_number, page in enumerate(reader.pages, start=1):
            sections.append({
                "page": page_number,
                "text": clean_text(page.extract_text() or ""),
            })

    elif extension == ".docx":
        document = Document(BytesIO(content))

        paragraphs = [p.text for p in document.paragraphs]

        for table in document.tables:
            for row in table.rows:
                paragraphs.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        sections.append({
            "page": None,
            "text": clean_text("\n".join(paragraphs)),
        })

    elif extension == ".txt":
        sections.append({
            "page": None,
            "text": clean_text(content.decode("utf-8-sig")),
        })

    full_text = "\n\n".join(
        section["text"]
        for section in sections
        if section["text"]
    )

    return {
        "filename": Path(filename).name,
        "extension": extension,
        "size_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "page_count": len(sections) if extension == ".pdf" else None,
        "character_count": len(full_text),
        "word_count": len(full_text.split()),
        "text": full_text,
        "sections": sections,
        "requires_ocr": extension == ".pdf" and any(
            not section["text"] for section in sections
        ),
    }
