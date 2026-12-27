import hashlib

from app.core.config import settings


def chunk_document(document, chunk_size=None, overlap=None):
    if chunk_size is None:
        chunk_size = settings.chunk_size

    if overlap is None:
        overlap = settings.chunk_overlap

    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Invalid chunk overlap")

    chunks = []
    chunk_index = 0

    for section in document["sections"]:
        text = section["text"]
        page = section["page"]
        start = 0

        while start < len(text):
            end = min(start + chunk_size, len(text))

            chunk_text = text[start:end].strip()

            if chunk_text:
                raw_id = (
                    f'{document["sha256"]}:'
                    f'{page}:{start}:{end}'
                )

                chunk_id = hashlib.sha256(
                    raw_id.encode("utf-8")
                ).hexdigest()

                chunks.append({
                    "chunk_id": chunk_id,
                    "chunk_index": chunk_index,
                    "document_id": document["sha256"],
                    "filename": document["filename"],
                    "page": page,
                    "text": chunk_text,
                    "start_offset": start,
                    "end_offset": end,
                    "character_count": len(chunk_text),
                })

                chunk_index += 1

            if end >= len(text):
                break

            start = end - overlap

    return chunks
