"""
app/agents/email_agent.py
Analyzes email, searches patient records, sends reply automatically.
"""
import imaplib
import smtplib
import email as email_lib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, List

from app.core.config import settings
from app.agents.prompts import EMAIL_PROMPT
from app.agents.rag_agent import get_llm, run_agent

_email_chain = EMAIL_PROMPT | get_llm()

# Track already-processed email IDs in memory
_processed_ids = set()


def _get_sender_email(raw_from: str) -> str:
    """Extract clean email address from From header."""
    if "<" in raw_from and ">" in raw_from:
        return raw_from.split("<")[1].split(">")[0].strip()
    return raw_from.strip()


def _get_body(msg) -> str:
    """Extract plain text body from email message."""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                return part.get_payload(decode=True).decode(errors="ignore")
    return msg.get_payload(decode=True).decode(errors="ignore")


def analyze_email(subject: str, body: str, sender: Optional[str] = "") -> dict:
    """
    Step 1 — classify the email
    Step 2 — search patient records for real answer
    Step 3 — auto send reply to sender
    """
    # Classify email
    try:
        classification = _email_chain.invoke({
            "sender":  sender or "Unknown",
            "subject": subject,
            "body":    body,
        })
        classification_text = classification.content
    except Exception as e:
        classification_text = f"Classification failed: {str(e)}"

    # Search patient records
    question = f"{subject}. {body}".strip()
    try:
        rag_answer, sources = run_agent(question, session_id="email-agent")
    except Exception as e:
        rag_answer = f"Could not search records: {str(e)}"
        sources    = []

    suggested_reply = (
        f"Dear Sender,\n\n{rag_answer}\n\nBest regards,\nMedical Records Team"
    )

    # Auto send reply to sender if email provided
    if sender:
        sender_email = _get_sender_email(sender)
        send_email(
            to      = sender_email,
            subject = f"Re: {subject}",
            body    = suggested_reply,
        )

    return {
        "status":              "success",
        "classification":      classification_text,
        "answer_from_records": rag_answer,
        "sources":             sources,
        "suggested_reply":     suggested_reply,
    }


def send_email(to: str, subject: str, body: str) -> dict:
    """Send email reply via SMTP."""
    try:
        msg            = MIMEMultipart()
        msg["From"]    = settings.EMAIL_ADDRESS
        msg["To"]      = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.login(settings.EMAIL_ADDRESS, settings.EMAIL_PASSWORD)
            server.sendmail(settings.EMAIL_ADDRESS, to, msg.as_string())

        print(f"Email sent to: {to}")
        return {"status": "sent", "to": to}
    except Exception as e:
        print(f"Email send failed: {str(e)}")
        return {"status": "failed", "error": str(e)}


def fetch_and_analyze(max_emails: int = 5) -> List[dict]:
    """Fetch unread emails from IMAP inbox and analyze each one."""
    try:
        conn = imaplib.IMAP4_SSL(settings.IMAP_HOST)
        conn.login(settings.EMAIL_ADDRESS, settings.EMAIL_PASSWORD)
        conn.select("inbox")

        _, data = conn.search(None, "UNSEEN")
        ids     = data[0].split()[-max_emails:]
        results = []

        for eid in ids:
            try:
                _, msg_data = conn.fetch(eid, "(RFC822)")
                msg         = email_lib.message_from_bytes(msg_data[0][1])
                result      = analyze_email(
                    subject = msg.get("Subject", ""),
                    body    = _get_body(msg),
                    sender  = msg.get("From", ""),
                )
                results.append({
                    "from":                msg.get("From"),
                    "subject":             msg.get("Subject"),
                    "classification":      result["classification"],
                    "answer_from_records": result["answer_from_records"],
                    "sources":             result["sources"],
                    "suggested_reply":     result["suggested_reply"],
                })
            except Exception as e:
                results.append({"error": str(e)})

        conn.logout()
        return results

    except Exception as e:
        return [{"error": f"IMAP connection failed: {str(e)}"}]