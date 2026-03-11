"""app/core/config.py — All settings from .env, nothing hardcoded."""
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME:                    str = "Medical Chatbot"
    DEBUG:                       bool = False
    DATABASE_URL:                str
    REDIS_URL:                   str = "redis://localhost:6379/0"
    SECRET_KEY:                  str
    REFRESH_SECRET_KEY:          str
    ALGORITHM:                   str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS:   int = 7
    GROQ_API_KEY:                str
    GROQ_MODEL:                  str = "llama-3.3-70b-versatile"
    DOCS_DIR:                    str = "./docs"
    EMAIL_ADDRESS:               str = ""
    EMAIL_PASSWORD:              str = ""
    IMAP_HOST:                   str = "imap.gmail.com"
    IMAP_PORT:  int = 993   
    SMTP_HOST:                   str = "smtp.gmail.com"
    SMTP_PORT:                   int = 465

    class Config:
        env_file          = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
