import hashlib
import json
import math
import re
from collections import Counter
from functools import lru_cache

from .config import remote_allowed


def tokens(text):
    return re.findall(r"(?u)\b\w+\b", text.casefold())


def unit(values):
    values = [float(x) for x in values]
    if not all(math.isfinite(x) for x in values):
        raise ValueError("Non-finite embedding")
    norm = math.sqrt(sum(x*x for x in values))
    return [x / norm for x in values] if norm else values


@lru_cache(maxsize=1)
def _encoder(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name, device="cpu")


def embed(text, cfg):
    if not text.strip():
        raise ValueError("Embedding input must not be blank")
    if cfg.embedding == "hash":
        # Deterministic lexical baseline, not a learned semantic embedding.
        v = [0.0] * cfg.dimensions
        for word, count in Counter(tokens(text)).items():
            digest = hashlib.blake2b(word.encode(), digest_size=16).digest()
            idx = int.from_bytes(digest[:8], "big") % cfg.dimensions
            v[idx] += (1 if digest[8] % 2 else -1) * (1 + math.log(count))
    elif cfg.embedding == "ollama":
        from .ollama_client import ollama_post
        result = ollama_post("/api/embed", {
            "model": "nomic-embed-text",
            "input": text
        })
        v = result["embeddings"][0]
    elif cfg.embedding == "sentence-transformer":
        v = _encoder(cfg.local_embedding_model).encode(text, normalize_embeddings=True).tolist()
    elif cfg.embedding == "bedrock":
        remote_allowed()
        import boto3
        from botocore.config import Config as BotocoreConfig
        client = boto3.client("bedrock-runtime", region_name=cfg.region,
                              config=BotocoreConfig(connect_timeout=5, read_timeout=45, retries={"total_max_attempts": 2}))
        response = client.invoke_model(
            modelId=cfg.embedding_id,
            body=json.dumps({"inputText": text, "dimensions": cfg.dimensions, "normalize": True}),
            contentType="application/json", accept="application/json")
        v = json.loads(response["body"].read())["embedding"]
    else:
        raise ValueError("Unknown embedding provider")
    if len(v) != cfg.dimensions:
        raise ValueError("Embedding dimension mismatch")
    return unit(v)


def cosine(a, b):
    if len(a) != len(b):
        raise ValueError("Vector dimension mismatch")
    return sum(x*y for x, y in zip(a, b))
