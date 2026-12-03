"""FastAPI application entrypoint for Keyvora."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.config import STATIC_DIR, settings
from app.database import init_db
from app.battle import routes as battle_routes
from app.routes import api, auth, certificates, pages, survival
from app.seo import INTERNAL_LINKS, PageSEO


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite tables safely on startup without wiping existing data."""
    init_db()
    yield


app = FastAPI(
    title="Keyvora",
    description="Fast, minimal typing speed test inspired by Monkeytype.",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="keyvora_session",
    same_site="lax",
    https_only=settings.is_https,
    max_age=60 * 60 * 24 * 30,
)


@app.middleware("http")
async def add_cache_and_security_headers(request: Request, call_next):
    """Attach security headers and cache headers for static assets."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "public, max-age=86400"
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(auth.router)
app.include_router(certificates.router)
app.include_router(survival.router)
app.include_router(battle_routes.router)
app.include_router(api.router)
app.include_router(pages.router)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Render custom 404 page for unknown HTML routes."""
    if exc.status_code == 404 and not request.url.path.startswith("/api/"):
        base_url = str(request.base_url).rstrip("/")
        not_found_page = PageSEO(
            path=request.url.path,
            title="404 — Page Not Found | Keyvora",
            description="The page you are looking for could not be found on Keyvora.",
            h1="404 — Page Not Found",
            subtitle="That route doesn't exist. Jump back into a typing test below.",
            is_test_page=False,
        )
        return pages.templates.TemplateResponse(
            request=request,
            name="404.html",
            status_code=404,
            context={
                "page": not_found_page,
                "canonical_url": f"{base_url}{request.url.path}",
                "base_url": base_url,
                "json_ld": "[]",
                "internal_links": INTERNAL_LINKS,
            },
        )
    return await http_exception_handler(request, exc)
