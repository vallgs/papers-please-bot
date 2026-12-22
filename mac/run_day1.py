"""Joue uniquement le jour 1 du scénario AllEndings, sans l'interface Tk.

Le jeu doit être au menu principal, fenêtré. Pour arrêter en urgence : envoyer la souris
dans un coin de l'écran (sécurité pyautogui) ou Ctrl+C.

    .venv/bin/python mac/run_day1.py               # depuis le menu principal
    .venv/bin/python mac/run_day1.py --from-intro  # partie déjà lancée, dans l'intro
"""

import json, logging.config, os, sys, threading, time, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

with open(os.path.join(ROOT, "config", "logging_config.json"), encoding="utf-8") as f:
    logging.config.dictConfig(json.load(f))

from tas import TAS
from runs.AllEndings import AllEndings

OUT = os.path.join(ROOT, "mac", "captures", "day1_" + time.strftime("%H%M%S"))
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
    run = AllEndings()
    run.tas = tas
    tas.currRun = run
    tas.winPos = TAS.getWinPos()

    stop = threading.Event()
    threading.Thread(target=recorder, args=(tas, stop), daemon=True).start()
    t0 = time.time()
    try:
        if "--in-booth" in sys.argv:     # jour 1 déjà commencé, premier entrant au guichet
            tas.date = TAS.DAY_1
            tas.startRun()
            tas.daySetup = lambda: (tas.person.reset(), setattr(tas, "checkDayEnd", False),
                                    setattr(tas, "allowWrongWeight", False), setattr(tas, "doConfiscate", True),
                                    setattr(tas, "shutter", False), setattr(tas, "wanted", []))
        elif "--from-intro" in sys.argv:   # partie déjà lancée, on est dans l'intro
            tas.date = TAS.DAY_1
            tas.startRun()
            tas.skipIntro()
            time.sleep(1.6)
        else:
            import pyautogui as pg
            for _ in range(60):  # attendre la fin de l'animation du titre (le ⊗ du menu visible)
                if pg.locate(TAS.CLOSE_BUTTON, tas.getScreen(), confidence = 0.9) is not None: break
                time.sleep(0.5)
            else:
                raise RuntimeError("Menu principal introuvable")
            tas.newGame()
        run.day1()
        print(f"JOUR 1 TERMINÉ en {time.time() - t0:.0f} s")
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
