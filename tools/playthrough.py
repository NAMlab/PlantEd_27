"""Automatic play-through of the real game (client + websocket server), with screenshots.

    uv run python tools/playthrough.py OUT_DIR [--script NAME] [--window]

Starts the real websocket server in a child process and the real pygame client in this
process, then feeds the client mouse and key events from a script, like a player would.
It saves a screenshot at every scripted moment and once per game day, and records crashes,
error output, slow server answers and frame times in OUT_DIR/report.json.

Safety: the score upload and the high-score download are replaced with stubs in both
processes, so nothing is sent to planted.ipk-gatersleben.de (CLAUDE.md). Both processes
use OUT_DIR/data as their data folder (PLANTED_DATA_DIR), so settings and game logs of a run
stay there.
"""
import argparse
import asyncio
import json
import multiprocessing
import os
import shutil
import sys
import time
import traceback
from pathlib import Path


SCREEN = [1600, 900]  # set from --size


def block_network(record_file, offline=False):
    """Replace every call to planted.ipk-gatersleben.de with a stub that records it.
    The stub reports success, or failure with offline=True."""
    from PlantEd.client.analysis import scoring

    def upload_score(name, score, path_to_logs, icon_name):
        with open(record_file, "a") as f:
            f.write(json.dumps({"blocked_upload": {"name": name, "score": score}}) + "\n")
        return not offline

    scoring.upload_score = upload_score
    scoring.get_scores = lambda: None
    scoring.get_csv = lambda id: None


def run_server(out_dir, fail_at_step=None, drop_steps=(), offline=False):
    os.chdir(out_dir)
    sys.stdout = sys.stderr = open("server_output.txt", "w", buffering=1)
    block_network(os.path.join(out_dir, "blocked_calls.jsonl"), offline)
    if fail_at_step:  # fault injection: one simulation step raises, as a solver failure would
        from PlantEd.server import simulation
        original, calls = simulation.Simulation.step, {"n": 0}

        def step(self, message):
            calls["n"] += 1
            if calls["n"] == fail_at_step:
                raise RuntimeError("injected failure")
            return original(self, message)
        simulation.Simulation.step = step
    if drop_steps:  # fault injection: the connection breaks before these steps are answered
        from PlantEd.server import server as server_module
        counter = {"n": 0}

        async def respond(self, websocket):
            async for message in websocket:
                command = json.loads(message)
                if command.get("type") == "simulate":
                    counter["n"] += 1
                    if counter["n"] in drop_steps:
                        print(f"dropping connection before step {counter['n']}")
                        await websocket.close()
                        return
                await websocket.send(json.dumps(self.answer(command)))
        server_module.Server.respond = respond
    from PlantEd.server import server
    server.start()


class Driver:
    """Plays the client: posts events, takes screenshots, measures."""

    def __init__(self, out_dir, script):
        self.out = Path(out_dir)
        self.script = script
        self.mouse = (0, 0)
        self.shots = []
        self.report = {"errors": [], "slow_frames": 0, "frames": 0, "max_frame_s": 0.0,
                       "screenshots": self.shots, "notes": []}

    # --- input -------------------------------------------------------------------
    def move(self, pos):
        import pygame
        self.mouse = pos
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))

    def click(self, pos, button=1):
        import pygame
        self.move(pos)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button))

    def drag(self, start, end, steps=8):
        import pygame
        self.move(start)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=start, button=1))
        for i in range(1, steps + 1):
            pos = (start[0] + (end[0] - start[0]) * i // steps, start[1] + (end[1] - start[1]) * i // steps)
            self.move(pos)
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=end, button=1))

    def note(self, text):
        self.report["notes"].append(text)

    def key(self, key):
        import pygame
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0))

    def shot(self, screen, name):
        import pygame
        path = self.out / f"{len(self.shots):03d}_{name}.png"
        pygame.image.save(screen, str(path))
        self.shots.append(path.name)


