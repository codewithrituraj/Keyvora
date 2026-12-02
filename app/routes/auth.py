"""Authentication routes: Google OAuth 2.0 / OIDC, username+password, logout, and guest merge."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import hashlib
import secrets
import smtplib

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    EmailUpdatePayload,
    ForgotPasswordPayload,
    GuestMergePayload,
    LoginPayload,
    PasswordResetToken,
    ResetPasswordPayload,
    Result,
    SignupPayload,
    User,
    XPProfile,
)
from app.rpg import (
    merge_key_stats_for_user,
    record_survival_score,
    record_user_result,
    validate_survival_payload,
)
from app.security import (
    auth_rate_limiter,
    get_current_user,
    get_or_create_csrf_token,
    hash_password,
    verify_csrf_token,
    verify_password,
)

router = APIRouter(tags=["auth"])

oauth = OAuth()
if settings.google_oauth_enabled:
    oauth.register(
        name="google",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )


def _ensure_db(db: Session | None) -> Session:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is disabled; only guest mode is available.",
        )
    return db


def _resolved_base_url(request: Request) -> str:
    """Resolve external base URL respecting X-Forwarded-Proto behind reverse proxies."""
    if settings.base_url and settings.keyvora_env == "production":
        return settings.base_url.rstrip("/")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", ""))
    if host:
        return f"{proto}://{host}".rstrip("/")
    return settings.base_url.rstrip("/")


@router.get("/api/me")
def get_me(
    request: Request,
    user: User | None = Depends(get_current_user),
) -> dict:
    """Return current session user info, CSRF token, and Google OAuth availability."""
    csrf_token = get_or_create_csrf_token(request)
    if user is None:
        return {
            "authenticated": False,
            "user": None,
            "csrf_token": csrf_token,
            "google_oauth_enabled": settings.google_oauth_enabled,
        }
    return {
        "authenticated": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
            "has_google": bool(user.google_sub),
        },
        "csrf_token": csrf_token,
        "google_oauth_enabled": settings.google_oauth_enabled,
    }


@router.post("/auth/signup", status_code=201)
def signup(
    payload: SignupPayload,
    request: Request,
    db: Session | None = Depends(get_db),
) -> dict:
    """Create an account with username + password only."""
    auth_rate_limiter.check(request, "signup", db)
    verify_csrf_token(request, payload.csrf_token)
    session_db = _ensure_db(db)

    clean_username = payload.username.strip()
    existing = (
        session_db.query(User)
        .filter(User.username.ilike(clean_username))
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken. Please choose another.",
        )

    user = User(
        username=clean_username,
        password_hash=hash_password(payload.password),
        display_name=clean_username,
    )
    session_db.add(user)
    session_db.flush()
    session_db.add(XPProfile(user_id=user.id, xp=0, level=1, streak=0))
    session_db.commit()
    session_db.refresh(user)

    request.session["user_id"] = user.id
    return {
        "authenticated": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
        },
    }


@router.post("/auth/login")
def login(
    payload: LoginPayload,
    request: Request,
    db: Session | None = Depends(get_db),
) -> dict:
    """Authenticate with username + password."""
    auth_rate_limiter.check(request, "login", db)
    verify_csrf_token(request, payload.csrf_token)
    session_db = _ensure_db(db)

    clean_username = payload.username.strip()
    user = (
        session_db.query(User)
        .filter(User.username.ilike(clean_username))
        .first()
    )
    if user is None or not user.password_hash or not verify_password(
        payload.password, user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
        )

    request.session["user_id"] = user.id
    return {
        "authenticated": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
        },
    }


@router.post("/auth/logout")
def logout(request: Request) -> dict:
    """Clear the authenticated user session."""
    request.session.pop("user_id", None)
    return {"authenticated": False}


@router.get("/auth/google/login")
async def google_login(request: Request):
    """Redirect to Google OAuth consent screen, or gracefully back home if unconfigured."""
    if not settings.google_oauth_enabled or not hasattr(oauth, "google"):
        return RedirectResponse(url="/?auth_error=google_not_configured", status_code=302)
    redirect_uri = f"{_resolved_base_url(request)}/auth/google/callback"
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/auth/google/callback")
async def google_callback(
    request: Request,
    db: Session | None = Depends(get_db),
):
    """Exchange Google authorization code, find or create user, and start session."""
    if not settings.google_oauth_enabled or not hasattr(oauth, "google"):
        return RedirectResponse(url="/?auth_error=google_not_configured", status_code=302)

    session_db = _ensure_db(db)
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception:
        return RedirectResponse(url="/?auth_error=google_failed", status_code=302)

    userinfo = token.get("userinfo")
    if not userinfo:
        try:
            userinfo = await oauth.google.userinfo(token=token)
        except Exception:
            userinfo = None

    if not userinfo or not userinfo.get("sub"):
        return RedirectResponse(url="/?auth_error=google_failed", status_code=302)

    sub = str(userinfo["sub"])
    email = userinfo.get("email")
    name = userinfo.get("name") or (email.split("@")[0] if email else "Keyvora Typist")

    user = session_db.query(User).filter(User.google_sub == sub).first()
    if user is None and email:
        user = session_db.query(User).filter(User.email == email).first()
        if user is not None:
            user.google_sub = sub

    if user is None:
        user = User(
            google_sub=sub,
            email=email,
            display_name=str(name)[:80],
        )
        session_db.add(user)
        session_db.flush()
        session_db.add(XPProfile(user_id=user.id, xp=0, level=1, streak=0))

    session_db.commit()
    session_db.refresh(user)
    request.session["user_id"] = user.id
    return RedirectResponse(url="/?just_signed_in=1", status_code=302)


@router.post("/api/auth/merge-guest")
def merge_guest_progress(
    payload: GuestMergePayload,
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Merge local guest results, key stats, XP, streak, and badges into the user's account."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in required to merge guest progress.",
        )
    session_db = _ensure_db(db)

    merged_count = 0
    sorted_results = sorted(
        payload.results,
        key=lambda r: r.created_at or "",
    )
    for item in sorted_results:
        # Skip duplicate check inside record_user_result if client_test_id matches
        existing = (
            session_db.query(Result)
            .filter_by(user_id=user.id, client_test_id=item.client_test_id)
            .first()
            if item.client_test_id
            else None
        )
        if existing is not None:
            continue
        record_user_result(session_db, user.id, item)
        merged_count += 1

    if payload.key_stats and merged_count == 0:
        merge_key_stats_for_user(session_db, user.id, payload.key_stats)
        session_db.commit()

    for s_item in payload.survival_scores:
        if validate_survival_payload(s_item) is not None:
            continue
        _, xp_g, _, _, _, _ = record_survival_score(session_db, user.id, s_item)
        if xp_g > 0 or not s_item.client_score_id:
            merged_count += 1

    profile = session_db.query(XPProfile).filter(XPProfile.user_id == user.id).first()
    return {
        "merged_count": merged_count,
        "xp": profile.xp if profile else 0,
        "player_level": profile.level if profile else 1,
        "streak": profile.streak if profile else 0,
        "message": "Your guest progress was saved to your account.",
    }


@router.post("/api/profile/email")
def update_recovery_email(
    payload: EmailUpdatePayload,
    request: Request,
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Allow logged-in users to add or update an optional recovery email."""
    verify_csrf_token(request, payload.csrf_token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in first.",
        )
    session_db = _ensure_db(db)
    user.email = payload.email
    session_db.commit()
    return {"email": user.email, "saved": True}


