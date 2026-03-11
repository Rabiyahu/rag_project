"""app/agents/indexer.py — Builds vector index from patient JSON files."""
import os
import json
from typing import List, Tuple
from app.core.config import settings
from app.agents.vector_db import vector_db, INDEX_FILE


def _to_str(val) -> str:
    if val is None:       return ""
    if isinstance(val, str):  return val
    if isinstance(val, dict): return " ".join(str(v) for v in val.values() if v)
    if isinstance(val, list): return ", ".join(_to_str(i) for i in val)
    return str(val)


def _lines(items: list) -> str:
    return "\n".join(f"- {_to_str(i)}" for i in items if i) if items else "None"


def json_to_chunks(name: str, data: dict) -> List[Tuple[str, str]]:
    """Convert patient JSON to labeled text chunks."""
    p      = data.get("patient", {}) or {}
    chunks = [
        ("info",    f"Patient: {name}\nDOB: {p.get('date_of_birth')} | Age: {p.get('age')} | Gender: {p.get('gender')}\nMRN: {p.get('medical_record_number')} | Visit: {p.get('visit_date')} | Doctor: {p.get('doctor')}"),
        ("allergy", f"Allergies for {name}:\n" + (_lines(data.get("allergies", [])) or "No Known Allergies")),
        ("diag",    f"Diagnoses for {name}:\n" + _lines(list({_to_str(d) for d in (data.get("diagnoses", []) or []) + (data.get("problem_list", []) or []) if d}))),
        ("plan",    f"Assessment & Plan for {name}:\n" + _lines(data.get("assessment_and_plan", []))),
        ("orders",  f"Orders for {name}:\n" + _lines(data.get("orders_placed", []))),
    ]

    meds      = data.get("medications", []) or []
    med_lines = [f"- {m.get('name','')} {m.get('dosage','')} {m.get('instructions','')}".strip() if isinstance(m, dict) else f"- {_to_str(m)}" for m in meds]
    chunks.append(("meds", f"Medications for {name}:\n" + ("\n".join(med_lines) or "None")))

    vitals = data.get("vitals", {}) or {}
    if isinstance(vitals, dict):
        chunks.append(("vitals", f"Vitals for {name}:\n" + "\n".join(f"- {k}: {v}" for k, v in vitals.items() if v)))

    for cat, vals in (data.get("lab_results", {}) or {}).items():
        if isinstance(vals, dict) and vals:
            chunks.append((f"labs_{cat}", f"{cat.replace('_',' ').title()} Labs for {name}:\n" + "\n".join(f"- {k.upper()}: {v}" for k, v in vals.items() if v)))

    hpi = _to_str(data.get("history_of_present_illness", ""))
    if hpi:
        chunks.append(("hpi", f"HPI ({name}):\n{hpi}"))

    return chunks


def build_index():
    """Load JSON from DOCS_DIR and build vector index on startup."""
    if os.path.exists(INDEX_FILE):
        vector_db.load(INDEX_FILE)
        print(f"Vector DB loaded: {len(vector_db.chunks)} chunks | {list({m['patient'] for m in vector_db.metadata})}")
        return

    docs_dir = settings.DOCS_DIR
    if not os.path.exists(docs_dir):
        print(f"DOCS_DIR not found: {docs_dir}")
        return

    loaded = 0
    for f in os.listdir(docs_dir):
        if not f.endswith(".json"):
            continue
        try:
            with open(os.path.join(docs_dir, f), "r", encoding="utf-8") as fp:
                data = json.load(fp)
            name = data.get("patient", {}).get("name", f)
            for section, text in json_to_chunks(name, data):
                vector_db.add(text, {"patient": name, "section": section})
            loaded += 1
        except Exception as e:
            print(f"Skipped {f}: {e}")

    if loaded:
        vector_db.save(INDEX_FILE)
        print(f"Index built: {len(vector_db.chunks)} chunks from {loaded} patients")
    else:
        print("No JSON files found. Upload PDFs via /documents/upload")
