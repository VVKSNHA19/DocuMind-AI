from app.cache.redis_cache import get_cache
from app.cache.cache_aside import get_or_load

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.database.repository import DocumentRepository
from app.services.document_processor import extract_document
from app.services.chunker import chunk_document


router = APIRouter(
    prefix="/api/v1/documents",
    tags=["Documents"],
)


@router.post("/upload")
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    try:
        max_bytes = settings.max_upload_size_mb * 1024 * 1024

        content = file.file.read(max_bytes + 1)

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

        repository = DocumentRepository(db)

        storage_result = repository.save_document(
            document,
            chunks,
        )

        stored_document = repository.get_document(
            document["sha256"]
        )

        stored_chunks = repository.get_chunks(
            document["sha256"]
        )

        return {
            "status": "processed",
            "storage_status": storage_result["status"],
            "document_id": stored_document.document_id,
            "filename": stored_document.filename,
            "extension": stored_document.extension,
            "size_bytes": stored_document.size_bytes,
            "page_count": stored_document.page_count,
            "word_count": stored_document.word_count,
            "character_count": stored_document.character_count,
            "requires_ocr": stored_document.requires_ocr,
            "chunk_count": len(stored_chunks),
            "chunks": [
                {
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "chunk_index": chunk.chunk_index,
                    "filename": chunk.filename,
                    "page": chunk.page,
                    "text": chunk.text,
                    "start_offset": chunk.start_offset,
                    "end_offset": chunk.end_offset,
                    "character_count": chunk.character_count,
                }
                for chunk in stored_chunks
            ],
        }

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="Document database unavailable",
        ) from exc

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
        file.file.close()


from fastapi import Query


def serialize_document(record):
    return {
        "document_id": record.document_id,
        "filename": record.filename,
        "extension": record.extension,
        "size_bytes": record.size_bytes,
        "page_count": record.page_count,
        "word_count": record.word_count,
        "character_count": record.character_count,
        "requires_ocr": record.requires_ocr,
        "created_at": record.created_at,
    }


@router.get("")
def list_documents(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
):
    repo = DocumentRepository(db)
    records = repo.list_documents(
        limit=limit,
        offset=offset,
    )

    return {
        "count": len(records),
        "limit": limit,
        "offset": offset,
        "documents": [
            serialize_document(record)
            for record in records
        ],
    }


@router.get("/{document_id}")
def retrieve_document(
    document_id: str,
    db=Depends(get_db),
    cache=Depends(get_cache),
):
    def loader():
        repo = DocumentRepository(db)
        record = repo.get_document(document_id)

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found",
            )

        return serialize_document(record)

    return get_or_load(
        cache,
        f"document:metadata:{document_id}",
        loader,
        ttl=300,
    )


@router.get("/{document_id}/chunks")
def retrieve_document_chunks(
    document_id: str,
    db=Depends(get_db),
    cache=Depends(get_cache),
):
    def loader():
        repo = DocumentRepository(db)

        if not repo.document_exists(document_id):
            raise HTTPException(
                status_code=404,
                detail="Document not found",
            )

        chunks = repo.get_chunks(document_id)

        return {
            "document_id": document_id,
            "chunk_count": len(chunks),
            "chunks": [
                {
                    "chunk_id": chunk.chunk_id,
                    "document_id": chunk.document_id,
                    "chunk_index": chunk.chunk_index,
                    "filename": chunk.filename,
                    "page": chunk.page,
                    "text": chunk.text,
                    "start_offset": chunk.start_offset,
                    "end_offset": chunk.end_offset,
                    "character_count": chunk.character_count,
                }
                for chunk in chunks
            ],
        }

    return get_or_load(
        cache,
        f"document:chunks:{document_id}",
        loader,
        ttl=300,
    )
