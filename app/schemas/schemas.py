"""
app/schemas/schemas.py
======================
Pydantic schemas — validates what goes IN and OUT of the API.
Completely separate from DB models.
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr


# ── Auth ───────────────────────────────────────────────────────

class SignupRequest(BaseModel):
    email:     EmailStr
    username:  str
    full_name: Optional[str] = None
    password:  str

class LoginRequest(BaseModel):
    email:    EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token:  str
    refresh_token: str
    token_type:    str = "bearer"

class RefreshRequest(BaseModel):
    refresh_token: str

class UserResponse(BaseModel):
    id:         int
    email:      str
    username:   str
    full_name:  Optional[str]
    is_active:  bool
    created_at: datetime

    class Config:
        from_attributes = True


# ── Chat ───────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message:    str
    session_id: Optional[str] = "default"

class ChatResponse(BaseModel):
    answer:        str
    session_id:    str
    sources:       List[str] = []
    message_count: int

class MessageOut(BaseModel):
    id:         int
    role:       str
    content:    str
    sources:    Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class HistoryResponse(BaseModel):
    session_id: str
    messages:   List[MessageOut]
    total:      int


class EmailAnalysisResponse(BaseModel):
    status:               str
    classification:       str
    answer_from_records:  str
    sources:              List[str] = []
    suggested_reply:      str

    
class EmailRequest(BaseModel):
    subject: str
    body:    str
    sender:  Optional[str] = ""