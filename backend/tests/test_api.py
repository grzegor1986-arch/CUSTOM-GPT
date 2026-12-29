from __future__ import annotations

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from config import settings
from main import app
from routes import payments


@pytest.fixture
def client():
    with TestClient(app) as session:
        yield session


@pytest.mark.parametrize(("path", "status"), [("/", "running"), ("/health", "ok")])
def test_liveness(client, path, status):
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": status}


def test_checkout_returns_session_url(client, monkeypatch):
    url = "https://example.test/checkout"
    monkeypatch.setattr(payments, "create_checkout", lambda: url)
    response = client.get("/checkout")
    assert response.status_code == 200
    assert response.json() == {"url": url}


def test_unsigned_webhook_is_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", "test-only")
    response = client.post("/webhook", json={})
    assert response.status_code == 400
    assert response.json() == {"detail": "Missing stripe-signature header"}


@pytest.mark.parametrize("event_type", ["checkout.session.completed", "customer.created"])
def test_webhook_tracks_only_completed_checkouts(client, monkeypatch, event_type):
    event = {"type": event_type}
    parse = Mock(return_value=event)
    track = Mock()
    monkeypatch.setattr(payments, "parse_webhook", parse)
    monkeypatch.setattr(payments, "track_revenue_event", track)
    response = client.post("/webhook", content=b"{}", headers={"stripe-signature": "test"})
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    parse.assert_called_once_with(payload=b"{}", signature="test")
    if event_type == "checkout.session.completed":
        track.assert_called_once_with(event_type, event)
    else:
        track.assert_not_called()
