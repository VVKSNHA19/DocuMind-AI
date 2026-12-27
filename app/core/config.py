from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DocuMind AI"
    app_version: str = "0.1.0"
    app_environment: str = "development"

    api_host: str = "127.0.0.1"
    api_port: int = 8002
    dashboard_port: int = 8503

    aws_mode: Literal["mock"] = "mock"
    aws_region: str = "ap-south-1"

    storage_directory: str = "storage"
    upload_directory: str = "uploads"

    max_upload_size_mb: int = 20
    chunk_size: int = 800
    chunk_overlap: int = 100

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
