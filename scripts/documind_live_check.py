"""Bounded, explicit live smoke checks; never changes application .env or Docker."""
import argparse
import getpass
import hashlib
import json
import math
import os
import re
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
PROFILE = "documind-ai"
REGION = "ap-south-1"
MODEL = "apac.amazon.nova-lite-v1:0"
POLICY = "Fictional Aster Labs travel policy. Employees must submit business travel receipts within 14 calendar days."
QUESTION = "Within how many calendar days must employees submit business travel receipts?"
REFERENCE = "14 calendar days."
LOG = OUT / "documind_live_checks.json"


class SmokeError(RuntimeError):
    pass


def need(condition, message):
    if not condition:
        raise SmokeError(message)


def record(stage, detail):
    OUT.mkdir(exist_ok=True)
    data = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    data[stage] = {"checked_at": datetime.now(timezone.utc).isoformat(), **detail}
    tmp = LOG.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(LOG)
    print(json.dumps(data[stage], indent=2), flush=True)


def aws():
    import boto3
    from botocore.config import Config
    # Ignore inherited access-key variables. Use only the named project profile.
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                 "AWS_SECURITY_TOKEN", "AWS_DEFAULT_PROFILE", "AWS_ENDPOINT_URL",
                 "AWS_ENDPOINT_URL_BEDROCK_RUNTIME", "AWS_ENDPOINT_URL_TEXTRACT",
                 "AWS_ENDPOINT_URL_S3", "AWS_ENDPOINT_URL_STS"):
        os.environ.pop(name, None)
    os.environ.update(AWS_PROFILE=PROFILE, AWS_REGION=REGION, AWS_DEFAULT_REGION=REGION,
                      AWS_EC2_METADATA_DISABLED="true", AWS_MAX_ATTEMPTS="1",
                      AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true")
    boto3.setup_default_session(profile_name=PROFILE, region_name=REGION)
    session = boto3.DEFAULT_SESSION
    config = Config(connect_timeout=8, read_timeout=70, retries={"total_max_attempts": 1})
    identity = session.client("sts", config=config).get_caller_identity()
    need("documind" in identity["Arn"].lower(), "AWS profile is not the expected DocuMind identity")
    return session, config, identity["Account"]


def app_config(**kw):
    from app.documind_next.config import Config
    os.environ.update(DOCUMIND_ALLOW_REMOTE_CALLS="YES", BEDROCK_TEXT_MODEL_ID=MODEL,
                      BEDROCK_MULTIMODAL_MODEL_ID=MODEL)
    return replace(Config(region=REGION), **kw)


def sample_image():
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (1100, 430), "white")
    # Pillow >=10.1 supports scalable built-in font; Windows Arial fallback.
    try:
        font = ImageFont.truetype("arial.ttf", 42)
    except OSError:
        font = ImageFont.load_default(size=42)
    draw = ImageDraw.Draw(image)
    for y, line in enumerate(("ASTER LABS - SYNTHETIC INVOICE", "Invoice ID: AST-2026-018",
                              "Total amount: INR 23600", "Payment due: 30 days")):
        draw.text((45, 45 + 85*y), line, font=font, fill="black")
    b = BytesIO()
    image.save(b, format="PNG")
    return b.getvalue()


def iam_policy():
    session, config, account = aws()
    bucket = input("Private Mumbai DocuMind bucket name: ").strip()
    need(re.fullmatch(r"documind-[a-z0-9.-]{3,54}", bucket), "Use a dedicated documind-* bucket")
    info = session.client("bedrock", config=config).get_inference_profile(inferenceProfileIdentifier=MODEL)
    resources = [info["inferenceProfileArn"], *[m["modelArn"] for m in info["models"]]]
    resources.append(f"arn:aws:bedrock:{REGION}::foundation-model/amazon.titan-embed-text-v2:0")
    policy = {"Version":"2012-10-17", "Statement":[
        {"Effect":"Allow", "Action":["bedrock:InvokeModel"], "Resource":resources},
        {"Effect":"Allow", "Action":"textract:DetectDocumentText", "Resource":"*",
         "Condition":{"StringEquals":{"aws:RequestedRegion":REGION}}},
        {"Effect":"Allow", "Action":["s3:GetBucketLocation","s3:GetBucketPublicAccessBlock","s3:GetBucketVersioning"],
         "Resource":f"arn:aws:s3:::{bucket}"},
        {"Effect":"Allow", "Action":["s3:PutObject","s3:GetObject","s3:DeleteObject"],
         "Resource":f"arn:aws:s3:::{bucket}/documind/live-smoke/*"}
    ]}
    (OUT/"documind_live_iam_policy.json").write_text(json.dumps(policy, indent=2), encoding="utf-8")
    record("iam_policy", {"status":"rendered_only", "note":"Attach only if permission is missing; does not modify IAM."})


