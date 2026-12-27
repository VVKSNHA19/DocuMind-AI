"""Small transparent synthetic smoke evaluation, not a production benchmark."""
import argparse
import csv
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx
from dotenv import load_dotenv

load_dotenv(override=False)
ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ("travel_policy.txt","When are travel receipts due?","14 calendar days"),
    ("security_policy.txt","What authentication is required?", "multi-factor authentication"),
    ("invoice_policy.txt","What is the standard invoice payment term?", "30 calendar days"),
    ("retention_policy.txt","How long are monthly backups retained?", "90 days"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-remote", action="store_true")
    args = parser.parse_args()
    base = os.getenv("DOCUMIND_API_URL", "http://127.0.0.1:8002").rstrip("/")
    key = os.getenv("DOCUMIND_API_KEY", "")
    headers = {"X-DocuMind-Key":key} if key else {}
    rows, ragas_data = [], []
    with httpx.Client(timeout=120, headers=headers) as client:
        def call(method, path, **kw):
            r = client.request(method, base+path, **kw)
            r.raise_for_status()
            return r.json()
        status = call("GET","/api/v1/intelligence/status")
        if status["cloud_permitted"] and not args.allow_remote:
            raise RuntimeError("Remote evaluation disabled; explicit cost approval required")
        if status["vector_store"] == "pinecone":
            raise RuntimeError("Index synthetic demo documents explicitly before remote evaluation. Use local mode for this benchmark.")
        ids = {}
        for fname, _, _ in CASES:
            content = (ROOT/"data/sample"/fname).read_bytes()
            result = call("POST","/api/v1/documents/upload",files={"file":(fname,content,"text/plain")})
            ids[fname] = result["document_id"]
        for fname, q, reference in CASES:
            start = perf_counter()
            result = call("POST","/api/v1/intelligence/ask",json={"query":q,"top_k":3,
                          "document_ids":list(ids.values())})
            elapsed = (perf_counter()-start)*1000
            ranking = [h["document_id"] for h in result["hits"]]
            # Rank chunks; this toy corpus has one chunk per document.
            rank = ranking.index(ids[fname])+1 if ids[fname] in ranking else 0
            rows.append({"question":q,"expected_source":fname,"rank":rank,"hit_at_3":int(rank>0),
                "reciprocal_rank":1/rank if rank else 0,"reference_phrase_match":int(reference.lower() in result["answer"].lower()),
                "latency_ms":round(elapsed,2)})
            ragas_data.append({"user_input":q,"retrieved_contexts":[h["text"] for h in result["hits"]],
                               "response":result["answer"],"reference":reference})
    out = ROOT/"outputs"
    out.mkdir(exist_ok=True)
    with (out/"documind_benchmark.csv").open("w",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    (out/"documind_ragas_samples.json").write_text(json.dumps(ragas_data,indent=2),encoding="utf-8")
    summary = {"cases":len(rows), "hit_at_3":sum(r["hit_at_3"] for r in rows)/len(rows),
               "mrr_at_3":sum(r["reciprocal_rank"] for r in rows)/len(rows),
               "reference_phrase_match_rate":sum(r["reference_phrase_match"] for r in rows)/len(rows),
               "median_latency_ms":median(r["latency_ms"] for r in rows),
               "provider_status":status, "qualification":"Synthetic four-document smoke benchmark only"}
    (out/"documind_benchmark_summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))


if __name__ == "__main__":
    main()
