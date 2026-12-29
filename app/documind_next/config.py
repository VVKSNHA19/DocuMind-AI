import os
from dataclasses import dataclass

from dotenv import load_dotenv


def env(name, default=""):
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Config:
    embedding: str = "hash"
    vectors: str = "local"
    generation: str = "extractive"
    ocr: str = "fixture"
    storage: str = "local"
    vision: bool = False
    tracing: bool = False
    rerank: str = "lexical"
    dimensions: int = 1024
    region: str = "ap-south-1"
    max_chunks: int = 2000
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    local_rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    @property
    def embedding_id(self):
        return {
            "hash": "hash-token-v1",
            "ollama": "nomic-embed-text",
            "bedrock": "amazon.titan-embed-text-v2:0",
            "sentence-transformer": self.local_embedding_model,
        }[self.embedding]

    @property
    def namespace(self):
        # Explicit model separation; use a dedicated DocuMind index.
        import hashlib
        fingerprint = hashlib.sha256(self.embedding_id.encode()).hexdigest()[:12]
        return f"documind-{fingerprint}-{self.dimensions}"


def remote_allowed():
    if env("DOCUMIND_ALLOW_REMOTE_CALLS") != "YES":
        raise RuntimeError("Remote calls are disabled. Obtain cost approval first.")


def require(name):
    value = env(name)
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


def settings():
    load_dotenv(override=False)
    c = Config(
        embedding=env("DOCUMIND_EMBEDDINGS", "hash"),
        vectors=env("DOCUMIND_VECTORS", "local"),
        generation=env("DOCUMIND_GENERATION", "extractive"),
        ocr=env("DOCUMIND_OCR", "fixture"),
        storage=env("DOCUMIND_STORAGE", "local"),
        vision=env("DOCUMIND_VISION") == "YES",
        tracing=env("DOCUMIND_TRACING") == "YES",
        rerank=env("DOCUMIND_RERANK", "lexical"),
        dimensions=int(env("DOCUMIND_DIMENSIONS", "1024")),
        region=env("AWS_REGION", "ap-south-1"),
        max_chunks=int(env("DOCUMIND_MAX_CHUNKS", "2000")),
        local_embedding_model=env("DOCUMIND_LOCAL_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        local_rerank_model=env("DOCUMIND_LOCAL_RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
    )
    choices = [(c.embedding, {"hash", "bedrock", "sentence-transformer", "ollama"}),
               (c.vectors, {"local", "pinecone"}),
               (c.generation, {"extractive", "bedrock", "ollama"}),
               (c.ocr, {"fixture", "textract", "tesseract"}),
               (c.storage, {"local", "s3"}),
               (c.rerank, {"lexical", "cross-encoder"})]
    if any(value not in allowed for value, allowed in choices):
        raise RuntimeError("Invalid DocuMind provider configuration")
    if not 1 <= c.max_chunks <= 10000 or not 1 <= c.dimensions <= 4096:
        raise RuntimeError("Invalid corpus limit or vector dimension")
    if c.embedding == "ollama" and c.dimensions != 768:
        raise RuntimeError("Nomic requires 768 dimensions")
    if c.embedding == "bedrock" and c.dimensions not in {256, 512, 1024}:
        raise RuntimeError("Titan V2 requires 256, 512 or 1024 dimensions")
    if c.embedding == "sentence-transformer" and c.dimensions != 384 and c.local_embedding_model == "sentence-transformers/all-MiniLM-L6-v2":
        raise RuntimeError("all-MiniLM-L6-v2 requires 384 dimensions")
    if (c.embedding == "bedrock" or c.vectors == "pinecone" or
        c.generation == "bedrock" or c.ocr == "textract" or c.storage == "s3" or
        c.vision or c.tracing):
        remote_allowed()
        require("DOCUMIND_API_KEY")
    return c
