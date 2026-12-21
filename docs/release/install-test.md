# Install test for a Windows build (plan step 3.6)

Step 3.6 is done when someone outside the project installs the game on their own Windows
computer and finishes a game without a crash. Give them this page and the installer.

## For the tester

You need Windows 10 or 11 (64-bit), about 1 GB of free disk space and 4 GB of memory.
No internet connection is needed to play. A game takes about 15 to 30 minutes.

1. Run `PlantEd-<version>-setup.exe`. If Windows shows "Windows protected your PC",
   choose "More info", then "Run anyway" (the program is not signed yet).
   Install with the default settings; no administrator password is needed.
2. Start PlantEd from the Start menu. The first start takes up to a minute.
3. Choose a level and play until the end of the season (day 35). You may use the fast-forward
   buttons. Try the shop: buy a leaf, a root, a branch and a flower.
4. On the end screen, press "Back to menu" (you do not need to upload your score).
5. Quit the game and uninstall it under Settings > Apps, if you like.

Please report:

| Question | Answer |
|---|---|
| Windows version, screen size | |
| Did the installer run? Any warning other than the one above? | |
| Did the game start? How long did the first start take? | |
| Did you finish a whole game? Final seed mass? | |
| Did the game freeze, crash or show an error? When? | |
| Anything confusing or unreadable? | |

If something went wrong, please send the folder `%LOCALAPPDATA%\PlantEd\finished_games`
(type it into the Explorer address bar). It holds the logs of your games; it contains your
player name, but no other personal data.

## Record of install tests

| Date | Build | Tester (role, not name) | Windows | Result |
|---|---|---|---|---|
| 2026-12-21 | `main` at bffa38c, `uv run planted` from a fresh clone (not the installer) | project owner | 10 Enterprise LTSC, 2560x1440 | Whole game finished, upload worked (0.546 g). Crash afterwards on the Scores screen when a score was selected: `FileNotFoundError: './plots/118.PNG'`. Fixed in `step-3.6-scores-crash`. |

## Known problems before release

- **Antivirus:** Trend Micro Apex One deletes the built `PlantEd.exe` seconds after it is
  written (machine-learning detection "Troj.Win32.TRX.XXPE50F13036", a false positive common
  for unsigned PyInstaller programs). Schools and institutes with similar antivirus will see the
  same. Needed before release: code signing, and/or a PyInstaller bootloader built from source,
  and a false-positive report to Trend Micro. Until then the install test needs a computer
  without this antivirus, or an exception for the PlantEd folder.
- **Scores screen freezes the window** for several seconds while it downloads the score list
  (about 9 s) and a selected score's log (about 5 s); Windows then shows the window white.
  It no longer crashes, but the downloads should run in the background.
