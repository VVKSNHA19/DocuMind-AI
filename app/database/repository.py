from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.models.document import Document, DocumentChunk


class DocumentRepository:

    def __init__(self, session):
        self.session = session

    def get_document(self, document_id):
        return self.session.get(Document, document_id)

    def document_exists(self, document_id):
        return self.get_document(document_id) is not None

    def get_chunks(self, document_id):
        statement = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )

        return list(self.session.scalars(statement).all())

    def list_documents(self, limit=100, offset=0):
        statement = (
            select(Document)
            .order_by(Document.created_at.desc())
            .offset(offset)
            .limit(limit)
        )

        return list(self.session.scalars(statement).all())

    def save_document(self, document, chunks):
        document_id = document["sha256"]

        try:
            statement = (
                insert(Document)
                .values(
                    document_id=document_id,
                    filename=document["filename"],
                    extension=document["extension"],
                    size_bytes=document["size_bytes"],
                    page_count=document["page_count"],
                    word_count=document["word_count"],
                    character_count=document["character_count"],
                    requires_ocr=document["requires_ocr"],
                    created_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_nothing(
                    index_elements=["document_id"]
                )
                .returning(Document.document_id)
            )

            inserted_id = self.session.execute(
                statement
            ).scalar_one_or_none()

            if inserted_id is None:
                existing_chunks = self.get_chunks(document_id)

                result = {
                    "status": "duplicate",
                    "document_id": document_id,
                    "chunk_count": len(existing_chunks),
                }

                self.session.commit()
                return result

            for chunk in chunks:
                if chunk["document_id"] != document_id:
                    raise ValueError("Chunk document ID mismatch")

                record = DocumentChunk(
                    chunk_id=chunk["chunk_id"],
                    document_id=document_id,
                    chunk_index=chunk["chunk_index"],
                    filename=chunk["filename"],
                    page=chunk["page"],
                    text=chunk["text"],
                    start_offset=chunk["start_offset"],
                    end_offset=chunk["end_offset"],
                    character_count=chunk["character_count"],
                )

                self.session.add(record)

            self.session.commit()

            return {
                "status": "stored",
                "document_id": document_id,
                "chunk_count": len(chunks),
            }

        except Exception:
            self.session.rollback()
            raise