def bedrock():
    from app.documind_next.embeddings import embed
    from app.documind_next.answer import answer
    from app.documind_next.retrieval import Chunk
    from dataclasses import asdict
    aws()
    cfg = app_config(embedding="bedrock", generation="bedrock")
    print("Titan: one synthetic embedding...", flush=True)
    vector = embed(POLICY, cfg)
    need(len(vector) == 1024 and all(math.isfinite(x) for x in vector), "Invalid Titan vector")
    print("Nova Lite: one grounded answer...", flush=True)
    chunk = Chunk("live-smoke-chunk", "live-smoke-doc", "documind_final_policy.txt", 1, POLICY)
    result = answer(QUESTION, [asdict(chunk)], cfg)
    need(result.get("citation_check") == "references_valid_not_entailment_verified"
         and re.search(r"\b14\b", result["answer"]), "Answer or source reference check failed")
    sample = {"user_input": QUESTION, "retrieved_contexts": [POLICY],
              "response": result["answer"], "reference": REFERENCE}
    (OUT / "documind_live_ragas_sample.json").write_text(json.dumps(sample, indent=2), encoding="utf-8")
    record("bedrock", {"status": "passed", "model": MODEL, "embedding_model": cfg.embedding_id,
                       "dimension": len(vector), "answer": result["answer"], "citation_check": result["citation_check"],
                       "note": "One synthetic example; not an entailment guarantee"})


