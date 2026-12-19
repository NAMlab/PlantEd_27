"""Play every scripted bot on every level (plan step 2.3).

Each game runs in the simulation core (no server, no files, no score upload), with the
rules of step 2.2 checked at every hour, so every bot game also tests the game.

    uv run python tools/bot_runs.py               # all bots x levels x seeds, about 10 min
    uv run python tools/bot_runs.py --seeds 1     # one seed only

Writes tests/reference/bots/results.csv (one row per game) and summary.md (seed mass
per bot and level, mean and range over the seeds).
"""
import argparse
import contextlib
import csv
import io
import statistics
import time
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "reference" / "bots"
COLUMNS = ["bot", "level", "seed", "seed_mass", "leaf_mass", "stem_mass", "root_mass", "n_leaves",
           "n_branches", "n_roots", "n_flowers", "green_thumbs_left", "hours", "rules_broken", "seconds"]


def play(job):
    bot_name, level, seed = job
    warnings.filterwarnings("ignore")
    from PlantEd.bots import BOTS
    from PlantEd.bots.rules import CheckedGame, summary

    start = time.perf_counter()
    with contextlib.redirect_stdout(io.StringIO()):  # the model prints every step
        game = CheckedGame(level, seed=seed)
        states = game.play_bot(BOTS[bot_name](seed=seed))
    p, s = game.simulation.plant, game.simulation
    broken = summary(game.broken)
    return dict(bot=bot_name, level=level, seed=seed, seed_mass=p.seed_mass, leaf_mass=p.leaf_mass,
                stem_mass=p.stem_mass, root_mass=p.root_mass, n_leaves=len(p.leafs), n_branches=len(p.branches),
                n_roots=len(p.roots), n_flowers=len(p.seeds), green_thumbs_left=s.green_thumbs, hours=len(states),
                rules_broken="; ".join(f"{k}: {v}" for k, v in broken.items()),
                seconds=round(time.perf_counter() - start, 1))


def write_summary(rows, bots, levels):
    lines = ["# Scripted bots on all levels", "",
             "Written by `tools/bot_runs.py` (plan step 2.3). Seed mass in gram at the end of a full",
             "game (the score; the starting seed counts 0.01 g). Mean over the seeds, range in brackets.",
             "The seed sets the game (starting root shape, issue #35) and the random bot.", "",
             "| bot | " + " | ".join(levels) + " |", "|---|" + "---|" * len(levels)]
    for bot in bots:
        cells = []
        for level in levels:
            values = [r["seed_mass"] for r in rows if r["bot"] == bot and r["level"] == level]
            cells.append(f"{statistics.mean(values):.3f} ({min(values):.3f}–{max(values):.3f})" if values else "")
        lines.append(f"| {bot} | " + " | ".join(cells) + " |")
    broken = [r for r in rows if r["rules_broken"]]
    lines += ["", f"Rules (step 2.2) checked at every hour of all {len(rows)} games: "
              + ("none broken." if not broken else f"broken in {len(broken)} games, see results.csv.")]
    from PlantEd.bots import BOTS
    lines += ["", "## Bots", ""] + [f"- **{name}**: {BOTS[name].description}" for name in bots]
    return "\n".join(lines) + "\n"


def main():
    from PlantEd.bots import BOTS
    from PlantEd.server.simulation import scenarios

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    parser.add_argument("--bots", nargs="+", default=list(BOTS))
    parser.add_argument("--levels", nargs="+", default=sorted(scenarios))
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    jobs = [(bot, level, seed) for bot in args.bots for level in args.levels for seed in args.seeds]
    print(f"{len(jobs)} games")
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for row in pool.map(play, jobs):
            rows.append(row)
            flag = "RULES BROKEN" if row["rules_broken"] else ""
            print(f"{row['bot']:13s} {row['level']:20s} seed {row['seed']}  seed mass {row['seed_mass']:.4f}  "
                  f"{row['seconds']:6.1f} s {flag}", flush=True)

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "results.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.10g}" if isinstance(v, float) else v) for k, v in row.items()})
    (args.out / "summary.md").write_text(write_summary(rows, args.bots, args.levels), encoding="utf-8")
    print(f"wrote {args.out / 'results.csv'} and summary.md")


if __name__ == "__main__":
    main()
