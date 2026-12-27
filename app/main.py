from fastapi import FastAPI

from app.api.health import router as health_router
from app.core.config import settings


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Intelligent document processing and "
        "multimodal retrieval-augmented generation platform."
    ),
)

app.include_router(health_router)


@app.get("/", tags=["Home"])
def home():
    return {
        "message": "Welcome to DocuMind AI",
        "version": settings.app_version,
        "mode": settings.aws_mode,
        "documentation": "/docs",
        "health": "/health",
    }

from app.api.documents import router as documents_router

app.include_router(documents_router)

from app.api.aws import router as aws_router

app.include_router(aws_router)

from app.documind_next.api import router as intelligence_router, api_key_guard
app.include_router(intelligence_router)
app.middleware("http")(api_key_guard)
