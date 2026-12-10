from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import time
from typing import Any
import bcrypt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User

settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)


class AppError(Exception):
    """Application domain error formatted uniformly by the global exception handler."""

    def __init__(self, code: str, message: str, status_code: int = 400):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# In-memory sliding window rate limiter for auth endpoints
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def rate_limit_auth(request: Request, limit: int = 30, window_seconds: int = 60) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{client_ip}:{request.url.path}"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[key]
    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        raise AppError("RATE_LIMITED", "Too many auth requests. Please wait a moment and try again.", 429)
    bucket.append(now)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_token(user: User, token_type: str = "access") -> str:
    now = datetime.now(timezone.utc)
    delta = (
        timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
        if token_type == "access"
        else timedelta(days=settings.REFRESH_TOKEN_DAYS)
    )
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + delta).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if payload.get("type") != expected_type:
            raise AppError("INVALID_TOKEN", f"Expected {expected_type} token.", status.HTTP_401_UNAUTHORIZED)
        return payload
    except jwt.ExpiredSignatureError:
        raise AppError("TOKEN_EXPIRED", "Your session has expired. Please sign in again.", status.HTTP_401_UNAUTHORIZED)
    except jwt.PyJWTError:
        raise AppError("INVALID_TOKEN", "Invalid authentication token.", status.HTTP_401_UNAUTHORIZED)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError("UNAUTHORIZED", "Authentication required.", status.HTTP_401_UNAUTHORIZED)
    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = int(payload["sub"])
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AppError("UNAUTHORIZED", "User account is inactive or not found.", status.HTTP_401_UNAUTHORIZED)
    return user


def require_roles(*roles: str):
    """FastAPI dependency enforcing one of the allowed RBAC roles."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role in {list(roles)}.",
            )
        return current_user

    return _checker
