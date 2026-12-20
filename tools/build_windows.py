"""Build the Windows game and check the built program (plan step 3.6).

    uv run --group build python tools/build_windows.py            # build, zip, check
    uv run --group build python tools/build_windows.py --check-only

Output:
    dist/PlantEd/PlantEd.exe          the game (a folder; PlantEd.exe starts client and server)
    dist/PlantEd-<version>-windows.zip  the folder zipped, for download
The installer (packaging/installer.iss, Inno Setup) is built from dist/PlantEd.

The check starts the built PlantEd.exe without a window, with its own data folder and port,
loads a level over the websocket, plays a few steps and stops it again. It needs no network
and uploads nothing (a score is only uploaded when a player presses "Upload score").
"""
import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
APP = DIST / "PlantEd"
EXE = APP / "PlantEd.exe"
STEPS = 5


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def build():
    shutil.rmtree(DIST / "PlantEd", ignore_errors=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(DIST), "--workpath", str(ROOT / "build"),
                    str(ROOT / "packaging" / "PlantEd.spec")], check=True, cwd=ROOT)
    archive = shutil.make_archive(str(DIST / f"PlantEd-{version()}-windows"), "zip", DIST, "PlantEd")
    size = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file()) / 1e6
    print(f"built {EXE} ({size:.0f} MB), {archive} ({Path(archive).stat().st_size / 1e6:.0f} MB)")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("localhost", 0))
        return probe.getsockname()[1]


async def play(port: int, deadline: float) -> list[dict]:
    url = f"ws://localhost:{port}"

    async def ask(payload):
        async with websockets.connect(url, open_timeout=5) as websocket:
            await websocket.send(json.dumps(payload))
            answer = json.loads(await asyncio.wait_for(websocket.recv(), 120))
        if isinstance(answer, dict) and "error" in answer:
            raise RuntimeError(f"server error: {answer['error']}")
        return answer

    while True:  # the server needs a few seconds to start
        try:
            loaded = await ask({"type": "load_level", "message": {
                "player_name": "build_check", "icon_name": "chick", "level_name": "spring_high_nitrate"}})
            break
        except OSError:
            if time.time() > deadline:
                raise
            await asyncio.sleep(1)
    answers = [loaded]
    message = {"delta_t": 3600, "growth_percentages": {
        "leaf_percent": 40, "stem_percent": 20, "root_percent": 40, "seed_percent": 0,
        "starch_percent": 0, "stomata": True}, "shop_actions": {}}
    for _ in range(STEPS):
        answers.append(await ask({"type": "simulate", "message": message}))
    return answers


def check() -> bool:
    if not EXE.exists():
        print(f"missing {EXE}: build first")
        return False
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as data:
        env = dict(os.environ, PLANTED_PORT=str(port), PLANTED_DATA_DIR=data,
                   SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        started = time.time()
        process = subprocess.Popen([str(EXE)], env=env, cwd=data)
        try:
            answers = asyncio.run(play(port, deadline=started + 180))
            alive = process.poll() is None
        finally:
            # PlantEd.exe starts the server as a child process: stop the whole tree.
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
            process.wait(30)
        last = answers[-1]
        files = sorted(p.relative_to(data).as_posix() for p in Path(data).rglob("*") if p.is_file())
    print(f"level loaded and {STEPS} steps played in {time.time() - started:.0f} s; "
          f"client still running: {alive}")
    print(f"after the steps: running={last.get('running')}, "
          f"leaf mass {last['plant']['leafs_biomass']}, files written: {files}")
    ok = alive and "plant" in last and any(f.startswith("finished_games/") for f in files)
    print("CHECK PASSED" if ok else "CHECK FAILED")
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not args.check_only:
        build()
    sys.exit(0 if check() else 1)


if __name__ == "__main__":
    main()
