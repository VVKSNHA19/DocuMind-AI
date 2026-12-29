"""One approved synthetic vector on an existing free Pinecone index; no AWS."""
import getpass
import os
import re
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import json
from uuid import uuid4

from app.documind_next.config import Config
from app.documind_next.retrieval import Chunk, index_chunks, dense

def main():
    if input("Confirm existing dedicated Pinecone Starter free index and approve one upsert/query/cleanup (type FREE): ").strip()!="FREE":
        raise SystemExit("No calls made")
    name = input("Existing 768-dimensional cosine index name (documind-*): ").strip()
    if not re.fullmatch(r"documind-[a-z0-9-]+", name):
        raise SystemExit("Dedicated index required")
    from pinecone import Pinecone
    key=getpass.getpass("Pinecone API key (hidden): ")
    if not key:
        raise SystemExit("Key required")
    pc=Pinecone(api_key=key)
    desc=pc.describe_index(name)
    if desc.dimension != 768 or desc.metric != "cosine" or not desc.status.ready or not getattr(desc.spec,"serverless",None):
        raise RuntimeError("Expected ready 768-dimensional cosine serverless index")
    os.environ.update(DOCUMIND_ALLOW_REMOTE_CALLS="YES",PINECONE_API_KEY=key,
                      DOCUMIND_PINECONE_HOST=desc.host,DOCUMIND_OLLAMA_URL="http://127.0.0.1:11434")
    cfg=replace(Config(),embedding="ollama",dimensions=768,vectors="pinecone")
    token=uuid4().hex
    c=Chunk("smoke-"+token, "smoke-"+token,"synthetic_atlas.txt",1,
            "Fictional Atlas travel receipts are due within 14 calendar days.")
    idx=pc.Index(host=desc.host)
    result=None
    try:
        index_chunks([c],cfg)
        time.sleep(20)
        result=dense("When are Atlas travel receipts due?",[c],cfg,1)
        if not result or result[0][0]!=c.chunk_id:
            raise RuntimeError("No matching vector; eventual consistency possible")
    finally:
        idx.delete(ids=[c.chunk_id],namespace=cfg.namespace)
    output={"status":"passed","utc":datetime.now(timezone.utc).isoformat(),"dimension":768,
            "embedding":"nomic-embed-text","namespace":cfg.namespace,"top1_score":result[0][1],
            "cleanup":"delete accepted","qualification":"One synthetic vector; no Bedrock calls"}
    out=Path("outputs");out.mkdir(exist_ok=True)
    (out/"pinecone_nomic_smoke.json").write_text(json.dumps(output,indent=2),encoding="utf-8")
    print(json.dumps(output,indent=2))
if __name__=="__main__":
    main()
