"""Shared fixtures: fast SQLite unit/API tests and explicit PostgreSQL integration tests."""
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Unit/API tests are always isolated from any developer or CI PostgreSQL database.
# PostgreSQL-specific behavior is tested separately in test_service_postgres.py.
TEST_DATABASE_URL = "sqlite+pysqlite:///:memory:"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.auth import current_principal  # noqa: E402


@pytest.fixture()
def db_session():
    """Create a fresh in-memory schema for each test and dispose it afterwards."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def api_client(db_session):
    """Override database and identity dependencies; no Cognito or AWS calls are made."""
    from fastapi.testclient import TestClient

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_principal] = lambda: {
        "sub": "admin-test-user", "cognito:groups": ["Admins"]
    }
    try:
        with TestClient(app) as client:
            yield client
    finally:
        # Avoid leaking test identities/database sessions into other test cases.
        app.dependency_overrides.clear()
