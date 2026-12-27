from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.services.document_processor import extract_document
from app.services.chunker import chunk_document


router = APIRouter(
    prefix="/api/v1/documents",
    tags=["Documents"],
)


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    try:
        max_bytes = settings.max_upload_size_mb * 1024 * 1024

        content = await file.read(max_bytes + 1)

        if len(content) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Document exceeds maximum upload size",
            )

        document = extract_document(
            file.filename or "unknown",
            content,
        )

        chunks = chunk_document(document)

        return {
            "status": "processed",
            "document_id": document["sha256"],
            "filename": document["filename"],
            "extension": document["extension"],
            "size_bytes": document["size_bytes"],
            "page_count": document["page_count"],
            "word_count": document["word_count"],
            "character_count": document["character_count"],
            "requires_ocr": document["requires_ocr"],
            "chunk_count": len(chunks),
            "chunks": chunks,
        }

    except HTTPException:
        raise

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail="Unable to process document",
        ) from exc

    finally:
        await file.close()
