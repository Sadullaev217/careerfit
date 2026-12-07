from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter

from app import auth, rate_limit, tasks
from app.celery_app import celery_app
from app.config import settings
from app.main import app
from app.routers import account, billing, documents, notifications
from tests.helpers import PRIVATE_KEY, SUPABASE_URL, FakeStore


class _NoQueue:
    def apply_async(self, args: list[str], retry: bool = True) -> None:
        pass


@pytest.fixture(autouse=True)
def isolated_from_local_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # A developer's .env may turn on inline jobs, which would run real AI during tests.
    previous = celery_app.conf.task_always_eager
    celery_app.conf.task_always_eager = False
    # Nor may a test reach a real AI model or Stripe by accident: these addresses go nowhere.
    monkeypatch.setattr(settings, "ollama_url", "http://127.0.0.1:9")
    monkeypatch.setattr(settings, "llm_provider", "ollama")
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    monkeypatch.setattr(settings, "openrouter_url", "http://127.0.0.1:9")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "groq_url", "http://127.0.0.1:9")
    monkeypatch.setattr(settings, "stripe_secret_key", "")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "")
    monkeypatch.setattr(settings, "revenuecat_secret_key", "")
    monkeypatch.setattr(settings, "malware_scanner", "off")
    # Fresh request counts for every test, in memory even if .env points them at Redis.
    storage = MemoryStorage()
    monkeypatch.setattr(rate_limit, "_storage", storage)
    monkeypatch.setattr(rate_limit, "_limiter", FixedWindowRateLimiter(storage))
    yield
    celery_app.conf.task_always_eager = previous


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "supabase_url", SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_secret_key", "server-key")
    monkeypatch.setattr(auth, "_signing_key", lambda _token: PRIVATE_KEY.public_key())
    yield TestClient(app)


@pytest.fixture
def fake_store(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    fake = FakeStore()
    monkeypatch.setattr(documents, "store", fake)
    monkeypatch.setattr(account, "store", fake)
    monkeypatch.setattr(notifications, "store", fake)
    monkeypatch.setattr(billing, "store", fake)
    monkeypatch.setattr(tasks, "store", fake)
    monkeypatch.setattr(tasks, "extract_resume", _NoQueue())
    return fake
