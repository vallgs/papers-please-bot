"""Test Mac/Retina : trouve la fenêtre de Papers, Please, mesure l'échelle et sauvegarde des captures.

Lecture seule : ne bouge pas la souris, ne clique pas, ne touche à aucun fichier du jeu.

Lancement (depuis Terminal, le jeu ouvert au menu principal, fenêtré) :
    cd papers-please-tasbot
    .venv/bin/python mac/test_capture.py

Résultat : un rapport dans le terminal + des PNG dans mac/captures/<horodatage>/.
"""

import ctypes
import ctypes.util
import json
import os
import sys
import time

import Quartz
from AppKit import NSScreen
from PIL import Image, ImageGrab
import pyautogui as pg

HERE = os.path.dirname(os.path.abspath(__file__))
OWNERS_TO_IGNORE = ("terminal", "iterm", "claude", "code", "finder")
TAS_WINDOW_SIZE = (1156, 680)  # modules/constants/screen.py (mesuré sur Windows, bordures comprises)
MIN_EDGE_MARGIN = 40           # recommandation du README


def check_permissions() -> dict:
    screen_ok = bool(Quartz.CGPreflightScreenCaptureAccess())
    lib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
    lib.AXIsProcessTrusted.restype = ctypes.c_bool
    ax_ok = bool(lib.AXIsProcessTrusted())
    return {"enregistrement_ecran": screen_ok, "accessibilite": ax_ok}


def find_game_window() -> dict | None:
    infos = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID,
    )
    candidates = []
    for w in infos:
        owner = str(w.get("kCGWindowOwnerName", ""))
        name = str(w.get("kCGWindowName", "") or "")
        key = owner.lower().replace(" ", "").replace(",", "")
        if "papersplease" not in key or any(o in owner.lower() for o in OWNERS_TO_IGNORE):
            continue
        if w.get("kCGWindowLayer", 0) != 0:
            continue
        b = w["kCGWindowBounds"]
        candidates.append({
            "owner": owner, "name": name, "pid": int(w["kCGWindowOwnerPID"]),
            "id": int(w["kCGWindowNumber"]),
            "x": int(b["X"]), "y": int(b["Y"]), "w": int(b["Width"]), "h": int(b["Height"]),
        })
    if not candidates:
        return None
    return max(candidates, key=lambda c: c["w"] * c["h"])


def capture_window_only(win_id: int) -> Image.Image | None:
    """Capture de la fenêtre seule (sans ce qui la recouvre), en pixels physiques."""
    cg = Quartz.CGWindowListCreateImage(
        Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, win_id,
        Quartz.kCGWindowImageBoundsIgnoreFraming,
    )
    if cg is None:
        return None
    w, h = Quartz.CGImageGetWidth(cg), Quartz.CGImageGetHeight(cg)
    bpr = Quartz.CGImageGetBytesPerRow(cg)
    data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(cg))
    return Image.frombuffer("RGBA", (w, h), bytes(data), "raw", "BGRA", bpr, 1).convert("RGB")


def main() -> int:
    out_dir = os.path.join(HERE, "captures", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    report: dict = {}

    perms = check_permissions()
    report["permissions"] = perms
    print("Permissions :", perms)
    if not perms["enregistrement_ecran"]:
        Quartz.CGRequestScreenCaptureAccess()  # ajoute l'app dans Réglages > Enregistrement de l'écran
        print("!! Permission « Enregistrement de l'écran » manquante pour l'app qui lance ce script.\n"
              "   Réglages Système > Confidentialité et sécurité > Enregistrement de l'écran : activer l'app,\n"
              "   la quitter (Cmd+Q) et la rouvrir, puis relancer ce test.")
        _dump(report, out_dir)
        return 2

    screen = NSScreen.mainScreen()
    scale = float(screen.backingScaleFactor())
    frame = screen.frame()
    pts = (int(frame.size.width), int(frame.size.height))
    pg_size = tuple(pg.size())
    full = ImageGrab.grab()  # écran entier, sans bbox : pixels physiques
    full.save(os.path.join(out_dir, "1_ecran_entier.png"))
    measured_scale = full.size[0] / pg_size[0]
    report["ecran"] = {"points": pts, "pyautogui_size": pg_size, "capture_px": full.size,
                       "backingScaleFactor": scale, "echelle_mesuree": measured_scale}
    print(f"Écran : {pts[0]}x{pts[1]} points, capture {full.size[0]}x{full.size[1]} px "
          f"-> échelle {measured_scale:g} (macOS dit {scale:g})")
    print(f"pyautogui travaille en {pg_size[0]}x{pg_size[1]} (points) : "
          f"toute coordonnée lue sur une capture doit être divisée par {measured_scale:g}.")

    win = find_game_window()
    if win is None:
        print("!! Fenêtre de Papers, Please introuvable (jeu lancé ? même bureau/Space ? permission écran ?).")
        report["fenetre"] = None
        _dump(report, out_dir)
        return 1
    report["fenetre"] = win
    print(f"Fenêtre : '{win['owner']}' / '{win['name']}' à ({win['x']},{win['y']}), "
          f"{win['w']}x{win['h']} points (barre de titre comprise)")

    sw, sh = pts
    margins = {"gauche": win["x"], "haut": win["y"],
               "droite": sw - (win["x"] + win["w"]), "bas": sh - (win["y"] + win["h"])}
    report["marges_points"] = margins
    bad = [k for k, v in margins.items() if v < MIN_EDGE_MARGIN]
    print("Marges aux bords :", margins, "OK" if not bad else f"-> trop près : {bad}")

    # A. Recadrage de l'écran entier : pixels physiques, aucun rééchantillonnage
    s = measured_scale
    crop = full.crop((round(win["x"] * s), round(win["y"] * s),
                      round((win["x"] + win["w"]) * s), round((win["y"] + win["h"]) * s)))
    crop.save(os.path.join(out_dir, "2_fenetre_pixels_physiques.png"))

    # B. Ce que fait le bot aujourd'hui : ImageGrab avec bbox en points
    #    (Pillow réduit alors l'image à la taille en points, avec lissage)
    bbox = (win["x"], win["y"], win["x"] + win["w"], win["y"] + win["h"])
    grab_bbox = ImageGrab.grab(bbox)
    grab_bbox.save(os.path.join(out_dir, "3_fenetre_bbox_pillow.png"))

    # C. Réduction propre en points (plus proche voisin : garde les pixels nets)
    nearest = crop.resize((win["w"], win["h"]), Image.NEAREST)
    nearest.save(os.path.join(out_dir, "4_fenetre_points_nearest.png"))

    # D. Fenêtre seule via Quartz (insensible aux fenêtres par-dessus)
    only = capture_window_only(win["id"])
    if only is not None:
        only.save(os.path.join(out_dir, "5_fenetre_seule_quartz.png"))

    report["captures_px"] = {
        "pixels_physiques": crop.size, "bbox_pillow": grab_bbox.size,
        "points_nearest": nearest.size, "quartz": only.size if only else None,
    }
    print("Tailles :", report["captures_px"])
    print(f"Le bot attend une zone de {TAS_WINDOW_SIZE[0]}x{TAS_WINDOW_SIZE[1]} "
          "(fenêtre Windows avec bordures) : écart à recalibrer à l'étape suivante.")

    _dump(report, out_dir)
    print(f"\nCaptures et rapport : {out_dir}")
    return 0


def _dump(report: dict, out_dir: str) -> None:
    with open(os.path.join(out_dir, "rapport.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=str)


if __name__ == "__main__":
    sys.exit(main())
