"""Authentication routes: Google OAuth 2.0 / OIDC, username+password, logout, and guest merge."""

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import (
    EmailUpdatePayload,
    GuestMergePayload,
    LoginPayload,
    Result,
    SignupPayload,
    User,
    XPProfile,
)
from app.rpg import merge_key_stats_for_user, record_user_result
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
    auth_rate_limiter.check(request, "signup")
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
    auth_rate_limiter.check(request, "login")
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
