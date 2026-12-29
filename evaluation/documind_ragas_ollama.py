"""Optional local RAGAS 0.2.15 judge, only on synthetic results."""
import json
import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main():
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    from ragas import EvaluationDataset, evaluate
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextRecall
    from ragas.run_config import RunConfig
    from langchain_ollama import ChatOllama
    data = json.loads((ROOT/"outputs/documind_final_ragas_samples.json").read_text(encoding="utf-8"))
    if len(data)!=4 or not all("Atlas" in s["user_input"] for s in data):
        raise RuntimeError("Expected only four Atlas synthetic evaluation samples")
    llm = ChatOllama(model="qwen2.5:3b",base_url="http://127.0.0.1:11434",
                     temperature=0, num_ctx=4096, num_predict=512)
    config = RunConfig(timeout=240,max_workers=1,max_retries=1,max_wait=1)
    result = evaluate(dataset=EvaluationDataset.from_list(data),
                      metrics=[Faithfulness(max_retries=0), LLMContextRecall(max_retries=0)],
                      llm=LangchainLLMWrapper(llm,run_config=config),run_config=config,
                      raise_exceptions=True,show_progress=True)
    frame = result.to_pandas()
    for column in ("faithfulness","context_recall"):
        if len(frame[column])!=4 or not all(math.isfinite(float(v)) and 0<=float(v)<=1 for v in frame[column]):
            raise RuntimeError("Invalid judge result: do not report RAGAS scores")
    frame.to_csv(ROOT/"outputs/documind_ragas_ollama.csv",index=False)
    print(frame[["faithfulness","context_recall"]].mean())
if __name__ == "__main__":
    main()
