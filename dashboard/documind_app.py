import os

import httpx
import streamlit as st
from dotenv import load_dotenv

load_dotenv(override=False)
BASE = os.getenv("DOCUMIND_API_URL", "http://127.0.0.1:8002").rstrip("/")
KEY = os.getenv("DOCUMIND_API_KEY", "")
HEADERS = {"X-DocuMind-Key": KEY} if KEY else {}

st.set_page_config(page_title="DocuMind AI", page_icon="📚", layout="wide")
st.title("DocuMind AI")
st.caption("Enterprise document intelligence · grounded retrieval · source evidence")

def request(method, path, **kwargs):
    with httpx.Client(timeout=450, headers=HEADERS) as client:
        r = client.request(method, BASE+path, **kwargs)
        if r.is_error:
            raise RuntimeError(f"API returned {r.status_code}: {r.text[:300]}")
        return r.json()

try:
    status = request("GET", "/api/v1/intelligence/status")
except Exception as exc:
    st.error(f"API unavailable: {exc}")
    st.stop()

cols = st.columns(4)
for col, label, value in zip(cols, ["Embeddings","Vector store","Generation","OCR"],
    [status["embedding"],status["vector_store"],status["generation"],status["ocr"]]):
    col.metric(label, value)

if status["embedding"] == "hash-token-v1":
    st.info("Local mode uses deterministic lexical vectors and extractive answers, not an LLM.")
if status["cloud_permitted"]:
    st.warning("Remote providers are enabled. Search, indexing and image processing may incur costs. Use only non-confidential documents.")

docs = []
upload, library, search_tab, ask_tab = st.tabs(["Upload", "Document library", "Search", "Ask"])
with upload:
    file = st.file_uploader("Choose a non-confidential document", type=["pdf","docx","txt","png","jpg","jpeg"])
    fixture = st.text_area("Synthetic OCR fixture (local image testing only)", disabled=status["ocr"] != "fixture")
    if st.button("Process document", type="primary", disabled=file is None):
        try:
            if file.name.lower().endswith((".png",".jpg",".jpeg")):
                result = request("POST","/api/v1/intelligence/images",
                    files={"file":(file.name,file.getvalue(),file.type)},data={"fixture_text":fixture})
            else:
                result = request("POST","/api/v1/intelligence/ingest",
                    files={"file":(file.name,file.getvalue(),file.type or "application/octet-stream")})
            st.success(f"Processed: {result.get('storage_status', result.get('status'))}")
            st.json({k:v for k,v in result.items() if k != "chunks"})
        except Exception as exc:
            st.error(str(exc))
with library:
    try:
        docs = request("GET", "/api/v1/documents", params={"limit":100})["documents"]
        st.dataframe(docs, use_container_width=True)
        if docs:
            options = {f"{d['filename']} · {d['document_id'][:12]}":d["document_id"] for d in docs}
            selected = st.selectbox("Inspect document", list(options))
            if st.button("Show chunks"):
                st.write(request("GET",f"/api/v1/documents/{options[selected]}/chunks"))
            if status["vector_store"] == "pinecone":
                agree = st.checkbox("I approve this indexing request and associated costs")
                if st.button("Index selected document", disabled=not agree):
                    st.json(request("POST","/api/v1/intelligence/index",json={"document_ids":[options[selected]]}))
    except Exception as exc:
        st.error(str(exc))

def query_panel(generate):
    suffix = "ask" if generate else "search"
    q = st.text_area("Question" if generate else "Search query", key=suffix)
    top_k = st.slider("Number of passages",1,10,5,key=f"top_{suffix}")
    method = st.selectbox("Retrieval",["hybrid","bm25","dense"],key=f"method_{suffix}")
    selected_ids = st.multiselect("Select documents", options=[d["document_id"] for d in docs],
        format_func=lambda did: next(f"{d['filename']} · {did[:8]}" for d in docs if d["document_id"] == did),
        key=f"docs_{suffix}")
    if st.button("Generate answer" if generate else "Retrieve passages",key=f"go_{suffix}",type="primary",
                 disabled=not q.strip() or not selected_ids):
        try:
            result = request("POST", f"/api/v1/intelligence/{suffix}",
                json={"query":q,"top_k":top_k,"method":method,"document_ids":selected_ids})
            if generate:
                st.subheader("Answer")
                st.write(result["answer"])
                st.caption(f"Generation: {result['generation']} · Citation check: {result.get('citation_check','N/A')}")
            if generate and result.get("grounded") is None:
                st.caption("Citation references validated; semantic entailment is not independently verified.")
            st.metric("Backend latency", f"{result['latency_ms']:.2f} ms")
            for i, hit in enumerate(result["hits"], 1):
                with st.expander(f"[{i}] {hit['filename']} · Page {hit['page'] or 'N/A'}"):
                    st.text(hit["text"])
                    st.caption(f"RRF: {hit['rrf_score']:.5f} | rerank: {hit['rerank_score']:.5f}")
        except Exception as exc:
            st.error(str(exc))
with search_tab:
    query_panel(False)
with ask_tab:
    query_panel(True)
