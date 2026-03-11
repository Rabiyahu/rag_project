"""app/models/models.py — All database tables."""
import enum
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.database import Base


class AuthProvider(str, enum.Enum):
    local = "local"
    google = "google"
    github = "github"


class MessageRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"


class OCRStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    done = "done"
    failed = "failed"


class User(Base):
    __tablename__ = "users"
    id              = Column(Integer, primary_key=True, index=True)
    email           = Column(String(255), unique=True, nullable=False)
    username        = Column(String(100), unique=True, nullable=False)
    full_name       = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=True)
    auth_provider   = Column(Enum(AuthProvider), default=AuthProvider.local)
    is_active       = Column(Boolean, default=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    last_login      = Column(DateTime(timezone=True), nullable=True)
    refresh_tokens  = relationship("RefreshToken",    back_populates="user", cascade="all, delete")
    chat_sessions   = relationship("ChatSession",     back_populates="user", cascade="all, delete")
    patient_records = relationship("PatientRecord",   back_populates="uploader")
    documents       = relationship("PatientDocument", back_populates="uploader")


class RefreshToken(Base):
    """Stores refresh tokens with device info and IP — no revoke field, just delete on logout."""
    __tablename__ = "refresh_tokens"
    id          = Column(Integer, primary_key=True, index=True)
    user_id     = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    token       = Column(String(500), unique=True, nullable=False, index=True)
    expires_at  = Column(DateTime(timezone=True), nullable=False)
    ip_address  = Column(String(50),  nullable=True)
    device_info = Column(String(255), nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    user        = relationship("User", back_populates="refresh_tokens")


class PatientRecord(Base):
    __tablename__ = "patient_records"
    id              = Column(Integer, primary_key=True, index=True)
    patient_name    = Column(String(255), nullable=False, index=True)
    mrn             = Column(String(100), nullable=True)
    date_of_birth   = Column(String(50),  nullable=True)
    gender          = Column(String(20),  nullable=True)
    doctor          = Column(String(255), nullable=True)
    visit_date      = Column(String(100), nullable=True)
    raw_json        = Column(Text, nullable=False)
    source_filename = Column(String(255), nullable=True)
    uploaded_by     = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    updated_at      = Column(DateTime(timezone=True), onupdate=func.now())
    uploader        = relationship("User", back_populates="patient_records")
    documents       = relationship("PatientDocument", back_populates="patient", cascade="all, delete")


class PatientDocument(Base):
    __tablename__ = "patient_documents"
    id             = Column(Integer, primary_key=True, index=True)
    patient_id     = Column(Integer, ForeignKey("patient_records.id"), nullable=True)
    filename       = Column(String(255), nullable=False)
    file_size      = Column(Integer, nullable=True)
    ocr_status     = Column(Enum(OCRStatus), default=OCRStatus.pending)
    ocr_text       = Column(Text, nullable=True)
    extracted_json = Column(Text, nullable=True)
    uploaded_by    = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())
    patient        = relationship("PatientRecord", back_populates="documents")
    uploader       = relationship("User", back_populates="documents")


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String(100), nullable=False, index=True)
    title      = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user       = relationship("User",        back_populates="chat_sessions")
    messages   = relationship("ChatMessage", back_populates="session", cascade="all, delete")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id         = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False, index=True)
    role       = Column(Enum(MessageRole), nullable=False)
    content    = Column(Text, nullable=False)
    sources    = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    session    = relationship("ChatSession", back_populates="messages")