def s3_check():
    session, config, account = aws()
    bucket = input("Existing PRIVATE DocuMind S3 bucket name: ").strip()
    need(re.fullmatch(r"documind-[a-z0-9.-]{3,54}", bucket), "Use a dedicated documind-* bucket")
    s3 = session.client("s3", config=config)
    args = {"Bucket": bucket, "ExpectedBucketOwner": account}
    loc = s3.get_bucket_location(**args).get("LocationConstraint")
    need(loc == REGION, "Bucket must be in ap-south-1")
    block = s3.get_public_access_block(**args)["PublicAccessBlockConfiguration"]
    need(all(block.get(k) is True for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")),
         "Enable all four bucket public access blocks")
    need(not s3.get_bucket_versioning(**args).get("Status"), "Use a never-versioned test bucket")
    key = "documind/live-smoke/" + uuid4().hex + ".txt"
    data = POLICY.encode()
    attempted = False
    try:
        attempted = True
        s3.put_object(**args, Key=key, Body=data, ContentType="text/plain", ServerSideEncryption="AES256")
        response = s3.get_object(**args, Key=key)
        with response["Body"] as body:
            read_back = body.read()
        need(read_back == data and response.get("ServerSideEncryption") == "AES256", "S3 bytes or encryption mismatch")
    finally:
        if attempted:
            # Unique key created by this invocation; never remove the bucket or other objects.
            try:
                s3.delete_object(**args, Key=key)
            except Exception:
                print("S3 cleanup failed. Remove ONLY this test object manually:", key, flush=True)
                raise
    record("s3", {"status":"passed", "bytes":len(data), "sha256":hashlib.sha256(data).hexdigest(),
                  "encryption":"AES256", "cleanup":"delete accepted for unique test key"})


def textract():
    from app.documind_next.images import image_text, validate_image
    aws()
    data = sample_image()
    (OUT / "documind_final_invoice.png").write_bytes(data)
    fmt = validate_image(data)
    print("Textract: one synthetic PNG page...", flush=True)
    text = image_text(data, fmt, "", app_config(ocr="textract"))
    need("23600" in text.replace(",", "").replace(" ", ""), "Textract did not recover synthetic total")
    record("textract", {"status":"passed", "pages":1, "extracted_text":text})


def vision():
    from app.documind_next.images import image_text, validate_image
    aws()
    data = sample_image()
    fmt = validate_image(data)
    print("Nova Lite: one image description...", flush=True)
    text = image_text(data, fmt, "Synthetic invoice image (no OCR performed in this test).",
                      app_config(vision=True))
    need("Visual description:" in text and "23600" in text.replace(",", "").replace(" ", ""),
         "Image description did not recover the synthetic invoice amount")
    record("vision", {"status":"passed", "model":MODEL, "description":text, "note":"Image description test, not image embedding"})


def pinecone():
    from pinecone import Pinecone
    from app.documind_next.retrieval import Chunk, index_chunks, dense
    need(input("Confirm dedicated Pinecone STARTER (free) plan; type FREE: ").strip() == "FREE", "Free plan not confirmed")
    name = input("Existing dedicated index name (documind-*): ").strip()
    need(re.fullmatch(r"documind-[a-z0-9-]+", name), "Use a dedicated index")
    key = getpass.getpass("Pinecone API key (hidden): ").strip()
    need(bool(key), "Missing API key")
    pc = Pinecone(api_key=key)
    desc = pc.describe_index(name)
    need(desc.dimension == 1024 and desc.metric == "cosine" and desc.status.ready, "Index must be ready, 1024-dimension cosine")
    need(not getattr(desc.spec, "pod", None), "Use a serverless index, not paid pods")
    # Existing index host is discovered, not typed. No index creation.
    os.environ.update(PINECONE_API_KEY=key, DOCUMIND_PINECONE_HOST=desc.host)
    aws()
    cfg = app_config(embedding="bedrock", vectors="pinecone")
    token = uuid4().hex
    chunk = Chunk("smoke-" + token, "smoke-" + token, "documind_final_policy.txt", 1, POLICY)
    idx = pc.Index(host=desc.host)
    try:
        print("Pinecone: one Titan vector upsert; waiting 20 seconds...", flush=True)
        result = index_chunks([chunk], cfg)
        need(result["indexed"] == 1, "Unexpected index count")
        time.sleep(20)
        hits = dense(QUESTION, [chunk], cfg, 1)
        need(bool(hits) and hits[0][0] == chunk.chunk_id, "No matching result yet; index may be eventually consistent")
    finally:
        try:
            idx.delete(ids=[chunk.chunk_id], namespace=cfg.namespace)
        except Exception:
            print("Pinecone cleanup failed. Remove ONLY vector", chunk.chunk_id, "in", cfg.namespace, flush=True)
            raise
    record("pinecone", {"status":"passed", "index":name,"namespace":cfg.namespace,
                        "top1_score":hits[0][1], "dimension":1024, "cleanup":"delete accepted for unique test vector"})


def langfuse():
    need(input("Confirm Langfuse HOBBY (free) plan; type FREE: ").strip() == "FREE", "Free plan not confirmed")
    host = input("Langfuse cloud base URL (https://cloud.langfuse.com or https://us.cloud.langfuse.com): ").strip().rstrip("/")
    need(host in {"https://cloud.langfuse.com", "https://us.cloud.langfuse.com"}, "Use official cloud project URL")
    pk = getpass.getpass("Langfuse public key (hidden): ").strip()
    sk = getpass.getpass("Langfuse secret key (hidden): ").strip()
    need(bool(pk) and bool(sk), "Missing Langfuse keys")
    os.environ.update(LANGFUSE_BASE_URL=host, LANGFUSE_HOST=host, LANGFUSE_PUBLIC_KEY=pk,
                      LANGFUSE_SECRET_KEY=sk, LANGFUSE_TRACING_ENABLED="true")
    from langfuse import get_client
    client = get_client()
    need(client.auth_check(), "Langfuse authentication failed")
    with client.start_as_current_observation(as_type="span", name="documind-final-synthetic-smoke") as span:
        span.update(metadata={"synthetic":True, "stage":"live smoke", "documents":1})
        trace_id = client.get_current_trace_id()
    need(bool(trace_id), "Langfuse trace ID was not generated")
    client.flush()
    record("langfuse", {"status":"trace_submitted", "trace_id":trace_id,
                        "note":"Open Langfuse Traces and verify this ID; flush alone does not prove delivery."})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=["iam_policy","bedrock","s3","textract","vision","pinecone","langfuse"])
    p.add_argument("--approve-limited-live", action="store_true")
    args = p.parse_args()
    need(args.approve_limited_live, "Explicit limited-live approval flag required")
    need(Path.cwd().resolve() == ROOT and (ROOT / "app/documind_next/config.py").exists(), "Run from DocuMind project root")
    OUT.mkdir(exist_ok=True)
    record(args.stage, {"status":"started"})
    try:
        globals()[{"s3":"s3_check"}.get(args.stage, args.stage)]()
    except Exception as exc:
        # AWS error codes only (no account IDs or credentials; no full SDK errors).
        response = getattr(exc, "response", None)
        error = response.get("Error", {}).get("Code", type(exc).__name__) if isinstance(response, dict) else type(exc).__name__
        record(args.stage, {"status":"not_passed", "error_code":error})
        if isinstance(exc, SmokeError):
            print(str(exc), file=sys.stderr)
        else:
            print("Stage did not pass. Share only the error code above (not keys or .env).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
