# DocuMind AI
Enterprise-style, local-first document intelligence and retrieval-augmented generation portfolio project by Vivek Sinha.

## Architecture
```mermaid
flowchart TD
    UI[Streamlit :8503] --> API[FastAPI :8002]
    API --> OCR[PDF parsing / offline OCR]
    OCR --> DB[(PostgreSQL documents and chunks)]
    API --> Redis[(Redis metadata cache)]
    DB --> RET[BM25 + semantic retrieval + RRF + lexical reranking]
    Ollama[Nomic 768d / Qwen 2.5 3B] --> RET
    RET --> GEN[Local generation with source references]
    GEN --> UI
    API -. optional authorized cloud .-> AWS[Bedrock / S3 / Textract]
    RET -. optional approved index .-> PC[Pinecone]
    API -. optional metadata tracing .-> LF[Langfuse]
```

## Evidence and verification
- 80 baseline tests passed in 15.37 seconds on Windows on 29 Dec 2026, before the final OCR/provider patch.
- Local Ollama RAG returned the correct 17-day policy deadline with numbered source reference; reported latency was 54.26 seconds for that single request.
- Unsupported question: the API abstained and returned no citations.
- Bedrock provider code is present; live inference is **not verified**. Both Titan V2 and Nova Lite returned NOT_AUTHORIZED on the AWS Free plan. No ECS deployment.
- Final OCR and regression/benchmark results must be measured after applying the final patch. The generated result files are in outputs/ (private by default).
- Citations are checked against retrieved passages; automatic semantic entailment is not guaranteed.
- Local retrieval uses on-demand cached embeddings, not a durable ANN vector database. Pinecone is optional and requires compatible model dimensions plus explicit approval.

## Run locally on Windows
Prerequisites: Docker Desktop, an existing project virtual environment and local PostgreSQL configuration, Ollama with qwen2.5:3b and nomic-embed-text. The deployment binds all exposed ports to localhost.
```powershell
.\scripts\Start-DocuMind.ps1 -Build
.\scripts\Test-DocuMind.ps1
& ".\.venv\Scripts\python.exe" -m evaluation.documind_final_local
```
Dashboard: http://127.0.0.1:8503. API docs: http://127.0.0.1:8002/docs.
Stop: `.\scripts\Stop-DocuMind.ps1` (no volumes removed).
Select a document in the Search/Ask tabs. OCR supports PNG/JPEG and up to five textless PDF pages per upload, in English. OCR is not a perfect layout/table extractor.

## Evaluation
The final synthetic evaluation measures Hit@1, Hit@3, MRR@3, answer latency, expected-source and reference matches, abstention, and image/PDF OCR. These are toy-corpus metrics, not a production benchmark. Optional local RAGAS judge script requires a separately validated dependency environment and successful scores; do not claim RAGAS scores if it fails.

## Cloud
Bedrock Titan/Nova, S3, Textract, Pinecone and Langfuse are optional providers. See `docs/provider-settings.example`. Cloud operations are off by default; never commit credentials, upload confidential data or create paid resources without approval. Existing dedicated Pinecone Starter index can be tested with local Nomic embeddings or authorized Titan embeddings, using the appropriate dimension. ECR/ECS remain deployment targets, not verified deployments.

## Stack
Python, FastAPI, Streamlit, PostgreSQL, Redis, Ollama, Nomic, Qwen, BM25, RRF, Tesseract, Poppler, Docker, GitHub Actions; optional Bedrock, Textract, S3, Pinecone, Langfuse and RAGAS.

## Final measured evaluation

- Total automated tests: 91
- Passed: 89
- Failed: 0
- Skipped: 2
- Synthetic question answering checks: 4/4
- Hybrid Hit@1: 100%
- Hybrid Hit@3: 100%
- Hybrid MRR@3: 1.0
- Median answer latency: 7.83 seconds
- Image OCR: Passed
- Scanned PDF OCR: Passed
- Unsupported question abstention: Passed

Evaluation results are based on a small synthetic corpus,
not a production-scale accuracy benchmark.

