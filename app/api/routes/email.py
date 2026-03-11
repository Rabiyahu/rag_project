"""app/api/routes/email.py — Email agent endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from app.schemas.schemas import EmailRequest
from app.core.dependencies import get_current_user
from app.models.models import User
from app.agents.email_agent import analyze_email, fetch_and_analyze, send_email

router = APIRouter(prefix="/email", tags=["Email Agent"])


@router.post("/analyze")
def analyze(data: EmailRequest, current_user: User = Depends(get_current_user)):
    """
    Analyze an email AND search patient records for a real answer.

    What this does:
    1. Classifies email (type, priority, patient name)
    2. Searches patient medical records for the actual answer
    3. Returns classification + real answer + ready-to-send reply

    Example body:
    - subject: 'patient query'
    - body: 'What medications is Ahmed Ziaeian taking?'
    - sender: 'doctor@hospital.com'
    """
    try:
        result = analyze_email(
            subject = data.subject,
            body    = data.body,
            sender  = data.sender,
        )
        return result
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/inbox")
def inbox(current_user: User = Depends(get_current_user)):
    """
    Fetch unread emails from Gmail inbox via IMAP and analyze each one.
    Requires EMAIL_ADDRESS and EMAIL_PASSWORD set in .env
    """
    try:
        return {"emails": fetch_and_analyze(max_emails=5)}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/send")
def send(
    to:      str,
    subject: str,
    body:    str,
    current_user: User = Depends(get_current_user),
):
    """Send an email reply via SMTP."""
    try:
        return send_email(to=to, subject=subject, body=body)
    except Exception as e:
        raise HTTPException(500, str(e))