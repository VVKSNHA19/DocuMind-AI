"""One actual generated synthetic answer; bounded RAGAS evaluation on Bedrock."""
import argparse
import json
import math
import os
from pathlib import Path
from threading import Lock
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
MODEL = "apac.amazon.nova-lite-v1:0"

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--approve-llm-eval", action="store_true")
    a = p.parse_args()
    if not a.approve_llm_eval:
        p.error("Explicit live evaluator approval required")
    if Path.cwd().resolve() != ROOT:
        p.error("Run from DocuMind root")
    os.environ.update(RAGAS_DO_NOT_TRACK="true", AWS_EC2_METADATA_DISABLED="true",
                      AWS_IGNORE_CONFIGURED_ENDPOINT_URLS="true")
    # Use the named AWS profile, not any inherited credentials.
    for k in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN",
              "AWS_ENDPOINT_URL","AWS_ENDPOINT_URL_BEDROCK_RUNTIME","AWS_ENDPOINT_URL_STS"):
        os.environ.pop(k, None)
    import boto3
    from botocore.config import Config
    from ragas import EvaluationDataset, evaluate
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextRecall
    from ragas.run_config import RunConfig
    from langchain_aws import ChatBedrockConverse
    session = boto3.Session(profile_name="documind-ai", region_name="ap-south-1")
    client_cfg = Config(connect_timeout=8, read_timeout=75, retries={"total_max_attempts":1})
    identity = session.client("sts", config=client_cfg).get_caller_identity()
    if "documind" not in identity["Arn"].lower():
        raise RuntimeError("Wrong IAM identity")
    for old in ("documind_ragas_live_summary.json", "documind_ragas_live_results.csv"):
        (OUT / old).unlink(missing_ok=True)
    sample = json.loads((OUT / "documind_live_ragas_sample.json").read_text(encoding="utf-8"))
    if sample["reference"] != "14 calendar days." or not sample["retrieved_contexts"][0].startswith("Fictional Aster Labs"):
        raise RuntimeError("Expected only the generated synthetic smoke example")
    client = session.client("bedrock-runtime", config=client_cfg)
    calls = 0
    lock = Lock()
    # Enforce max 8 Converse requests, no retry at boto level; also limit output per call.
    def budget_guard(**kwargs):
        nonlocal calls
        with lock:
            if calls >= 8:
                raise RuntimeError("RAGAS smoke inference call cap reached")
            calls += 1
            print(f"RAGAS judge request {calls}/8", flush=True)
    client.meta.events.register("before-call.bedrock-runtime.Converse", budget_guard)
    def reject_stream(**kwargs):
        raise RuntimeError("Streaming is disabled for bounded evaluation")
    client.meta.events.register("before-call.bedrock-runtime.ConverseStream", reject_stream)
    llm = ChatBedrockConverse(client=client, model=MODEL, region_name="ap-south-1",
                             temperature=0, max_tokens=1024, disable_streaming=True)
    cfg = RunConfig(timeout=100, max_workers=1, max_retries=1, max_wait=1)
    result = evaluate(dataset=EvaluationDataset.from_list([sample]), llm=LangchainLLMWrapper(llm, run_config=cfg),
                      metrics=[Faithfulness(max_retries=0), LLMContextRecall(max_retries=0)],
                      run_config=cfg, raise_exceptions=True, show_progress=True)
    frame = result.to_pandas()
    scores = {name:float(frame[name].iloc[0]) for name in ("faithfulness","context_recall")}
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in scores.values()):
        raise RuntimeError("Missing/invalid score; do not report as passed")
    frame.to_csv(OUT / "documind_ragas_live_results.csv", index=False)
    summary = {"status":"scored", "checked_at":datetime.now(timezone.utc).isoformat(),
               "model":MODEL, "cases":1, "judge_requests":calls, **scores,
               "qualification":"One synthetic smoke case; LLM judge, not production quality proof."}
    (OUT / "documind_ragas_live_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
