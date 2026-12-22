"""Relance le jeu et charge une sauvegarde : python mac/reload_save.py X [Y]  (coordonnées bot de la case)."""
import sys, time, subprocess
sys.path.insert(0, ".")
x = int(sys.argv[1]); y = int(sys.argv[2]) if len(sys.argv) > 2 else 290
GAME = "PapersPlease.app/Contents/MacOS/PapersPlease"
def gamePids(): return subprocess.run(["pgrep", "-f", GAME], capture_output = True, text = True).stdout.split()
def waitGone(seconds):
    end = time.time() + seconds
    while time.time() < end:
        if not gamePids(): return True
        time.sleep(0.5)
    return not gamePids()
if gamePids():
    subprocess.run(["osascript", "-e", "with timeout of 8 seconds", "-e", 'tell application "PapersPlease" to quit', "-e", "end timeout"])
    if not waitGone(5):  # jeu figé : il ignore la demande de fermeture
        print("jeu figé : fermeture forcée")
        for sig in ("-TERM", "-KILL"):
            for pid in gamePids(): subprocess.run(["kill", sig, pid])
            if waitGone(5): break
time.sleep(3)  # laisse Steam constater la fermeture
subprocess.run(["open", "steam://rungameid/239030"])
end = time.time() + 40
while not gamePids() and time.time() < end: time.sleep(0.5)
if not gamePids(): sys.exit("le jeu ne s'est pas relancé")
time.sleep(8)  # ouverture de la fenêtre
from tas import TAS
from modules.constants.screen import CONTINUE_BUTTON
t = TAS(); t.winPos = TAS.getWinPos()
import numpy as np
from modules.constants.screen import STORY_BUTTON
# l'intro défile avant le menu : on attend une image non noire et immobile pendant 2 s
end = time.time() + 30; prev = None; still = 0
while time.time() < end and still < 4:
    cur = np.asarray(t.getScreen().convert("L")).astype(int)
    still = still + 1 if prev is not None and cur.mean() > 8 and np.abs(cur - prev).mean() < 0.5 else 0
    prev = cur; time.sleep(0.5)
for attempt in range(6):  # juste après le lancement, le menu ignore parfois un clic trop rapide
    menu = np.asarray(t.getScreen().convert("L")).astype(int)
    t.moveTo((STORY_BUTTON[0] - 15, STORY_BUTTON[1])); time.sleep(0.3); t.moveTo(STORY_BUTTON); time.sleep(0.3)
    t.mouseDown(); time.sleep(0.15); t.mouseUp(); time.sleep(1.5)
    if np.abs(np.asarray(t.getScreen().convert("L")).astype(int) - menu).mean() > 10: break
    time.sleep(3)
if "--scroll" in sys.argv:  # remonte la frise des sauvegardes vers les premiers jours
    from modules.constants.screen import DAYS_X, DAYS_Y
    for _ in range(int(sys.argv[sys.argv.index("--scroll") + 1])):
        t.moveTo((DAYS_X[0], DAYS_Y[4])); t.dragTo((DAYS_X[-1], DAYS_Y[4])); time.sleep(0.5)
t.getScreen().save("mac/captures/tas_test/reload_story.png")
t.click((x, y)); time.sleep(0.8)
t.getScreen().crop((340, 150, 815, 550)).save("mac/captures/tas_test/reload_box.png")
if "--continue" in sys.argv:
    t.click(CONTINUE_BUTTON); time.sleep(1.6)
