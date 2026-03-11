"""app/services/ocr_service.py — PDF OCR + LLM JSON extraction."""
import os
import uuid
import json
import platform
import subprocess

import groq
import pypdfium2
import pytesseract

from app.core.config import settings
from app.agents.prompts import EXTRACTION_PROMPT


def _set_tesseract():
    if platform.system() == "Windows":
        path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
    else:
        try:
            r = subprocess.run(["which", "tesseract"], capture_output=True, text=True)
            if r.stdout.strip():
                pytesseract.pytesseract.tesseract_cmd = r.stdout.strip()
        except Exception:
            pass


def pdf_to_text(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes using OCR."""
    _set_tesseract()
    temp = f"tmp_{uuid.uuid4().hex}.pdf"
    doc  = None

    with open(temp, "wb") as f:
        f.write(pdf_bytes)

    try:
        doc  = pypdfium2.PdfDocument(temp)
        text = ""
        for i, page in enumerate(doc):
            img      = page.render(scale=2).to_pil()
            page_txt = pytesseract.image_to_string(img, lang="eng")
            if page_txt.strip():
                text += f"\n--- PAGE {i+1} ---\n{page_txt.strip()}"
        return text
    finally:
        if doc:
            doc.close()
        try:
            if os.path.exists(temp):
                os.remove(temp)
        except Exception:
            pass


def text_to_json(raw_text: str) -> dict:
    """Send OCR text to Groq LLM and return structured JSON."""
    client   = groq.Groq(api_key=settings.GROQ_API_KEY)
    response = client.chat.completions.create(
        model       = settings.GROQ_MODEL,
        max_tokens  = 4096,
        temperature = 0,
        messages    = [
            {"role": "system", "content": "Return valid JSON only. No markdown."},
            {"role": "user",   "content": EXTRACTION_PROMPT.format(text=raw_text)},
        ]
    )

    raw = response.choices[0].message.content.strip()
    if "```json" in raw:
        raw = raw.split("```json")[1].split("```")[0].strip()
    elif "```" in raw:
        raw = raw.split("```")[1].split("```")[0].strip()

    return json.loads(raw)
