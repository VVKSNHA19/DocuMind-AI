import hashlib
import hmac
import logging
import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.database.repository import DocumentRepository
from app.models.document import DocumentChunk
from app.services.chunker import chunk_document

from .answer import answer
from .config import settings
from .images import image_text, store_image, validate_image
from .observability import observe
from .retrieval import Chunk, index_chunks, search

router = APIRouter(prefix="/api/v1/intelligence", tags=["Document intelligence"])
log = logging.getLogger(__name__)


async def api_key_guard(request, call_next):
    # Protect *all* existing and new routes when configured, except liveness.
    from dotenv import load_dotenv
    load_dotenv(override=False)
    key = os.getenv("DOCUMIND_API_KEY", "")
    required = os.getenv("DOCUMIND_REQUIRE_API_KEY") == "YES" or os.getenv("DOCUMIND_ALLOW_REMOTE_CALLS") == "YES"
    if request.url.path != "/health":
        if required and not key:
            return JSONResponse({"detail": "API authentication not configured"}, status_code=503)
        if key and not hmac.compare_digest(request.headers.get("X-DocuMind-Key", "").encode(), key.encode()):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=10)
    method: str = Field(default="hybrid", pattern="^(bm25|dense|hybrid)$")
    document_ids: list[str] | None = Field(default=None, max_length=100)


class IndexRequest(BaseModel):
    document_ids: list[str] = Field(min_length=1, max_length=20)


def corpus(db, cfg, ids=None):
    statement = select(DocumentChunk).order_by(DocumentChunk.chunk_id)
    if ids is not None:
        if not ids or any(len(i) != 64 for i in ids):
            raise ValueError("Use valid SHA-256 document IDs")
        statement = statement.where(DocumentChunk.document_id.in_(ids))
    rows = list(db.scalars(statement.limit(cfg.max_chunks + 1)))
    if len(rows) > cfg.max_chunks:
        raise ValueError("Corpus limit exceeded. Filter by document IDs.")
    return [Chunk(r.chunk_id, r.document_id, r.filename, r.page, r.text)
            for r in rows if r.text.strip()]


def _run(request, db, generate):
    try:
        cfg = settings()
        with observe("rag" if generate else "retrieval", cfg) as meta:
            hits = search(request.query, corpus(db, cfg, request.document_ids),
                          cfg, request.top_k, request.method)
            meta.update({"method": request.method, "embedding": cfg.embedding_id,
                         "hit_count": len(hits), "generation": cfg.generation})
            result = {"hits": hits, "embedding": cfg.embedding_id,
                      "vector_store": cfg.vectors, "reranker": cfg.rerank}
            if generate:
                result.update(answer(request.query, hits, cfg))
        result["latency_ms"] = meta["duration_ms"]
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.warning("Intelligence request failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Retrieval provider or database unavailable; inspect local configuration") from exc


@router.get("/status")
def status():
    try:
        cfg = settings()
        return {"embedding": cfg.embedding_id, "dimension": cfg.dimensions,
                "vector_store": cfg.vectors, "generation": cfg.generation,
                "ocr": cfg.ocr, "storage": cfg.storage, "vision": cfg.vision,
                "rerank": cfg.rerank, "tracing": cfg.tracing,
                "cloud_permitted": os.getenv("DOCUMIND_ALLOW_REMOTE_CALLS") == "YES"}
    except Exception:
        raise HTTPException(503, "Provider configuration invalid")


@router.post("/search")
def search_api(request: SearchRequest, db: Session = Depends(get_db)):
    return _run(request, db, False)


@router.post("/ask")
def ask_api(request: SearchRequest, db: Session = Depends(get_db)):
    return _run(request, db, True)


@router.post("/index")
def index_api(request: IndexRequest, db: Session = Depends(get_db)):
    try:
        cfg = settings()
        chunks = corpus(db, cfg, request.document_ids)
        if not chunks:
            raise ValueError("No chunks found")
        return index_chunks(chunks, cfg)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.warning("Indexing failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Remote indexing unavailable") from exc


