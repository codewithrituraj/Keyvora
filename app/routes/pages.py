"""Server-rendered Jinja2 page routes and SEO endpoints."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app.config import (
    ALLOWED_DEV_LANGUAGES,
    ALLOWED_DURATIONS,
    DEV_LANGUAGE_LABELS,
    TEMPLATES_DIR,
    settings,
)
from app.seo import (
    INTERNAL_LINKS,
    PAGES,
    PageSEO,
    build_json_ld,
    build_robots_txt,
    build_sitemap_xml,
)

router = APIRouter(tags=["pages"])
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def format_duration_label(seconds: int) -> str:
    """Format duration pill label, showing minutes for 90s+ (e.g. '120s · 2m')."""
    if seconds <= 60:
        return f"{seconds}s"
    mins, rem = divmod(seconds, 60)
    if rem == 0:
        return f"{seconds}s · {mins}m"
    return f"{seconds}s · {mins}m {rem}s"


DURATION_OPTIONS: list[dict[str, object]] = [
    {"seconds": s, "label": format_duration_label(s)} for s in ALLOWED_DURATIONS
]

DEV_LANGUAGE_OPTIONS: list[dict[str, str]] = [
    {"id": lang, "label": DEV_LANGUAGE_LABELS[lang]}
    for lang in ALLOWED_DEV_LANGUAGES
]


def _base_url(request: Request) -> str:
    """Resolve canonical base URL from settings or incoming request."""
    if settings.keyvora_env == "production" and settings.base_url:
        return settings.base_url.rstrip("/")
    return str(request.base_url).rstrip("/")


def render_page(request: Request, page: PageSEO, template_name: str) -> HTMLResponse:
    """Render a Jinja2 page with full SEO context."""
    base_url = _base_url(request)
    canonical_url = f"{base_url}{page.path}"
    json_ld = build_json_ld(page, base_url)
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "page": page,
            "canonical_url": canonical_url,
            "base_url": base_url,
            "json_ld": json_ld,
            "durations": DURATION_OPTIONS,
            "dev_languages": DEV_LANGUAGE_OPTIONS,
            "internal_links": INTERNAL_LINKS,
            "google_oauth_enabled": settings.google_oauth_enabled,
        },
    )


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/"], "index.html")


@router.get("/typing-test", response_class=HTMLResponse)
def typing_test_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/typing-test"], "index.html")


@router.get("/beginner-typing-test", response_class=HTMLResponse)
def beginner_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/beginner-typing-test"], "index.html")


@router.get("/learner-typing-test", response_class=HTMLResponse)
def learner_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/learner-typing-test"], "index.html")


@router.get("/master-typing-test", response_class=HTMLResponse)
def master_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/master-typing-test"], "index.html")


@router.get("/5-minute-typing-test", response_class=HTMLResponse)
def five_minute_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/5-minute-typing-test"], "index.html")


@router.get("/custom-text-typing-test", response_class=HTMLResponse)
def custom_text_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/custom-text-typing-test"], "index.html")


@router.get("/developer-typing-test", response_class=HTMLResponse)
def developer_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/developer-typing-test"], "index.html")


@router.get("/python-typing-test", response_class=HTMLResponse)
def python_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/python-typing-test"], "index.html")


@router.get("/javascript-typing-test", response_class=HTMLResponse)
def javascript_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/javascript-typing-test"], "index.html")


@router.get("/cpp-typing-test", response_class=HTMLResponse)
def cpp_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/cpp-typing-test"], "index.html")


@router.get("/progress", response_class=HTMLResponse)
def progress_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/progress"], "progress.html")


@router.get("/about", response_class=HTMLResponse)
def about_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/about"], "about.html")


@router.get("/how-wpm-is-calculated", response_class=HTMLResponse)
def how_wpm_page(request: Request) -> HTMLResponse:
    return render_page(request, PAGES["/how-wpm-is-calculated"], "how_wpm.html")


@router.get("/sitemap.xml")
def sitemap_xml(request: Request) -> Response:
    content = build_sitemap_xml(_base_url(request))
    return Response(content=content, media_type="application/xml")


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt(request: Request) -> PlainTextResponse:
    content = build_robots_txt(_base_url(request))
    return PlainTextResponse(content=content)


@router.get("/favicon.ico", include_in_schema=False)
def favicon() -> RedirectResponse:
    return RedirectResponse(url="/static/img/favicon.svg", status_code=301)
