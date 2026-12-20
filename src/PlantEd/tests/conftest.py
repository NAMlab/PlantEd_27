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


@pytest.fixture(autouse=True)
def private_data_dir(tmp_path_factory, monkeypatch):
    """Settings, game logs and the model cache of tests go to a temporary folder, never to
    the user's real PlantEd folder (step 3.4). One folder per test session."""
    monkeypatch.setenv("PLANTED_DATA_DIR", str(tmp_path_factory.getbasetemp() / "planted_data"))
