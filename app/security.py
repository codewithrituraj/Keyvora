"""Security helpers: Argon2 password hashing, CSRF protection, rate limiting, and session user."""

from collections import defaultdict, deque
import hmac
import secrets
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RateLimitBucket, User

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    if not password_hash:
        return False
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def get_or_create_csrf_token(request: Request) -> str:
    """Return the session-bound CSRF token, creating one if absent."""
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def verify_csrf_token(request: Request, submitted_token: str) -> None:
    """Validate submitted CSRF token against the session token."""
    session_token = request.session.get("csrf_token")
    if not session_token or not submitted_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token. Please refresh and try again.",
        )
    if not hmac.compare_digest(str(session_token), str(submitted_token)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token. Please refresh and try again.",
        )


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding window rate limiter for auth endpoints."""

    def __init__(self, max_requests: int = 12, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, request: Request, scope: str, db: Session | None = None) -> None:
        """Raise 429 if client IP exceeds allowed requests in the window (DB-backed when available)."""
        forwarded = request.headers.get("x-forwarded-for", "")
        ip = forwarded.split(",")[0].strip() if forwarded else (
            request.client.host if request.client else "unknown"
        )
        key = f"{scope}:{ip}"[:128]
        now = time.time()

        if db is not None:
            try:
                bucket = (
                    db.query(RateLimitBucket)
                    .filter(RateLimitBucket.bucket_key == key)
                    .first()
                )
                if bucket is None or (now - bucket.window_start) >= self.window_seconds:
                    if bucket is None:
                        db.add(RateLimitBucket(bucket_key=key, window_start=now, count=1))
                    else:
                        bucket.window_start = now
                        bucket.count = 1
                    db.commit()
                    return
                if bucket.count >= self.max_requests:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Too many attempts. Please wait a minute and try again.",
                    )
                bucket.count += 1
                db.commit()
                return
            except HTTPException:
                raise
            except Exception:
                db.rollback()

        bucket_q = self._hits[key]
        cutoff = now - self.window_seconds
        while bucket_q and bucket_q[0] < cutoff:
            bucket_q.popleft()
        if len(bucket_q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please wait a minute and try again.",
            )
        bucket_q.append(now)

    def reset(self, db: Session | None = None) -> None:
        """Clear rate limit buckets (used in tests)."""
        self._hits.clear()
        if db is not None:
            db.query(RateLimitBucket).delete()
            db.commit()


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=60)


def get_current_user(
    request: Request,
    db: Session | None = Depends(get_db),
) -> User | None:
    """Return the authenticated User from the signed session cookie, or None."""
    if db is None:
        return None
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == int(user_id)).first()
