"""
Security, Password Hashing, JWT Authentication & API Key Masking
"""

import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from marketmind.core.config import settings

import bcrypt

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8")[:72], hashed_password.encode("utf-8"))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")
    return encoded_jwt


class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None
    permissions: list[str] = []


def decode_access_token(token: str) -> Optional[TokenData]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        username: str = payload.get("sub")
        role: str = payload.get("role", "viewer")
        permissions: list[str] = payload.get("permissions", [])
        if username is None:
            return None
        return TokenData(username=username, role=role, permissions=permissions)
    except JWTError:
        return None


def mask_secret(secret: Optional[str]) -> str:
    """Safely mask API keys/passwords for logs or API responses."""
    if not secret:
        return "<NOT_SET>"
    if len(secret) <= 6:
        return "***"
    return f"{secret[:3]}...{secret[-3:]}"
