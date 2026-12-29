"""Measured synthetic local RAG/OCR smoke evaluation. No cloud calls."""
import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from statistics import median, mean
import re

import httpx
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
BASE = "http://127.0.0.1:8002"
CASES = [
    ("atlas_travel.txt", "Atlas travel receipts must be submitted within 14 calendar days.",
     "When must Atlas travel receipts be submitted?", "14 calendar days", r"\b14\b"),
    ("atlas_security.txt", "Atlas enforces multi-factor authentication for administrator access.",
     "What authentication is required for Atlas administrators?", "multi-factor authentication", r"multi[- ]factor|\bMFA\b"),
    ("atlas_invoice.txt", "Atlas invoice payment terms are 30 calendar days.",
     "What is the Atlas invoice payment term?", "30 calendar days", r"\b30\b"),
    ("atlas_retention.txt", "Atlas retains monthly backups for 90 days.",
     "How long are Atlas monthly backups retained?", "90 days", r"\b90\b"),
]


def main():
    OUT.mkdir(exist_ok=True)
    with httpx.Client(timeout=450, trust_env=False) as client:
        def call(method, path, **kwargs):
            r = client.request(method, BASE + path, **kwargs)
            r.raise_for_status()
            return r.json()

        status = call("GET", "/api/v1/intelligence/status")
        if (status["cloud_permitted"] or status["generation"] != "ollama"
                or status["embedding"] != "nomic-embed-text" or status["dimension"] != 768
                or status["vector_store"] != "local" or status["storage"] != "local"
                or status["ocr"] != "tesseract"):
            raise RuntimeError("Expected strictly local Ollama/Tesseract configuration")
        ids = {}
        for name, passage, _, _, _ in CASES:
            ids[name] = call("POST", "/api/v1/intelligence/ingest", files={
                "file":(name, passage.encode(), "text/plain")})["document_id"]
        retrieval = []
        samples = []
        answers = []
        for name, _, question, reference, pattern in CASES:
            for method in ("bm25", "dense", "hybrid"):
                result = call("POST", "/api/v1/intelligence/search", json={
                    "query":question, "document_ids":list(ids.values()), "top_k":3, "method":method})
                ranking = [h["document_id"] for h in result["hits"]]
                rank = ranking.index(ids[name])+1 if ids[name] in ranking else 0
                retrieval.append({"method":method, "question":question, "rank":rank,
                                  "latency_ms":result["latency_ms"]})
            result = call("POST", "/api/v1/intelligence/ask", json={
                "query":question, "document_ids":list(ids.values()), "top_k":3, "method":"hybrid"})
            cited = any(c["document_id"] == ids[name] for c in result["citations"])
            correct = bool(re.search(pattern, result["answer"], re.I)) and cited and result["generation"] == "ollama"
            answers.append({"question":question,"answer":result["answer"],"expected_source_cited":cited,
                            "reference_match":correct,"latency_ms":result["latency_ms"]})
            samples.append({"user_input":question, "retrieved_contexts":[x["text"] for x in result["hits"]],
                            "response":result["answer"], "reference":reference})
            print(f"Generated: {name} | reference match + expected source: {correct}", flush=True)
        abstain = call("POST", "/api/v1/intelligence/ask", json={"query":"What is the Atlas travel hotel nightly price limit?",
                        "document_ids":[ids["atlas_travel.txt"]],"top_k":1,"method":"hybrid"})
        abstained = abstain.get("citation_check") == "abstained" and not abstain["citations"] and abstain["grounded"] is False
        image = Image.new("RGB", (1200, 350), "white")
        try:
            font = ImageFont.truetype("arial.ttf", 60)
        except OSError:
            font = ImageFont.load_default(size=60)
        ImageDraw.Draw(image).text((50,70), "INVOICE TOTAL 23600", font=font, fill="black")
        ocr = {}
        for fmt, name, mime, route in (
            ("PNG","atlas_scan_invoice.png","image/png","images"),
            ("PDF","atlas_scan_invoice.pdf","application/pdf","ingest")):
            raw = BytesIO()
            image.save(raw, fmt)
            (OUT/name).write_bytes(raw.getvalue())
            response = call("POST", f"/api/v1/intelligence/{route}", files={"file":(name,raw.getvalue(),mime)})
            chunks = call("GET", f"/api/v1/documents/{response['document_id']}/chunks")["chunks"]
            recovered = " ".join(c["text"] for c in chunks)
            ocr[fmt] = {"provider":response.get("ocr"),"text":recovered,
                        "correct":response.get("ocr") == "tesseract" and "23600" in recovered}
        metrics = {}
        for method in ("bm25", "dense", "hybrid"):
            rs = [r for r in retrieval if r["method"] == method]
            metrics[method] = {"hit_at_1":mean(r["rank"]==1 for r in rs),
                               "hit_at_3":mean(r["rank"]>0 for r in rs),
                               "mrr_at_3":mean(1/r["rank"] if r["rank"] else 0 for r in rs),
                               "median_latency_ms":median(r["latency_ms"] for r in rs)}
        summary = {"checked_at":datetime.now(timezone.utc).isoformat(), "provider_status":status,
                   "cases":len(CASES),"retrieval":metrics,"reference_and_source_match_rate":mean(x["reference_match"] for x in answers),
                   "median_answer_latency_ms":median(x["latency_ms"] for x in answers),
                   "abstention_passed":abstained,"ocr":ocr,"answers":answers,
                   "qualification":"Four synthetic documents; source reference and phrase checks, not semantic entailment proof."}
        (OUT/"documind_final_local.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
        (OUT/"documind_final_ragas_samples.json").write_text(json.dumps(samples,indent=2),encoding="utf-8")
        print(json.dumps(summary,indent=2))
        if not (all(x["correct"] for x in ocr.values()) and abstained and all(x["reference_match"] for x in answers)):
            raise SystemExit("One or more acceptance checks failed; review the measured report")


if __name__ == "__main__":
    main()