def _send_reset_email(to_email: str, reset_url: str) -> bool:
    """Send password reset email via SMTP when configured; returns True if sent."""
    if not settings.smtp_host:
        return False
    msg = EmailMessage()
    msg["Subject"] = "Reset your Keyvora password"
    msg["From"] = settings.smtp_from or settings.smtp_user or "noreply@keyvora.app"
    msg["To"] = to_email
    msg.set_content(
        f"Click the link below to reset your Keyvora password (expires in 15 minutes):\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email."
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.starttls()
        if settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)
    return True


@router.post("/auth/forgot-password")
def forgot_password(
    payload: ForgotPasswordPayload,
    request: Request,
    db: Session | None = Depends(get_db),
) -> dict:
    """Generate a single-use password reset token and email it if SMTP is configured."""
    auth_rate_limiter.check(request, "forgot", db)
    verify_csrf_token(request, payload.csrf_token)
    session_db = _ensure_db(db)

    ident = payload.identifier.strip()
    user = (
        session_db.query(User)
        .filter((User.username.ilike(ident)) | (User.email == ident.lower()))
        .first()
    )
    if user is not None and user.email:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        session_db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
                used=0,
            )
        )
        session_db.commit()
        reset_url = f"{_resolved_base_url(request)}/?reset_token={raw_token}"
        try:
            _send_reset_email(user.email, reset_url)
        except Exception:
            pass

    return {
        "ok": True,
        "message": "If an account with a recovery email exists, a reset link has been sent.",
    }


@router.post("/auth/reset-password")
def reset_password(
    payload: ResetPasswordPayload,
    request: Request,
    db: Session | None = Depends(get_db),
) -> dict:
    """Verify a password reset token and update the user's password."""
    auth_rate_limiter.check(request, "reset", db)
    verify_csrf_token(request, payload.csrf_token)
    session_db = _ensure_db(db)

    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    record = (
        session_db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used == 0,
        )
        .first()
    )
    now = datetime.now(timezone.utc)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset link.",
        )

    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link has expired.",
        )

    user = session_db.query(User).filter(User.id == record.user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found.",
        )

    user.password_hash = hash_password(payload.new_password)
    record.used = 1
    session_db.commit()
    request.session["user_id"] = user.id
    return {"ok": True, "message": "Password updated and signed in."}
