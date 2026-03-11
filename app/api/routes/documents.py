"""app/api/routes/documents.py — Upload PDFs, OCR, extract JSON, save to DB."""
import json
import os
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import User, PatientRecord, PatientDocument, OCRStatus
from app.core.dependencies import get_current_user
from app.services.ocr_service import pdf_to_text, text_to_json
from app.agents.indexer import json_to_chunks
from app.agents.vector_db import vector_db, INDEX_FILE

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload")
async def upload(file: UploadFile = File(...), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Upload PDF -> OCR -> LLM extraction -> save to PostgreSQL -> update vector index."""
    if not file.filename.endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted.")

    try:
        pdf_bytes = await file.read()
        doc       = PatientDocument(filename=file.filename, file_size=len(pdf_bytes), ocr_status=OCRStatus.processing, uploaded_by=current_user.id)
        db.add(doc)
        db.commit()
        db.refresh(doc)

        raw_text       = pdf_to_text(pdf_bytes)
        doc.ocr_text   = raw_text
        doc.ocr_status = OCRStatus.done
        db.commit()

        if not raw_text.strip():
            raise HTTPException(422, "Could not extract text from PDF.")

        extracted          = text_to_json(raw_text)
        doc.extracted_json = json.dumps(extracted)
        db.commit()

        p    = extracted.get("patient", {}) or {}
        name = p.get("name") or file.filename.replace(".pdf", "")

        record = db.query(PatientRecord).filter(PatientRecord.patient_name == name).first()
        if record:
            record.raw_json = json.dumps(extracted)
            record.doctor   = p.get("doctor")
        else:
            record = PatientRecord(patient_name=name, mrn=p.get("medical_record_number"), date_of_birth=p.get("date_of_birth"), gender=p.get("gender"), doctor=p.get("doctor"), visit_date=p.get("visit_date"), raw_json=json.dumps(extracted), source_filename=file.filename, uploaded_by=current_user.id)
            db.add(record)

        db.commit()
        db.refresh(record)
        doc.patient_id = record.id
        db.commit()

        if os.path.exists(INDEX_FILE):
            os.remove(INDEX_FILE)
        for section, text in json_to_chunks(name, extracted):
            vector_db.add(text, {"patient": name, "section": section})
        vector_db.save(INDEX_FILE)

        return {"message": "PDF processed and saved.", "patient_name": name, "patient_id": record.id, "mrn": p.get("medical_record_number"), "fields": list(extracted.keys())}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))


@router.get("/patients")
def list_patients(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        records = db.query(PatientRecord).order_by(PatientRecord.created_at.desc()).all()
        return {"patients": [{"id": r.id, "name": r.patient_name, "mrn": r.mrn, "doctor": r.doctor, "visit_date": r.visit_date, "file": r.source_filename} for r in records], "total": len(records)}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/patient/{patient_id}")
def get_patient(patient_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        r = db.query(PatientRecord).filter(PatientRecord.id == patient_id).first()
        if not r:
            raise HTTPException(404, "Patient not found.")
        return {"id": r.id, "patient_name": r.patient_name, "mrn": r.mrn, "data": json.loads(r.raw_json)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))
