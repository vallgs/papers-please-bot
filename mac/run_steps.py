"""Joue une suite d'étapes du scénario AllEndings, sans l'interface Tk.

Exemples :
    # depuis le menu principal : nouvelle partie, jour 1, jour 2 (voie fin 1), fin 1
    .venv/bin/python mac/run_steps.py --from-menu "run.day1()" "run.day2(ending1=True)" "tas.ending1()"

    # le jeu attend sur le journal du jour 2 ("Walk to work") :
    .venv/bin/python mac/run_steps.py --resume-day 2 "run.day2(ending1=True)" "tas.ending1()"

Chaque étape est une expression Python évaluée avec `tas` (moteur) et `run` (scénario).
Arrêt d'urgence : souris dans un coin de l'écran, ou Ctrl+C.
"""

import argparse, json, logging.config, os, sys, threading, time, traceback
from datetime import timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

with open(os.path.join(ROOT, "config", "logging_config.json"), encoding="utf-8") as f:
    logging.config.dictConfig(json.load(f))

import pyautogui as pg
from tas import TAS
import importlib

parser = argparse.ArgumentParser()
start = parser.add_mutually_exclusive_group(required=True)
start.add_argument("--from-menu", action="store_true", help="partir du menu principal (nouvelle partie)")
start.add_argument("--resume-day", type=int, help="le jeu attend sur le journal de ce jour")
parser.add_argument("--scenario", default="AllEndings", help="fichier de runs/ à jouer (AllEndings, Completionist)")
parser.add_argument("steps", nargs="+")
args = parser.parse_args()

OUT = os.path.join(ROOT, "mac", "captures", "run_" + time.strftime("%H%M%S"))
os.makedirs(OUT, exist_ok=True)


def recorder(tas: TAS, stop: threading.Event) -> None:
    i = 0
    while not stop.is_set():
        try:
            tas.winPos.capture().save(os.path.join(OUT, f"{i:04d}.png"))
        except Exception:
            pass
        i += 1
        stop.wait(2)


def main() -> int:
    TAS.SETTINGS["debug"] = True
    tas = TAS()
    run = getattr(importlib.import_module(f"runs.{args.scenario}"), args.scenario)()
    run.tas = tas
    tas.currRun = run
    tas.winPos = TAS.getWinPos()

    stop = threading.Event()
    threading.Thread(target=recorder, args=(tas, stop), daemon=True).start()
    t0 = time.time()
    try:
        if args.from_menu:
            for _ in range(60):  # attendre le menu principal (le ⊗ visible)
                if pg.locate(TAS.CLOSE_BUTTON, tas.getScreen(), confidence=0.9) is not None: break
                time.sleep(0.5)
            else:
                raise RuntimeError("Menu principal introuvable")
            tas.newGame()
        else:
            tas.date = TAS.DAY_1 + timedelta(days=args.resume_day - 1)
            tas.startRun()

        for step in args.steps:
            print(f"ÉTAPE {step} ({time.time() - t0:.0f} s)", flush=True)
            eval(step, {"tas": tas, "run": run, **{k: v for k, v in vars(__import__("runs.AllEndings", fromlist=["*"])).items() if k.endswith("Mode")}})
        print(f"TOUTES LES ÉTAPES TERMINÉES en {time.time() - t0:.0f} s")
        return 0
    except BaseException:
        traceback.print_exc()
        print(f"ARRÊT après {time.time() - t0:.0f} s")
        return 1
    finally:
        stop.set()
        time.sleep(0.3)
        tas.winPos.capture().save(os.path.join(OUT, "fin.png"))
        print("Captures :", OUT)


if __name__ == "__main__":
    sys.exit(main())
