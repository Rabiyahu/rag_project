"""app/api/routes/auth.py — Auth endpoints: signup, login, refresh, logout."""
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import User, RefreshToken
from app.schemas.schemas import SignupRequest, LoginRequest, TokenResponse, RefreshRequest, UserResponse
from app.core.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_refresh_token
from app.core.dependencies import get_current_user
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/signup", response_model=UserResponse, status_code=201)
def signup(data: SignupRequest, db: Session = Depends(get_db)):
    try:
        if db.query(User).filter(User.email == data.email).first():
            raise HTTPException(400, "Email already registered.")
        if db.query(User).filter(User.username == data.username).first():
            raise HTTPException(400, "Username already taken.")
        user = User(
            email           = data.email,
            username        = data.username,
            full_name       = data.full_name,
            hashed_password = hash_password(data.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    try:
        user = db.query(User).filter(User.email == data.email).first()
        if not user or not verify_password(data.password, user.hashed_password or ""):
            raise HTTPException(401, "Invalid email or password.")
        if not user.is_active:
            raise HTTPException(403, "Account is disabled.")

        user.last_login = datetime.now(timezone.utc)
        access_token    = create_access_token({"sub": str(user.id), "email": user.email})
        refresh_token   = create_refresh_token({"sub": str(user.id)})

        db.add(RefreshToken(
            user_id     = user.id,
            token       = refresh_token,
            expires_at  = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            ip_address  = request.client.host if request.client else None,
            device_info = request.headers.get("user-agent", "")[:255],
        ))
        db.commit()
        return TokenResponse(access_token=access_token, refresh_token=refresh_token)
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.post("/refresh", response_model=TokenResponse)
def refresh(data: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload  = decode_refresh_token(data.refresh_token)
        if not payload:
            raise HTTPException(401, "Invalid refresh token.")
        db_token = db.query(RefreshToken).filter(RefreshToken.token == data.refresh_token).first()
        if not db_token:
            raise HTTPException(401, "Token not found.")
        user = db.query(User).filter(User.id == int(payload["sub"])).first()
        if not user:
            raise HTTPException(401, "User not found.")
        return TokenResponse(
            access_token  = create_access_token({"sub": str(user.id), "email": user.email}),
            refresh_token = data.refresh_token,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.post("/logout")
def logout(data: RefreshRequest, db: Session = Depends(get_db)):
    try:
        db.query(RefreshToken).filter(RefreshToken.token == data.refresh_token).delete()
        db.commit()
        return {"message": "Logged out."}
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.post("/logout-all")
def logout_all(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        db.query(RefreshToken).filter(RefreshToken.user_id == current_user.id).delete()
        db.commit()
        return {"message": "Logged out from all devices."}
    except Exception as e:
        db.rollback()
        raise HTTPException(500, str(e))
    finally:
        db.close()


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    return current_user