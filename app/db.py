import os
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _database_url() -> str:
    # In ECS, credentials arrive as separate Secrets Manager environment values.
    # Local development may continue to use DATABASE_URL from the settings file.
    username = os.getenv("DB_USERNAME")
    password = os.getenv("DB_PASSWORD")
    if not username or not password:
        return get_settings().database_url
    user = quote_plus(username)
    secret = quote_plus(password)
    host = os.environ["DB_HOST"]
    name = os.getenv("DB_NAME", "waitlist")
    return (
        f"postgresql+psycopg://{user}:{secret}@{host}:5432/{name}"
        "?sslmode=verify-full&sslrootcert=/etc/ssl/certs/aws-rds-global-bundle.pem"
    )

database_url = _database_url()
engine_options: dict[str, Any] = {"pool_pre_ping": True}
if database_url.startswith("sqlite"):
    # Share one in-memory SQLite database across TestClient worker threads.
    engine_options.update(connect_args={"check_same_thread": False}, poolclass=StaticPool)
else:
    engine_options.update(
        pool_size=3,
        max_overflow=2,
        pool_timeout=10,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5},
    )
engine = create_engine(database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
