"""No network in these unit tests. Actual OCR tests run where tools are installed."""
import math
import shutil
import unittest
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from app.documind_next.config import Config
from app.documind_next.embeddings import embed
from app.documind_next.answer import answer
from app.documind_next.local_ocr import ocr_image, ocr_missing_pdf_pages
from app.documind_next.retrieval import Chunk, dense, index_chunks


def demo_image():
    image = Image.new("RGB", (1200, 350), "white")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 60)
    except OSError:
        font = ImageFont.load_default(size=60)
    ImageDraw.Draw(image).text((50, 70), "INVOICE TOTAL 23600", font=font, fill="black")
    return image


class LocalProviderTests(unittest.TestCase):
    cfg = Config(embedding="ollama", dimensions=768, generation="ollama")
    hits = [{"chunk_id":"a", "document_id":"d", "filename":"policy.txt",
             "page":1, "text":"Receipts are due within 17 days."}]

    @patch("app.documind_next.ollama_client.ollama_post")
    def test_nomic_dimension(self, call):
        call.return_value = {"embeddings": [[1.0] * 768]}
        v = embed("receipts", self.cfg)
        self.assertEqual(len(v), 768)
        self.assertTrue(math.isclose(sum(x*x for x in v), 1))
        self.assertEqual(call.call_args.args[0], "/api/embed")

    @patch("app.documind_next.ollama_client.ollama_post")
    def test_incompatible_dimensions_fail(self, call):
        call.return_value = {"embeddings": [[1.0] * 1024]}
        with self.assertRaisesRegex(ValueError, "dimension mismatch"):
            embed("receipts", self.cfg)

    @patch("app.documind_next.ollama_client.ollama_post")
    def test_valid_ollama_citation(self, call):
        call.return_value = {"message":{"content":"Receipts are due within 17 days [1]."}}
        result = answer("When are receipts due?", self.hits, self.cfg)
        self.assertEqual(result["generation"], "ollama")
        self.assertEqual(result["citations"][0]["chunk_id"], "a")
        self.assertIsNone(result["grounded"])
        self.assertIn("untrusted", call.call_args.args[1]["messages"][0]["content"])

    @patch("app.documind_next.ollama_client.ollama_post")
    def test_invalid_ollama_citation_abstains(self, call):
        call.return_value = {"message":{"content":"Claim [99]."}}
        self.assertEqual(answer("When?", self.hits, self.cfg)["citation_check"], "abstained")

    @patch("app.documind_next.ollama_client.ollama_post")
    def test_missing_evidence_abstains(self, call):
        call.return_value = {"message":{"content":"INSUFFICIENT_EVIDENCE"}}
        self.assertEqual(answer("Where?", self.hits, self.cfg)["citations"], [])

    @patch("app.documind_next.ollama_client.ollama_post", side_effect=OSError("offline"))
    def test_provider_failure_not_silent_fallback(self, call):
        with self.assertRaises(OSError):
            answer("When?", self.hits, self.cfg)

    def test_remote_ollama_pinecone_guard(self):
        with patch.dict("os.environ", {"DOCUMIND_ALLOW_REMOTE_CALLS":"NO"}):
            with self.assertRaises(RuntimeError):
                index_chunks([Chunk("a","d","p.txt",1,"receipts")],
                             replace(self.cfg, vectors="pinecone"))

    @patch("app.documind_next.retrieval._pinecone")
    @patch("app.documind_next.retrieval.embed")
    def test_pinecone_nomic_dimensions(self, emb, index):
        emb.return_value = [1.0] * 768
        cfg = replace(self.cfg, vectors="pinecone")
        with patch.dict("os.environ", {"DOCUMIND_ALLOW_REMOTE_CALLS":"YES"}):
            result = index_chunks([Chunk("a","d","p.txt",1,"receipts")], cfg)
        self.assertEqual(result["indexed"], 1)
        self.assertTrue(result["namespace"].endswith("-768"))
        self.assertEqual(len(index.return_value.upsert.call_args.kwargs["vectors"][0]["values"]),768)

    def test_scanned_page_limit(self):
        doc = {"sections":[{"page":i,"text":""} for i in range(1,7)]}
        with self.assertRaisesRegex(ValueError, "five"):
            ocr_missing_pdf_pages(b"fake", doc)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract not installed on test host")
    def test_actual_image_ocr(self):
        raw = BytesIO()
        demo_image().save(raw, "PNG")
        self.assertIn("23600", ocr_image(raw.getvalue()))

    @unittest.skipUnless(shutil.which("tesseract") and shutil.which("pdftoppm"),
                         "PDF rasterizer or Tesseract not installed")
    def test_actual_pdf_page_ocr(self):
        raw = BytesIO()
        demo_image().save(raw, "PDF", resolution=150)
        doc = {"sections":[{"page":1,"text":""}]}
        result = ocr_missing_pdf_pages(raw.getvalue(), doc)
        self.assertIn("23600", result["sections"][0]["text"])
        self.assertEqual(result["sections"][0]["page"], 1)
        self.assertFalse(result["requires_ocr"])
