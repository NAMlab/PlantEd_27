"""Server and client handle failures instead of freezing (issue #16, play-through B1)."""
import asyncio
import json
import socket

import pytest
import websockets

from PlantEd.client import connection
from PlantEd.client.connection import SimulationFailed, SimulationUnavailable
from PlantEd.server import server as server_module
from PlantEd.server.server import Server


class FakeSocket:
    """Delivers the given requests to Server.respond and keeps its answers."""

    def __init__(self, requests):
        self.requests = [json.dumps(r) for r in requests]
        self.sent = []

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.requests:
            raise StopAsyncIteration
        return self.requests.pop(0)

    async def send(self, text):
        self.sent.append(json.loads(text))


def answers(server, requests):
    socket_ = FakeSocket(requests)
    asyncio.run(server.respond(socket_))
    return socket_.sent


SIMULATE = {"type": "simulate", "message": {"delta_t": 3600, "growth_percentages": {
    "leaf_percent": 30, "stem_percent": 30, "root_percent": 40, "seed_percent": 0,
    "starch_percent": 0, "stomata": True}, "shop_actions": {}}}


class FakeGame:
    def __init__(self, fail_on=()):
        self.calls = 0
        self.fail_on = fail_on

    def update(self, message):
        self.calls += 1
        if self.calls in self.fail_on:
            raise RuntimeError("solver failed")
        return {"step": self.calls}


def test_simulate_without_level_gets_an_error_answer():
    assert answers(Server(), [SIMULATE]) == [{"error": "no level loaded", "retry": False}]


def test_unknown_request_gets_an_error_answer():
    assert "error" in answers(Server(), [{"type": "dance"}])[0]


def test_failed_step_is_answered_and_the_game_stays_stopped():
    server = Server()
    server.game = FakeGame(fail_on={2})
    sent = answers(server, [SIMULATE, SIMULATE, SIMULATE])
    assert sent[0] == {"step": 1}
    assert "solver failed" in sent[1]["error"]
    assert "stopped" in sent[2]["error"]  # not simulated again from a half-done state
    assert server.game.calls == 2


def test_loading_a_level_after_a_failure_starts_afresh(monkeypatch):
    server = Server()
    server.game = FakeGame(fail_on={1})
    monkeypatch.setattr(server_module, "Game", lambda **kwargs: FakeGame())
    monkeypatch.setattr(FakeGame, "level_name", "summer_low_nitrate", raising=False)
    sent = answers(server, [SIMULATE, {"type": "load_level", "message": {
        "player_name": "p", "icon_name": "i", "level_name": "summer_low_nitrate"}}, SIMULATE])
    assert "error" in sent[0]
    assert sent[2] == {"step": 1}


def free_port():
    with socket.socket() as s:
        s.bind(("localhost", 0))
        return s.getsockname()[1]


def run_with_server(handler, payload, timeout=5):
    async def main():
        port = free_port()
        async with websockets.serve(handler, "localhost", port):
            return await connection.request(payload, url=f"ws://localhost:{port}", answer_timeout=timeout)
    return asyncio.run(main())


def test_no_server_is_unavailable_not_a_crash():
    with pytest.raises(SimulationUnavailable):
        asyncio.run(connection.request(SIMULATE, url=f"ws://localhost:{free_port()}"))


def test_connection_dropped_without_answer_is_unavailable():
    async def drop(websocket):
        await websocket.recv()
        await websocket.close()
    with pytest.raises(SimulationUnavailable):
        run_with_server(drop, SIMULATE)


def test_no_answer_in_time_is_unavailable():
    async def silent(websocket):
        await websocket.recv()
        await asyncio.sleep(2)
    with pytest.raises(SimulationUnavailable):
        run_with_server(silent, SIMULATE, timeout=0.2)


def test_error_answer_is_failed():
    async def error(websocket):
        await websocket.recv()
        await websocket.send(json.dumps({"error": "boom", "retry": False}))
    with pytest.raises(SimulationFailed, match="boom"):
        run_with_server(error, SIMULATE)


def test_normal_answer_is_returned():
    async def echo(websocket):
        await websocket.recv()
        await websocket.send(json.dumps({"running": True}))
    assert run_with_server(echo, SIMULATE) == {"running": True}


def test_two_games_on_one_computer_talk_to_their_own_server(monkeypatch):
    """Each started game uses a free port (client/start.py), so a second copy does not
    load its level into the first copy's server (found in step 3.5)."""
    async def answer_with(name):
        async def handler(websocket):
            await websocket.recv()
            await websocket.send(json.dumps({"server": name}))
        return handler

    async def main():
        first, second = connection.free_port(), connection.free_port()
        assert first != second
        async with websockets.serve(await answer_with("first"), "localhost", first), \
                websockets.serve(await answer_with("second"), "localhost", second):
            monkeypatch.setattr(connection, "URL", connection.URL)   # restored after the test
            connection.use_port(second)
            return await connection.request(SIMULATE)
    assert asyncio.run(main()) == {"server": "second"}
