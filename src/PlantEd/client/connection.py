"""Requests from the client to the simulation server (issue #16).

request() either returns the server's answer or raises one of two errors:
- SimulationUnavailable: no answer (server not reachable, connection lost, timeout).
  Nothing was simulated as far as the client knows, so the same request may be sent again.
- SimulationFailed: the server answered with an error; the game cannot go on.
"""
import asyncio
import json

import websockets

URL = "ws://localhost:8765"
CONNECT_TIMEOUT_S = 5
ANSWER_TIMEOUT_S = 60  # a long step at the fastest speed takes a few seconds


class SimulationUnavailable(Exception):
    pass


class SimulationFailed(Exception):
    pass


async def request(payload: dict, url: str = URL, answer_timeout: float = ANSWER_TIMEOUT_S) -> dict:
    try:
        async with websockets.connect(url, open_timeout=CONNECT_TIMEOUT_S) as websocket:
            await websocket.send(json.dumps(payload))
            raw = await asyncio.wait_for(websocket.recv(), answer_timeout)
    except (OSError, asyncio.TimeoutError, websockets.exceptions.WebSocketException) as error:
        raise SimulationUnavailable(repr(error)) from error
    answer = json.loads(raw)
    if isinstance(answer, dict) and "error" in answer:
        raise SimulationFailed(answer["error"])
    return answer
