"""Optional real RAGAS LLM evaluation; external model requests cost money."""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--approve-llm-eval", action="store_true")
    args = p.parse_args()
    load_dotenv(override=False)
    if not args.approve_llm_eval or os.getenv("DOCUMIND_ALLOW_REMOTE_CALLS") != "YES":
        p.error("Remote evaluation requires both explicit approval and DOCUMIND_ALLOW_REMOTE_CALLS=YES")
    from ragas import EvaluationDataset, evaluate
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextRecall
    from langchain_aws import ChatBedrockConverse
    model = os.environ["DOCUMIND_EVALUATOR_MODEL_ID"]
    root = Path(__file__).resolve().parents[1]
    data = json.loads((root/"outputs/documind_ragas_samples.json").read_text(encoding="utf-8"))
    llm = ChatBedrockConverse(model_id=model, region_name=os.getenv("AWS_REGION","ap-south-1"),temperature=0)
    result = evaluate(dataset=EvaluationDataset.from_list(data),
        metrics=[Faithfulness(), LLMContextRecall()], llm=LangchainLLMWrapper(llm),
        raise_exceptions=True)
    result.to_pandas().to_csv(root/"outputs/documind_ragas_results.csv",index=False)
    print(result)


if __name__ == "__main__":
    main()
