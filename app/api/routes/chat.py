"""app/api/routes/chat.py — Chat endpoints. Saves to PostgreSQL + Redis checkpointer."""
import json
import redis as redis_lib
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import User, ChatSession, ChatMessage, MessageRole
from app.schemas.schemas import ChatRequest, ChatResponse, HistoryResponse, MessageOut
from app.core.dependencies import get_current_user
from app.core.config import settings
from app.agents.rag_agent import run_agent
from app.agents.vector_db import vector_db

router = APIRouter(prefix="/chat", tags=["Chat"])


def _get_or_create_session(db: Session, user_id: int, session_id: str) -> ChatSession:
    session = db.query(ChatSession).filter(
        ChatSession.user_id    == user_id,
        ChatSession.session_id == session_id,
    ).first()
    if not session:
        session = ChatSession(user_id=user_id, session_id=session_id, title=f"Session: {session_id}")
        db.add(session)
        db.commit()
        db.refresh(session)
    return session


@router.post("/ask", response_model=ChatResponse)
def ask(body: ChatRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        if not vector_db.chunks:
            raise HTTPException(503, "Medical records not indexed. Upload PDFs first.")

        redis_session_id = f"user:{current_user.id}:session:{body.session_id}"
        answer, sources  = run_agent(body.message, redis_session_id)

        session = _get_or_create_session(db, current_user.id, body.session_id)
        db.add(ChatMessage(session_id=session.id, role=MessageRole.user,      content=body.message))
        db.add(ChatMessage(session_id=session.id, role=MessageRole.assistant, content=answer, sources=json.dumps(sources)))
        db.commit()

        count = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).count()
        return ChatResponse(answer=answer, session_id=body.session_id, sources=sources, message_count=count)
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.get("/history", response_model=HistoryResponse)
def history(session_id: str = "default", current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        session = db.query(ChatSession).filter(
            ChatSession.user_id    == current_user.id,
            ChatSession.session_id == session_id,
        ).first()
        if not session:
            return HistoryResponse(session_id=session_id, messages=[], total=0)
        messages = db.query(ChatMessage).filter(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at).all()
        return HistoryResponse(session_id=session_id, messages=[MessageOut.model_validate(m) for m in messages], total=len(messages))
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.get("/sessions")
def sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        all_sessions = db.query(ChatSession).filter(
            ChatSession.user_id == current_user.id
        ).order_by(ChatSession.created_at.desc()).all()
        return {
            "sessions": [
                {
                    "session_id":    s.session_id,
                    "title":         s.title,
                    "message_count": db.query(ChatMessage).filter(ChatMessage.session_id == s.id).count(),
                    "created_at":    s.created_at,
                }
                for s in all_sessions
            ],
            "total": len(all_sessions),
        }
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.delete("/history")
def clear(session_id: str = "default", current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        session = db.query(ChatSession).filter(
            ChatSession.user_id    == current_user.id,
            ChatSession.session_id == session_id,
        ).first()
        if session:
            db.query(ChatMessage).filter(ChatMessage.session_id == session.id).delete()
            db.commit()
        try:
            r = redis_lib.from_url(settings.REDIS_URL)
            r.delete(f"user:{current_user.id}:session:{session_id}")
        except Exception:
            pass
        return {"message": f"Session {session_id} cleared."}
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.get("/status")
def status():
    patients = list({m["patient"] for m in vector_db.metadata}) if vector_db.metadata else []
    redis_ok = False
    try:
        redis_lib.from_url(settings.REDIS_URL).ping()
        redis_ok = True
    except Exception:
        pass
    return {
        "vector_db": {"chunks": len(vector_db.chunks), "patients": patients},
        "redis":     redis_ok,
        "llm":       settings.GROQ_MODEL,
    }