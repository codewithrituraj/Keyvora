"""SQLite / PostgreSQL SQLAlchemy database setup for Keyvora."""

from collections.abc import Generator
from urllib.parse import quote
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy models."""


def _normalize_db_url(raw_url: str) -> str:
    """Normalize Postgres scheme to psycopg3 and percent-encode unescaped '@' in password."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    if url.startswith("postgresql+psycopg://"):
        scheme, rest = url.split("://", 1)
        if "/" in rest:
            authority, path_part = rest.split("/", 1)
            path_suffix = "/" + path_part
        else:
            authority, path_suffix = rest, ""

        if authority.count("@") > 1 and ":" in authority:
            userinfo, hostport = authority.rsplit("@", 1)
            user, password = userinfo.split(":", 1)
            url = f"{scheme}://{user}:{quote(password, safe='')}@{hostport}{path_suffix}"
    return url


db_url = _normalize_db_url(settings.keyvora_database_url)

connect_args = (
    {"check_same_thread": False}
    if db_url.startswith("sqlite")
    else {"prepare_threshold": None}
)

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create database tables if database persistence is enabled."""
    if settings.keyvora_enable_db:
        try:
            Base.metadata.create_all(bind=engine)
        except Exception as exc:
            print(f"[Keyvora] Warning: could not initialize database on startup: {exc}")


def get_db() -> Generator[Session | None, None, None]:
    """Yield a SQLAlchemy session when DB is enabled, or None otherwise."""
    if not settings.keyvora_enable_db:
        yield None
        return
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
