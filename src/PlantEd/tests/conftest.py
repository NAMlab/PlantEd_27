"""Shared test settings."""
import pytest
import requests


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test may reach planted.ipk-gatersleben.de (CLAUDE.md, issue #17): any HTTP call fails."""
    def blocked(*args, **kwargs):
        raise AssertionError(f"tests must not use the network: {args[:1]}")
    for name in ("get", "post", "put", "request"):
        monkeypatch.setattr(requests, name, blocked)
    monkeypatch.setattr(requests.Session, "request", blocked)
