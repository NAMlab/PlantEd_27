import multiprocessing
import os
from multiprocessing import Process

from PlantEd.client import connection
from PlantEd.server import server


def main():
    """Start the simulation server in a separate process, then the game client."""
    multiprocessing.freeze_support()
    multiprocessing.set_start_method('spawn', force=True)
    # PLANTED_PORT fixes the port (for checks of the built game, tools/build_windows.py).
    port = int(os.environ.get("PLANTED_PORT") or connection.free_port())
    connection.use_port(port)
    server_process = Process(target=server.start, args=(port,))
    server_process.start()
    # No waiting here: the client shows "Connecting..." and retries until the server is up.
    try:
        from PlantEd.client import game

        game.start()
    finally:
        server_process.terminate()
        server_process.join()


if __name__ == "__main__":
    main()
