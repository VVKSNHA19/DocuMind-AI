"""Bounded offline English OCR; no cloud calls or shell interpolation."""
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_MISSING_PAGES = 5
ENGINE_VERSION = "tesseract-eng-v1"


def _run(args, *, data=None, timeout=60):
    executable = shutil.which(args[0])
    if not executable:
        raise RuntimeError(f"{args[0]} executable missing; use the OCR Docker image")
    try:
        return subprocess.run([executable, *args[1:]], input=data,
                              capture_output=True, check=True, timeout=timeout).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{args[0]} failed or timed out") from exc


def ocr_image(data):
    if not data:
        raise ValueError("Empty image")
    return _run(["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"],
                data=data).decode("utf-8", errors="replace").strip()


def ocr_missing_pdf_pages(data, doc):
    """OCR only pages without extractable text; retain their original page numbers."""
    missing = [p for p in doc["sections"] if not p["text"].strip()]
    if not missing:
        return doc
    if len(missing) > MAX_MISSING_PAGES:
        raise ValueError("Local OCR supports up to five scanned pages per upload; split the PDF")
    updated = dict(doc)
    updated["sections"] = [dict(section) for section in doc["sections"]]
    with TemporaryDirectory(prefix="documind-ocr-") as tmp:
        file = Path(tmp) / "input.pdf"
        file.write_bytes(data)
        for section in updated["sections"]:
            if section["text"].strip():
                continue
            page = str(section["page"])
            prefix = Path(tmp) / "page"
            _run(["pdftoppm", "-f", page, "-l", page, "-scale-to", "2200",
                  "-singlefile", "-png", str(file), str(prefix)])
            section["text"] = ocr_image(prefix.with_suffix(".png").read_bytes())
            prefix.with_suffix(".png").unlink()
    text = "\n\n".join(p["text"] for p in updated["sections"] if p["text"])
    if not text.strip():
        raise ValueError("Local OCR found no readable text")
    updated.update(text=text, word_count=len(text.split()), character_count=len(text),
                   requires_ocr=any(not p["text"].strip() for p in updated["sections"]))
    return updated
