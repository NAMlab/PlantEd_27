"""List the narrator lines and which voice recordings exist.

    uv run python tools/narration_status.py                 # table per language
    uv run python tools/narration_status.py --script out.csv  # recording script for a speaker

Recordings go in src/PlantEd/data/assets/narration/<language>/<tag>.ogg (see the README there).
"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "PlantEd"
TEXTS = ROOT / "narration.json"
VOICE_DIR = ROOT / "data" / "assets" / "narration"
LANGUAGES = ("en", "de", "pl")
EXTENSIONS = (".ogg", ".wav", ".mp3")


def recording(tag: str, language: str) -> Path | None:
    for extension in EXTENSIONS:
        path = VOICE_DIR / language / f"{tag}{extension}"
        if path.is_file():
            return path
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", help="write a CSV recording script (tag, file name, text)")
    parser.add_argument("--language", default="en", choices=LANGUAGES)
    args = parser.parse_args()

    entries = json.loads(TEXTS.read_text(encoding="utf-8"))
    if args.script:
        with open(args.script, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["tag", "file", "text"])
            for entry in entries:
                writer.writerow([entry["tag"], f"{args.language}/{entry['tag']}.ogg", " ".join(entry["lines"])])
        print(f"Wrote {len(entries)} lines to {args.script}")
        return

    print(f"{'tag':10}" + "".join(f"{lang:5}" for lang in LANGUAGES) + "text")
    for entry in entries:
        marks = "".join(f"{'yes' if recording(entry['tag'], lang) else '-':5}" for lang in LANGUAGES)
        text = " ".join(entry["lines"])
        print(f"{entry['tag']:10}{marks}{text[:70]}{'...' if len(text) > 70 else ''}")


if __name__ == "__main__":
    main()
