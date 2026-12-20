# Usage: python server.py <level>
import asyncio
import json
import logging

import websockets

from PlantEd.server.game import Game

logger = logging.getLogger("server")


class Server:
    """Answers every request, also when it fails: {"error": text, "retry": bool}.

    retry False means the current game cannot go on: a simulation step failed half-way,
    so its state is unknown (issue #16). Loading a level starts afresh.
    """

    def __init__(self):
        self.game = None
        self.failure = None  # why the current game stopped, or None
        self.finished_game = None  # the last ended game, until its score is uploaded

    def load_level(self, command) -> dict:
        print("load level")
        self.game = Game(
            player_name=command["player_name"],
            icon_name=command["icon_name"],
            level_name=command["level_name"],
        )
        return {"level loaded": self.game.level_name, "path_to_logs": self.game.path_to_logs}

    def close_level(self, message) -> dict:
        print("close level")
        response = self.game.force_end_game(message)
        self.finished_game = self.game
        self.game = None
        return response

    def upload_score(self) -> dict:
        """Upload the last ended game's score: only on the player's request (issue #17)."""
        if self.finished_game is None:
            return {"error": "no finished game to upload", "retry": False}
        uploaded = bool(self.finished_game.upload_score())
        if uploaded:
            self.finished_game = None  # at most once per game; a failed upload may be retried
        return {"uploaded": uploaded}


    def update(self, message) -> dict:
        # Update Plant, Environment, Water grid etc.
        game_state = self.game.update(message)
        return game_state

    def answer(self, command) -> dict:
        kind = command.get("type")
        if kind == "load_level":
            self.failure = None
            return self.load_level(command["message"])
        if kind == "upload_score":
            return self.upload_score()
        if kind not in ("simulate", "end_level"):
            return {"error": f"unknown request type {kind!r}", "retry": False}
        if self.game is None:
            return {"error": "no level loaded", "retry": False}
        if kind == "end_level":
            return self.close_level(command["message"])
        if self.failure is not None:
            return {"error": f"the simulation stopped after an error: {self.failure}", "retry": False}
        try:
            return self.update(command["message"])
        except Exception as error:
            self.failure = repr(error)
            raise

    async def respond(self, websocket):
        async for message in websocket:
            try:
                response = self.answer(json.loads(message))
            except Exception as error:
                logger.exception("request failed")
                response = {"error": repr(error), "retry": False}
            await websocket.send(json.dumps(response, indent=2))

    async def main(self, port):
        async with websockets.serve(self.respond, "localhost", port):
            await asyncio.Future()  # run forever


def start(port=8765):
    server = Server()
    asyncio.run(server.main(port))


if __name__ == "__main__":
    print("Starting Server")
    start()
