"""The score is uploaded only when the player asks for it (issue #17, plan step 3.3)."""
import asyncio
import json

import pytest

from PlantEd.client.analysis import scoring
from PlantEd.server import game as game_module
from PlantEd.server.server import Server
from PlantEd.tests.integration.test_connection_errors import FakeSocket


def answers(server, requests_):
    socket_ = FakeSocket(requests_)
    asyncio.run(server.respond(socket_))
    return socket_.sent


@pytest.fixture
def uploads(monkeypatch):
    calls = []
    result = {"ok": True}

    def upload_score(name, score, path_to_logs, icon_name):
        calls.append({"name": name, "score": score, "icon": icon_name})
        return result["ok"]
    monkeypatch.setattr(scoring, "upload_score", upload_score)
    return calls, result


END = {"type": "end_level", "message": {"player_name": "p", "icon_name": "i"}}
UPLOAD = {"type": "upload_score"}


@pytest.fixture
def real_game(tmp_path, monkeypatch):
    """A real server game (with log file) in a temporary folder."""
    monkeypatch.chdir(tmp_path)
    server = Server()
    server.game = game_module.Game(player_name="tester", icon_name="chick",
                                   level_name="summer_low_nitrate", seed=1)
    return server


def test_ending_a_game_uploads_nothing(real_game, uploads):
    calls, _ = uploads
    sent = answers(real_game, [END])
    assert "path_to_logs" in sent[0]
    assert calls == []


def test_upload_only_on_request_and_only_once(real_game, uploads):
    calls, _ = uploads
    sent = answers(real_game, [END, UPLOAD, UPLOAD])
    assert sent[1] == {"uploaded": True}
    assert len(calls) == 1 and calls[0]["name"] == "tester"
    assert "error" in sent[2]  # the same game is not uploaded twice


def test_failed_upload_can_be_retried(real_game, uploads):
    calls, result = uploads
    result["ok"] = False
    sent = answers(real_game, [END, UPLOAD])
    assert sent[1] == {"uploaded": False}
    result["ok"] = True
    assert answers(real_game, [UPLOAD]) == [{"uploaded": True}]
    assert len(calls) == 2


def test_upload_without_finished_game_is_refused(uploads):
    calls, _ = uploads
    assert "error" in answers(Server(), [UPLOAD])[0]
    assert calls == []


def test_upload_during_a_running_game_is_refused(real_game, uploads):
    calls, _ = uploads
    assert "error" in answers(real_game, [UPLOAD])[0]
    assert calls == []


def test_upload_without_network_reports_failure(tmp_path, monkeypatch):
    """Offline: the real upload function returns False instead of raising."""
    import requests

    def offline(*args, **kwargs):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests, "post", offline)
    (tmp_path / "model_logs.csv").write_text("time\n")
    assert scoring.upload_score("p", 1.0, str(tmp_path), "i") is False