async def client_main(driver: Driver, max_seconds):
    import pygame
    from PlantEd.client import game

    pygame.init()
    pygame.mouse.get_pos = lambda: driver.mouse  # posted events carry no real cursor
    manager = game.SceneMananger()
    timer = pygame.time.Clock()
    started = time.time()
    steps = iter(driver.script(driver))
    wait_until = None
    current = None
    while time.time() - started < max_seconds:
        dt = timer.tick(30) / 1000.0
        driver.report["frames"] += 1
        driver.report["max_frame_s"] = max(driver.report["max_frame_s"], dt)
        if dt > 0.5:
            driver.report["slow_frames"] += 1
        # next scripted action once its condition holds
        if current is None:
            current = next(steps, None)
            if current is None:
                break
        condition, action = current
        if condition(manager):
            action(manager)
            current = None
        try:
            events = pygame.event.get()
            if any(e.type == pygame.QUIT for e in events):
                break
            for e in events:  # one at a time, the cursor where the event happened
                if hasattr(e, "pos"):
                    driver.mouse = e.pos
                manager.handle_events([e])
            manager.scene.update(dt)
            manager.render()
            pygame.display.update()
        except Exception:
            driver.report["errors"].append(traceback.format_exc())
            driver.shot(manager.screen, "crash")
            break
        await asyncio.sleep(0)
    driver.report["seconds"] = round(time.time() - started, 1)
    driver.report["last_scene"] = type(manager.scene).__name__


def main():
    from tools.playthrough_scripts import SCRIPTS

    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir")
    parser.add_argument("--script", default="full_game", choices=sorted(SCRIPTS))
    parser.add_argument("--window", action="store_true", help="show the window")
    parser.add_argument("--fail-at-step", type=int, help="make this server step raise once")
    parser.add_argument("--drop-steps", default="", help="e.g. 8,9,10: close the connection unanswered")
    parser.add_argument("--offline", action="store_true", help="the upload stub reports failure")
    parser.add_argument("--size", default="1600x900", help="screen size, e.g. 1280x720")
    parser.add_argument("--max-seconds", type=float, default=1800)
    args = parser.parse_args()

    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not args.window:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    # Settings, game logs and the model cache of this run stay in OUT_DIR (step 3.4).
    os.environ["PLANTED_DATA_DIR"] = str(out / "data")
    started_at = time.time()

    multiprocessing.set_start_method("spawn", force=True)
    server = multiprocessing.Process(target=run_server, args=(str(out), args.fail_at_step,
                                                                       {int(n) for n in args.drop_steps.split(",") if n},
                                                                       args.offline))
    server.start()
    time.sleep(3)
    cwd = os.getcwd()
    os.chdir(out)
    block_network(str(out / "blocked_calls.jsonl"))
    import pygame
    size = tuple(int(n) for n in args.size.split("x"))
    SCREEN[:] = size  # scripts read the current size from here
    from tools import playthrough as as_module  # this file runs as __main__: the scripts' copy
    as_module.SCREEN[:] = size
    pygame.display.Info = lambda: type("Info", (), {"current_w": size[0], "current_h": size[1]})()

    driver = Driver(out, SCRIPTS[args.script])
    driver.started = started_at
    driver.server = server
    log = open(out / "client_output.txt", "w", buffering=1)
    real_stdout = sys.stdout
    sys.stdout = log
    try:
        asyncio.run(client_main(driver, args.max_seconds))
    except Exception:
        driver.report["errors"].append(traceback.format_exc())
    finally:
        sys.stdout = real_stdout
        log.close()
        server.terminate()
        server.join()
        os.chdir(cwd)
    (out / "report.json").write_text(json.dumps(driver.report, indent=2))
    print(json.dumps({k: v for k, v in driver.report.items() if k != "screenshots"}, indent=2))
    print(f"{len(driver.shots)} screenshots in {out}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    main()
