"""SQLite / SQLAlchemy database setup for optional saved test results."""

from collections.abc import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy models."""


db_url = settings.keyvora_database_url
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

connect_args = (
    {"check_same_thread": False}
    if db_url.startswith("sqlite")
    else {}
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
        Base.metadata.create_all(bind=engine)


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
