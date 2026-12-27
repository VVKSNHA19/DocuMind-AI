from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_environment,
        "aws_mode": settings.aws_mode,
    }


@router.get("/api/v1/status")
def application_status():
    return {
        "application": settings.app_name,
        "api": "operational",
        "aws_mode": settings.aws_mode,
        "aws_region": settings.aws_region,
        "database": "not_connected",
        "redis": "not_connected",
        "document_processing": "pending",
        "retrieval": "pending",
        "cloud_providers": "not_connected",
    }
