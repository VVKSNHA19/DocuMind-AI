from collections import Counter
from dataclasses import asdict, dataclass
from functools import lru_cache
import math

from .config import require, remote_allowed
from .embeddings import cosine, embed, tokens


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    document_id: str
    filename: str
    page: int | None
    text: str


def bm25(query, chunks, k1=1.5, b=0.75):
    terms = set(tokens(query))
    docs = [tokens(c.text) for c in chunks]
    if not docs:
        return []
    avg = max(sum(map(len, docs)) / len(docs), 1)
    counts = [Counter(doc) for doc in docs]
    dfs = {term: sum(term in freq for freq in counts) for term in terms}
    scores = []
    for c, words, freq in zip(chunks, docs, counts):
        score = 0.0
        for term in terms:
            df = dfs[term]
            idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
            tf = freq[term]
            score += idf * tf * (k1 + 1) / (tf + k1*(1-b+b*len(words)/avg))
        if score > 0:
            scores.append((c.chunk_id, score))
    return sorted(scores, key=lambda x: (-x[1], x[0]))


def rrf(*rankings, k=60):
    scores = {}
    for ranking in rankings:
        for i, (chunk_id, _) in enumerate(ranking, 1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1/(k+i)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


# Only local embeddings cached in memory. Cloud vectors live in the remote index.
@lru_cache(maxsize=2048)
def _local_embed(text, cfg):
    return tuple(embed(text, cfg))


def _pinecone(cfg):
    remote_allowed()
    from pinecone import Pinecone
    pc = Pinecone(api_key=require("PINECONE_API_KEY"))
    return pc.Index(host=require("DOCUMIND_PINECONE_HOST"))


def index_chunks(chunks, cfg):
    if cfg.vectors != "pinecone" or cfg.embedding not in {"bedrock", "ollama"}:
        raise ValueError("Use Bedrock or Ollama embeddings with a compatible dedicated Pinecone index")
    remote_allowed()
    index = _pinecone(cfg)
    total = 0
    for start in range(0, len(chunks), 32):
        batch = chunks[start:start+32]
        vectors = [{"id": c.chunk_id, "values": embed(c.text, cfg),
                    "metadata": {"document_id": c.document_id}}
                   for c in batch]
        if vectors:
            index.upsert(vectors=vectors, namespace=cfg.namespace)
            total += len(vectors)
    return {"indexed": total, "namespace": cfg.namespace, "embedding": cfg.embedding_id,
            "note": "Index updates may be eventually consistent; no automatic deletion."}


def dense(query, chunks, cfg, limit):
    if not chunks:
        return []
    if cfg.vectors == "pinecone":
        if cfg.embedding not in {"bedrock", "ollama"}:
            raise ValueError("Pinecone requires Bedrock or Ollama semantic embeddings")
        if len({c.document_id for c in chunks}) > 1000:
            raise ValueError("Pinecone filter too large")
        result = _pinecone(cfg).query(
            vector=embed(query, cfg), top_k=limit,
            namespace=cfg.namespace, include_metadata=False,
            filter={"document_id": {"$in": sorted({c.document_id for c in chunks})}},
        )
        valid = {c.chunk_id for c in chunks}
        return [(m.id, float(m.score)) for m in result.matches
                if m.id in valid and m.score > 0]
    if cfg.embedding == "bedrock":
        raise ValueError("Use Pinecone with Bedrock; no per-query paid corpus embedding")
    q = _local_embed(query, cfg)
    scored = [(c.chunk_id, cosine(q, _local_embed(c.text, cfg))) for c in chunks]
    return sorted((x for x in scored if x[1] > 0),
                  key=lambda x: (-x[1], x[0]))[:limit]


@lru_cache(maxsize=1)
def _cross_encoder(model):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(model, device="cpu")


def search(query, chunks, cfg, top_k=5, method="hybrid"):
    if not tokens(query):
        raise ValueError("Query must contain words or numbers")
    if method not in ("bm25", "dense", "hybrid"):
        raise ValueError("Unknown search method")
    pool = min(max(top_k * 4, 20), 100)
    sparse = bm25(query, chunks)[:pool] if method != "dense" else []
    vector = dense(query, chunks, cfg, pool) if method != "bm25" else []
    fused = rrf(sparse, vector)
    by_id = {c.chunk_id: c for c in chunks}
    terms = set(tokens(query))
    candidates = [(by_id[cid], score) for cid, score in fused]
    if cfg.rerank == "cross-encoder" and candidates:
        scores = _cross_encoder(cfg.local_rerank_model).predict(
            [(query, c.text) for c, _ in candidates])
        ranked = [(c, rrf_score, float(score))
                  for (c, rrf_score), score in zip(candidates, scores)]
    else:
        # Transparent, lexical reranker; not a learned cross encoder.
        ranked = [(c, score, score + 0.02 * len(terms & set(tokens(c.text))) / len(terms))
                  for c, score in candidates]
    ranked.sort(key=lambda x: (-x[2], x[0].chunk_id))
    return [{**asdict(c), "rrf_score": rrf_score, "rerank_score": score}
            for c, rrf_score, score in ranked[:top_k]]
