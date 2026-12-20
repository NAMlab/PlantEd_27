import multiprocessing
from multiprocessing import Process

from PlantEd.server import server


def main():
    """Start the simulation server in a separate process, then the game client."""
    multiprocessing.freeze_support()
    multiprocessing.set_start_method('spawn', force=True)
    server_process = Process(target=server.start)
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
