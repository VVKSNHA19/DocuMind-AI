from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import settings
from app.providers.aws_mock import (
    mock_s3_storage,
    MockTextract,
    MockBedrock,
    provider_status,
)

router = APIRouter(
    prefix="/api/v1/aws",
    tags=["AWS Mock Services"],
)


class StorageRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=20000)


class TextractRequest(BaseModel):
    text: str = Field(max_length=20000)


class BedrockRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    context: str = Field(default="", max_length=20000)


def ensure_mock_mode():
    if settings.aws_mode != "mock":
        raise HTTPException(
            status_code=503,
            detail="Only mock AWS mode is currently supported",
        )


@router.get("/status")
def aws_status():
    ensure_mock_mode()
    return provider_status()


@router.post("/s3/demo")
def s3_demo(request: StorageRequest):
    ensure_mock_mode()

    content = request.content.encode("utf-8")

    with mock_s3_storage(settings.aws_region) as storage:
        uploaded = storage.upload(
            request.filename, content
        )

        retrieved = storage.download(
            request.filename
        )

        return {
            "provider": "s3",
            "mode": "mock",
            "uploaded": uploaded,
            "retrieved_content": retrieved.decode("utf-8"),
            "verified": retrieved == content,
            "documents": storage.list_documents(),
            "persistent": False,
        }


@router.post("/textract/demo")
def textract_demo(request: TextractRequest):
    ensure_mock_mode()

    return MockTextract().extract_text(request.text)


@router.post("/bedrock/demo")
def bedrock_demo(request: BedrockRequest):
    ensure_mock_mode()

    if not request.prompt.strip():
        raise HTTPException(
            status_code=422,
            detail="Prompt cannot be blank",
        )

    return MockBedrock().generate(
        request.prompt,
        request.context,
    )
