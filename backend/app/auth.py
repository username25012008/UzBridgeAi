from datetime import datetime, timedelta, timezone
from uuid import uuid4
import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User, VALID_ROLES

security = HTTPBearer(auto_error=False)


def hash_password(value: str) -> str:
    return bcrypt.hashpw(value.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(value: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(value.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(hours=8),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def create_refresh_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "type": "refresh",
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + timedelta(days=7),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_token(token_str: str, expected_type: str | None = None) -> dict:
    try:
        payload = jwt.decode(token_str, settings.jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sessiya muddati tugagan")
    except Exception:
        raise HTTPException(status_code=401, detail="Sessiya yaroqsiz")
    if expected_type and payload.get("type") != expected_type:
        raise HTTPException(status_code=401, detail="Token turi noto‘g‘ri")
    return payload


def _load_active_user(user_id: str, db: Session) -> User:
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Foydalanuvchi faol emas")
    if user.role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail="Noto‘g‘ri foydalanuvchi roli")
    return user


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=401, detail="Avtorizatsiya talab qilinadi")
    payload = decode_token(creds.credentials, expected_type="access")
    return _load_active_user(payload["sub"], db)


def get_current_user_or_query_token(
    creds: HTTPAuthorizationCredentials | None = Depends(security),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> User:
    raw = creds.credentials if creds and creds.credentials else token
    if not raw:
        raise HTTPException(status_code=401, detail="Avtorizatsiya talab qilinadi")
    payload = decode_token(raw, expected_type="access")
    return _load_active_user(payload["sub"], db)


def allow(*roles: str):
    def guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Bu amal uchun ruxsat yo‘q")
        return user

    return guard


def allow_with_query_token(*roles: str):
    def guard(user: User = Depends(get_current_user_or_query_token)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Bu amal uchun ruxsat yo‘q")
        return user

    return guard
