# Narrator voice (optional)

The narrator shows short texts during the game. The texts are in
`src/PlantEd/narration.json`, one entry per line with a `tag`. The game needs no
recordings: a line without a recording is shown as text for a reading time
(`client/utils/narrator.py`, `WORDS_PER_SECOND`, `MIN_READING_TIME`).

To add a voice, put one file per line here:

    narration/<language>/<tag>.ogg      (or .wav, .mp3)

for example `narration/en/0.ogg`, `narration/de/bloom.ogg`. The language is
`en`, `de` or `pl` (the `language` setting, default `en`). Lines without a file
stay text only, so a voice can be added line by line. A recording longer than the
reading time keeps the text open until it ends. The "Narrator" volume slider
controls the voice.

Rules:
- Do not imitate a real person's voice (no voice cloning of public figures).
- Recordings of real speakers need their written consent; note the speaker and
  licence in `narration/CREDITS.md`.
- When a text in `narration.json` changes, its recording must be re-made.
  `uv run python tools/narration_status.py` lists every line, its text and which
  recordings exist or are missing, and can write a recording script
  (`--script lines.csv`) for a speaker.
