"""Gestes unitaires sur l'écran des sauvegardes, bot arrêté : grid.py shot:nom click:x,y drag:x,y,x2,y2 scroll:n wait:s"""
import sys, time; sys.path.insert(0, ".")
from tas import TAS
t = TAS(); t.winPos = TAS.getWinPos()
for a in sys.argv[1:]:
    k, v = a.split(":")
    if k == "shot": t.getScreen().save(f"mac/captures/tas_test/{v}.png")
    elif k == "wait": time.sleep(float(v))
    elif k == "move": t.moveTo(tuple(map(int, v.split(","))))
    elif k == "click":
        t.moveTo(tuple(map(int, v.split(",")))); time.sleep(.2); t.mouseDown(); time.sleep(.12); t.mouseUp(); time.sleep(.8)
    elif k == "down": t.moveTo(tuple(map(int, v.split(",")))); time.sleep(.2); t.mouseDown()
    elif k == "up": t.mouseUp()
    elif k == "drag":
        x, y, x2, y2 = map(int, v.split(",")); t.moveTo((x, y)); t.dragTo((x2, y2)); time.sleep(.6)
    elif k == "scroll":
        for _ in range(int(v)): t.moveTo((60, 530)); t.dragTo((1040, 530)); time.sleep(.5)
