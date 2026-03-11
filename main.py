"""main.py — FastAPI entry point. Run: uvicorn main:app --reload"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.database import engine
from app.models.models import Base
from app.api.routes import auth, chat, documents, email
from app.agents.indexer import build_index


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"\nStarting {settings.APP_NAME}")
    print(f"  DB    : {settings.DATABASE_URL.split('@')[-1]}")
    print(f"  Redis : {settings.REDIS_URL}")
    print(f"  Model : {settings.GROQ_MODEL}")

    Base.metadata.create_all(bind=engine)
    print("Database tables ready")

    build_index()

    yield

    print("Shutting down")


app = FastAPI(
    title       = settings.APP_NAME,
    description = "Medical RAG Chatbot — PDF Upload, LangChain Agent, Email Auto-Reply",
    version     = "3.0.0",
    lifespan    = lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(email.router)


@app.get("/", tags=["Health"])
def root():
    return {"app": settings.APP_NAME, "version": "3.0.0", "docs": "/docs"}