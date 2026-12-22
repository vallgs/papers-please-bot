# "Papers, Please" TASbot
A "Papers, Please" TASbot that offers a programmable interface with the game.

Huge thanks to HowToCantaloupe for helping throughout the development process, giving ideas, as well as offering information about the how the game is actually built, and, in general, providing a lot of knowledge about the game!

# Usage
Requires Python 3.11+ and the dependencies listed in `requirements.txt`. Run `main.py` to start the bot.

Run `build.py` to build an optimized version of the text recognition system, written in Cython. 

To build releases, pass the `--release` argument to `build.py`.

Note that using `build.py` requires the dependencies listed in `build_requirements.txt`

NOTE: For the bot to properly work:
- The game language must be English;
- The date format must be 1982-1-23;
- The game must be windowed;
- The window must be default resolution;
- The window must not be too close to the sides of the screen (~30-40px at most);
- If not running on Windows:
    - Every run should be started from the main menu screen, with every part of the window clearly visible;
    - The window cannot be moved from the position it was when the run was started.

This bot is currently only tested for Papers Please v1.1.67-S. it will NOT work for the latest version of the game, except on macOS (see below).

# macOS (game v1.4.11.124-S)
This fork adds a macOS port for the Steam version of the game. It was only tested on one Apple Silicon Mac with a Retina display, where it obtained the 20 endings and the 13 Steam achievements. The changes were not tested on Windows.

The bot plays the game on screen with the mouse: it does not edit saves or unlock achievements directly. Runs still get stuck sometimes, so keep an eye on them.

## Setup
From the root of the repository, with Python 3.12:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-mac.txt
mkdir -p mac/captures/tas_test
```

In System Settings > Privacy & Security, allow your terminal under **Screen Recording** and **Accessibility**, then restart it. The notes above about language, date format and window also apply.

Back up your saves first: the bot creates new save branches, and the game keeps 5 at most.

## Running
`mac/run_steps.py` plays the steps you give it, without the `main.py` interface. From the main menu, this plays a new game up to ending 1:

```bash
.venv/bin/python mac/run_steps.py --from-menu "run.day1()" "run.day2(ending1=True)" "tas.ending1()"
```

To start from a save, load the day in the game, stop on its newspaper ("Walk to work"), then pass the day with `--resume-day`.

`runs/Completionist.py` gets the achievements `runs/AllEndings.py` does not give: the Impor, Antegria, Arstotzka, Republia, Kolechia and United Federation tokens, and the class 5 apartment.

```bash
# days 4 and 5: Impor and Antegria
.venv/bin/python mac/run_steps.py --scenario Completionist --resume-day 4 "run.partA()"

# days 12 to 30: everything else (use start=N and --resume-day N to resume at day N)
.venv/bin/python mac/run_steps.py --scenario Completionist --resume-day 12 "run.partB(start=12)"
```

If a token is missing in the evening, the run stops before the day is saved, so that day can be replayed. The last scene of day 30 (United Federation token) was completed step by step; its automated version has not been replayed from start to finish yet.

To stop the bot, press Ctrl+C or move the mouse to a corner of the screen.

## If the bot stops reacting
- A macOS dialog over the game blocks every click. `mac/window_check.py` lists the windows covering the game.
- Do not resize the game window, and do not run two bot processes at once: screen capture freezes for both.
- `mac/run_steps.py` saves a picture of the game every 2 seconds in `mac/captures/`. These folders get large and can be deleted.
