import os
import tempfile

# Configure the app for tests BEFORE it is imported: a throwaway SQLite DB, no real secrets.
_db_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_db_dir}/test.db")
os.environ["SECRET_KEY"] = "test-secret"
os.environ["OPENAI_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""
os.environ["DEMO_MODE"] = "true"

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402  (also registers all models)


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def mock_http(monkeypatch):
    """Routes every outbound HTTP call (Google, Gmail, OpenAI) to a handler the test supplies."""
    holder = {}

    def install(handler):
        holder["handler"] = handler

        def factory():
            return httpx.Client(transport=httpx.MockTransport(handler))

        for target in ("app.services.http.make_http_client", "app.api.auth.make_http_client",
                       "app.services.scanner.make_http_client"):
            monkeypatch.setattr(target, factory)
        return factory

    return install
