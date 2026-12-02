"""Routes for creating, downloading, and publicly verifying typing certificates."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.certificates import (
    generate_verification_id,
    render_certificate_png,
    verify_verification_id_signature,
)
from app.config import settings
from app.database import get_db
from app.models import Certificate, CertificateCreate, Result, User, UserBadge
from app.routes.pages import templates
from app.security import auth_rate_limiter, get_current_user
from app.seo import INTERNAL_LINKS, PageSEO

router = APIRouter(tags=["certificates"])


def _base_url(request: Request) -> str:
    if settings.keyvora_env == "production" and settings.base_url:
        return settings.base_url.rstrip("/")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", ""))
    if host:
        return f"{proto}://{host}".rstrip("/")
    return str(request.base_url).rstrip("/")


@router.post("/api/certificates", status_code=201)
def create_certificate(
    payload: CertificateCreate,
    request: Request,
    user: User | None = Depends(get_current_user),
    db: Session | None = Depends(get_db),
) -> dict:
    """Create (or return existing) verified certificate for an owned >=60s result."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to get a verified certificate.",
        )
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is required for verified certificates.",
        )

    auth_rate_limiter.check(request, "cert", db)

    result = db.query(Result).filter(Result.id == payload.result_id).first()
    if result is None or result.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Result not found for your account.",
        )
    if result.duration < 60:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Certificates require a test duration of at least 60 seconds.",
        )

    existing = (
        db.query(Certificate).filter(Certificate.result_id == result.id).first()
    )
    base = _base_url(request)
    if existing is not None:
        return {
            "verification_id": existing.verification_id,
            "verify_url": f"{base}/verify/{existing.verification_id}",
            "image_url": f"{base}/api/certificates/{existing.verification_id}/image",
            "new_badges": [],
        }

    vid = generate_verification_id()
    cert = Certificate(
        verification_id=vid,
        user_id=user.id,
        result_id=result.id,
        revoked=False,
    )
    db.add(cert)

    # Award "Certificate Master" badge on first certificate
    new_badges: list[str] = []
    has_badge = (
        db.query(UserBadge)
        .filter(UserBadge.user_id == user.id, UserBadge.badge_id == "cert_master")
        .first()
    )
    if has_badge is None:
        db.add(UserBadge(user_id=user.id, badge_id="cert_master"))
        new_badges.append("cert_master")

    db.commit()

    return {
        "verification_id": vid,
        "verify_url": f"{base}/verify/{vid}",
        "image_url": f"{base}/api/certificates/{vid}/image",
        "new_badges": new_badges,
    }


@router.get("/api/certificates/{verification_id}/image")
def download_certificate_image(
    verification_id: str,
    request: Request,
    db: Session | None = Depends(get_db),
) -> Response:
    """Return a downloadable black + neon PNG certificate with embedded QR code."""
    if db is None or not verify_verification_id_signature(verification_id):
        raise HTTPException(status_code=404, detail="Certificate not found.")

    cert = (
        db.query(Certificate)
        .filter(Certificate.verification_id == verification_id)
        .first()
    )
    if cert is None or cert.revoked:
        raise HTTPException(status_code=404, detail="Certificate not found or revoked.")

    result = db.query(Result).filter(Result.id == cert.result_id).first()
    owner = db.query(User).filter(User.id == cert.user_id).first()
    if result is None or owner is None:
        raise HTTPException(status_code=404, detail="Certificate data unavailable.")

    mode_label = f"{result.level} ({result.language})" if result.language else result.level
    date_str = result.created_at.strftime("%Y-%m-%d")
    verify_url = f"{_base_url(request)}/verify/{cert.verification_id}"

    png_bytes = render_certificate_png(
        display_name=owner.display_name,
        wpm=result.wpm,
        accuracy=result.accuracy,
        mode_label=mode_label,
        duration=result.duration,
        date_str=date_str,
        verification_id=cert.verification_id,
        verify_url=verify_url,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="keyvora-certificate-{cert.verification_id}.png"',
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.get("/verify/{verification_id}", response_class=HTMLResponse)
def verify_certificate_page(
    verification_id: str,
    request: Request,
    db: Session | None = Depends(get_db),
) -> HTMLResponse:
    """Public verification page for a typing certificate (noindex, no private PII)."""
    base = _base_url(request)
    page_seo = PageSEO(
        path=f"/verify/{verification_id}",
        title="Verify Typing Certificate | Keyvora",
        description="Public verification page for a Keyvora typing speed certificate.",
        h1="Certificate Verification",
        subtitle="Cryptographically signed Keyvora typing speed verification.",
        is_test_page=False,
    )

    cert_status = "invalid"
    cert_data = None

    if db is not None and verify_verification_id_signature(verification_id):
        cert = (
            db.query(Certificate)
            .filter(Certificate.verification_id == verification_id)
            .first()
        )
        if cert is not None:
            if cert.revoked:
                cert_status = "revoked"
            else:
                result = db.query(Result).filter(Result.id == cert.result_id).first()
                owner = db.query(User).filter(User.id == cert.user_id).first()
                if result is not None and owner is not None:
                    cert_status = "verified"
                    mode_label = (
                        f"{result.level} ({result.language})"
                        if result.language
                        else result.level
                    )
                    cert_data = {
                        "verification_id": cert.verification_id,
                        "display_name": owner.display_name,
                        "wpm": round(result.wpm),
                        "accuracy": round(result.accuracy, 1),
                        "mode": mode_label,
                        "duration": result.duration,
                        "date": result.created_at.strftime("%Y-%m-%d"),
                        "image_url": f"/api/certificates/{cert.verification_id}/image",
                    }

    return templates.TemplateResponse(
        request=request,
        name="verify.html",
        context={
            "page": page_seo,
            "canonical_url": f"{base}/verify/{verification_id}",
            "base_url": base,
            "json_ld": "[]",
            "internal_links": INTERNAL_LINKS,
            "google_oauth_enabled": settings.google_oauth_enabled,
            "cert_status": cert_status,
            "cert": cert_data,
            "noindex": True,
        },
    )