@router.post("/images")
def ingest_image(file: UploadFile = File(...), fixture_text: str = Form(""),
                 db: Session = Depends(get_db)):
    try:
        cfg = settings()
        data = file.file.read(4 * 1024 * 1024 + 1)
        fmt = validate_image(data)
        raw_id = hashlib.sha256(data).hexdigest()
        # Prevent remote duplicate calls and distinguish fixture vs actual extraction.
        extraction_id = hashlib.sha256(
            (raw_id + ":" + cfg.ocr + ":" + str(cfg.vision) + ":" +
             (hashlib.sha256(fixture_text.encode()).hexdigest() if cfg.ocr == "fixture" else "")
             ).encode()).hexdigest()
        repo = DocumentRepository(db)
        if repo.document_exists(extraction_id):
            return {"status": "duplicate", "document_id": extraction_id,
                    "chunk_count": len(repo.get_chunks(extraction_id)), "ocr": cfg.ocr}
        if len(fixture_text) > 20000:
            raise ValueError("Fixture text too long")
        text = image_text(data, fmt, fixture_text, cfg)
        if not text:
            raise ValueError("No text extracted")
        original = store_image(data, fmt, cfg)
        doc = {"sha256": extraction_id, "filename": Path(file.filename or f"image.{fmt}").name,
               "extension": "."+fmt, "size_bytes": len(data), "page_count": 1,
               "word_count": len(text.split()), "character_count": len(text),
               "requires_ocr": False, "sections": [{"page": 1, "text": text}]}
        result = repo.save_document(doc, chunk_document(doc))
        return {**result, "image_sha256": raw_id, "original": original,
                "ocr": cfg.ocr, "vision": cfg.vision}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.warning("Image ingestion failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Image processing or storage unavailable") from exc
    finally:
        file.file.close()


@router.post("/ingest")
def ingest_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Preserve original bytes (local/S3) and persist extracted metadata/chunks."""
    try:
        from app.services.document_processor import extract_document
        from .config import remote_allowed, require
        from uuid import uuid4
        cfg = settings()
        data = file.file.read(20 * 1024 * 1024 + 1)
        if len(data) > 20 * 1024 * 1024:
            raise HTTPException(413, "Document exceeds 20 MiB")
        doc = extract_document(file.filename or "unknown", data)
        raw_id = doc["sha256"]
        raw_key = f"documents/{raw_id}{doc['extension']}"
        used_local_ocr = bool(doc["requires_ocr"] and cfg.ocr == "tesseract")
        if used_local_ocr:
            from .local_ocr import ENGINE_VERSION, ocr_missing_pdf_pages
            doc = ocr_missing_pdf_pages(data, doc)
            # Retain prior raw-document metadata and avoid duplicate blank-page records.
            doc["sha256"] = hashlib.sha256(
                (raw_id + ":" + ENGINE_VERSION).encode()).hexdigest()
        if cfg.storage == "s3":
            remote_allowed()
            import boto3
            boto3.client("s3", region_name=cfg.region).put_object(
                Bucket=require("S3_BUCKET_NAME"), Key="documind/" + raw_key,
                Body=data, ServerSideEncryption="AES256",
                ContentType="application/octet-stream")
            original = "s3:documind/" + raw_key
        else:
            path = Path("storage") / raw_key
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f".{uuid4().hex}.tmp")
            try:
                tmp.write_bytes(data)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
            original = str(path)
        result = DocumentRepository(db).save_document(doc, chunk_document(doc))
        return {**result, "filename": doc["filename"], "requires_ocr": doc["requires_ocr"],
                "original": original, "storage_provider": cfg.storage,
                "raw_sha256": raw_id, "ocr": "tesseract" if used_local_ocr else "not_required_or_not_run"}
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.warning("Ingestion failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Document processing, storage or database unavailable") from exc
    finally:
        file.file.close()
