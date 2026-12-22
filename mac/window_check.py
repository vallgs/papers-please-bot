"""Une fenêtre (boîte de dialogue macOS...) couvre-t-elle le jeu ? Elle bloquerait tous les clics."""
import Quartz as Q

def obstacles():
    game, over = None, []
    for w in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID):
        b = w["kCGWindowBounds"]; x, y, l, h = (b[k] for k in ("X", "Y", "Width", "Height"))
        name = w.get("kCGWindowOwnerName")
        if name == "PapersPlease" and h > 200: game = (x, y, l, h); continue
        if 0 < w["kCGWindowLayer"] < 20 and w.get("kCGWindowAlpha", 1) > 0: over.append((name, x, y, l, h))
    if game is None: return None
    gx, gy, gl, gh = game
    return [o for o in over if o[1] < gx + gl and o[1] + o[3] > gx and o[2] < gy + gh and o[2] + o[4] > gy]

if __name__ == "__main__": print(obstacles())
