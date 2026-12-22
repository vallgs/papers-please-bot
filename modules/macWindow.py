import time
"""Fenêtre de Papers, Please sous macOS (Retina compris).

Le bot raisonne dans le repère de la fenêtre Windows d'origine (WINDOW_SIZE = 1156x680) :
zone de jeu de 1140x640 px placée à CONTENT_OFFSET (bordure de 8 px, barre de titre de 31 px).
Mesuré : le ⊗ du menu (closeButton.png) tombe exactement à CLOSE_BUTTON_OFFSET dans ce repère.

Sur Mac :
- la capture se fait en pixels physiques via Quartz (fenêtre seule, sans ce qui la recouvre),
  puis la zone de jeu est recollée dans un cadre 1156x680 au même endroit que sous Windows ;
- la souris (pyautogui) travaille en points : 1 point = `scale` pixels (2 sur Retina).
La position de la fenêtre est relue à chaque appel, donc la déplacer ne casse rien.
"""

import glob, os, re, threading

import numpy as np
import Quartz
from AppKit import NSRunningApplication, NSApplicationActivateIgnoringOtherApps
from PIL import Image

from modules.constants.screen import WINDOW_SIZE

GAME_OWNER     = "PapersPlease"
GAME_SIZE_PX   = (1140, 640)   # 570x320 du jeu, x2
CONTENT_OFFSET = (8, 31)       # position de la zone de jeu dans le repère Windows du bot
SNAP_TOLERANCE = 2             # écart max (par canal, à l'écran) pour recaler sur une couleur connue

# pyobjc charge les fonctions Quartz à leur premier usage, ce qui n'est pas sûr entre threads
# (KeyError observé quand deux threads capturent en même temps) : on les charge toutes ici.
for _name in (
    "CGBitmapContextCreate", "CGBitmapContextGetData", "CGColorSpaceCreateWithName", "CGContextDrawImage",
    "CGContextSetInterpolationQuality", "CGDataProviderCreateWithData", "CGImageCreate", "CGImageGetColorSpace",
    "CGImageGetHeight", "CGImageGetWidth", "CGPreflightScreenCaptureAccess", "CGRectMake", "CGRectNull",
    "CGWindowListCopyWindowInfo", "CGWindowListCreateDescriptionFromArray", "CGWindowListCreateImage",
    "kCGBitmapByteOrder32Big", "kCGColorSpaceSRGB", "kCGImageAlphaNoneSkipLast", "kCGInterpolationNone",
    "kCGNullWindowID", "kCGRenderingIntentDefault", "kCGWindowImageBoundsIgnoreFraming",
    "kCGWindowListExcludeDesktopElements", "kCGWindowListOptionIncludingWindow", "kCGWindowListOptionOnScreenOnly",
):
    getattr(Quartz, _name)

try:
    import ScreenCaptureKit as SCK
except ImportError:
    SCK = None
_SCK_LOCK = threading.Lock()


def _sckCall(start, timeout = 5.0):
    """Appelle une API ScreenCaptureKit à rappel et attend son résultat."""
    box = {}; done = threading.Event()
    def cb(result, error):  # doit renvoyer None (bloc void côté Objective-C)
        box["r"] = result; box["e"] = error; done.set()
    start(cb)
    if not done.wait(timeout): raise RuntimeError("ScreenCaptureKit ne répond pas")
    if box["e"] is not None or box["r"] is None: raise RuntimeError(f"ScreenCaptureKit : {box['e']}")
    return box["r"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BYTE_ORDER = Quartz.kCGImageAlphaNoneSkipLast | Quartz.kCGBitmapByteOrder32Big


class MacWindowError(Exception):
    pass


def knownColors() -> np.ndarray:
    """Couleurs exactes que le bot compare : celles des images de assets/ et celles écrites dans le code."""
    known = set()
    for f in glob.glob(os.path.join(ROOT, "assets", "**", "*.png"), recursive = True):
        a = np.asarray(Image.open(f).convert("RGB")).reshape(-1, 3)
        known |= set(map(tuple, np.unique(a, axis = 0).tolist()))
    sources = [os.path.join(ROOT, "tas.py")] + glob.glob(os.path.join(ROOT, "modules", "**", "*.py"), recursive = True) \
            + glob.glob(os.path.join(ROOT, "runs", "*.py"))
    for f in sources:
        with open(f, encoding = "utf-8") as fh:
            for m in re.finditer(r"\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", fh.read()):
                c = tuple(int(x) for x in m.groups())
                if max(c) <= 255: known.add(c)
    return np.array(sorted(known), dtype = np.uint8)


class ColorSnapper:
    """Annule la conversion de couleurs de macOS pour les couleurs que le bot connaît.

    Le serveur de fenêtres convertit l'image sRGB du jeu vers le profil de l'écran (Display P3),
    en 8 bits : la conversion inverse n'est pas exacte (écarts de ±1, et plusieurs couleurs du
    jeu tombent sur la même valeur à l'écran). On calcule donc où chaque couleur connue tombe à
    l'écran, et tout pixel capturé à SNAP_TOLERANCE près est ramené exactement à cette couleur.
    Les autres pixels gardent la conversion approchée vers sRGB.
    """

    def __init__(self, displayColorSpace):
        self.known = knownColors()
        n = len(self.known)
        src = np.zeros((1, n, 4), np.uint8); src[0, :, :3] = self.known
        onScreen = drawInto(src, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB), displayColorSpace)[0, :, :3]

        # table : valeur à l'écran (24 bits) -> indice de couleur connue (-1 : aucune)
        self.lut = np.full(1 << 24, -1, np.int16)
        r = SNAP_TOLERANCE
        offsets = [(a, b, c) for a in range(-r, r + 1) for b in range(-r, r + 1) for c in range(-r, r + 1)]
        offsets.sort(key = lambda o: -max(map(abs, o)))  # les plus proches écrasent les plus lointains
        base = onScreen.astype(np.int32); idx = np.arange(n, dtype = np.int16)
        for o in offsets:
            p = base + o
            ok = ((p >= 0) & (p <= 255)).all(1)
            self.lut[(p[ok, 0] << 16) | (p[ok, 1] << 8) | p[ok, 2]] = idx[ok]

    def apply(self, rawRGB: np.ndarray, approxRGB: np.ndarray) -> np.ndarray:
        key = (rawRGB[..., 0].astype(np.int32) << 16) | (rawRGB[..., 1].astype(np.int32) << 8) | rawRGB[..., 2]
        hit = self.lut[key]
        out = approxRGB.copy()
        mask = hit >= 0
        out[mask] = self.known[hit[mask]]
        return out


def drawInto(rgbx: np.ndarray, srcSpace, dstSpace) -> np.ndarray:
    """Dessine une image RGBX (h, w, 4) étiquetée srcSpace dans un contexte dstSpace (conversion ColorSync)."""
    h, w = rgbx.shape[:2]
    prov = Quartz.CGDataProviderCreateWithData(None, rgbx.tobytes(), w * h * 4, None)
    img = Quartz.CGImageCreate(w, h, 8, 32, w * 4, srcSpace, BYTE_ORDER, prov, None, False, Quartz.kCGRenderingIntentDefault)
    return drawImage(img, dstSpace)


def drawImage(cg, dstSpace) -> np.ndarray:
    w, h = Quartz.CGImageGetWidth(cg), Quartz.CGImageGetHeight(cg)
    ctx = Quartz.CGBitmapContextCreate(None, w, h, 8, w * 4, dstSpace, BYTE_ORDER)
    Quartz.CGContextSetInterpolationQuality(ctx, Quartz.kCGInterpolationNone)
    Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, w, h), cg)
    return np.frombuffer(Quartz.CGBitmapContextGetData(ctx).as_buffer(w * h * 4), np.uint8).reshape(h, w, 4).copy()


class MacWindow:
    def __init__(self, windowId: int, pid: int):
        self.windowId = windowId
        self.pid      = pid

    @staticmethod
    def find() -> "MacWindow":
        if not Quartz.CGPreflightScreenCaptureAccess():
            raise MacWindowError("Permission « Enregistrement de l'écran » manquante")

        infos = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID,
        )
        best = None
        for w in infos:
            if w.get("kCGWindowOwnerName") != GAME_OWNER or w.get("kCGWindowLayer", 0) != 0:
                continue
            b = w["kCGWindowBounds"]
            if best is None or b["Width"] * b["Height"] > best[2]:
                best = (int(w["kCGWindowNumber"]), int(w["kCGWindowOwnerPID"]), b["Width"] * b["Height"])
        if best is None:
            raise MacWindowError('Aucune fenêtre "PapersPlease" visible (jeu lancé, fenêtré, sur ce bureau ?)')

        win = MacWindow(best[0], best[1])
        win.geometry()  # vérifie taille et échelle tout de suite
        return win

    def activate(self) -> None:
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(self.pid)
        if app is not None:
            app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)

    def bounds(self) -> tuple[float, float, float, float]:
        """(x, y, largeur, hauteur) de la fenêtre en points, barre de titre comprise."""
        desc = Quartz.CGWindowListCreateDescriptionFromArray([self.windowId])
        if not desc:
            raise MacWindowError("La fenêtre du jeu a disparu")
        b = desc[0]["kCGWindowBounds"]
        return b["X"], b["Y"], b["Width"], b["Height"]

    def geometry(self) -> tuple[float, float, float, float]:
        """(x, y) du coin haut-gauche de la zone de jeu en points, échelle px/point, barre de titre en points."""
        x, y, w, h = self.bounds()
        scale = GAME_SIZE_PX[0] / w
        titleBar = h - GAME_SIZE_PX[1] / scale
        if abs(scale - round(scale)) > 0.01 or titleBar < 0:
            raise MacWindowError(
                f"Taille de fenêtre inattendue : {w:g}x{h:g} points. Il faut le mode fenêtré "
                f"à la résolution par défaut (zone de jeu de {GAME_SIZE_PX[0]}x{GAME_SIZE_PX[1]} px)."
            )
        return x, y + titleBar, round(scale), titleBar

    def capture(self) -> Image.Image:
        """Capture de la fenêtre (pixels physiques, barre de titre comprise), couleurs exactes du jeu.

        ScreenCaptureKit lit la fenêtre avant la conversion vers le profil de l'écran : on obtient les
        pixels sRGB exacts du jeu. Sinon (macOS < 14, module absent), repli sur l'ancienne capture."""
        if SCK is not None:
            # ScreenCaptureKit peut décrocher quelques secondes (veille de l'écran, alerte système…) :
            # on réessaie jusqu'à 2 min en recréant le filtre, au lieu d'arrêter la partie.
            deadline = time.time() + 120
            while True:
                try:
                    if getattr(self, "sckFailed", False):
                        print("ScreenCaptureKit répond de nouveau")
                        self.sckFailed = False
                    return self.captureSCK()
                except MacWindowError:
                    raise
                except Exception as e:
                    if not getattr(self, "sckFailed", False):
                        self.sckFailed = True
                        print(f"ScreenCaptureKit ne répond plus ({e!r}), nouvel essai…")
                    self.sckFilter = None
                    if time.time() > deadline: break
                    time.sleep(1)
        deadline = time.time() + 60
        while True:
            try:
                return self.captureLegacy()
            except MacWindowError:
                if time.time() > deadline: raise
                time.sleep(1)

    def captureSCK(self) -> Image.Image:
        with _SCK_LOCK:
            if getattr(self, "sckFilter", None) is None:
                content = _sckCall(lambda cb: SCK.SCShareableContent
                    .getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(True, True, cb))
                wins = [w for w in content.windows() if w.windowID() == self.windowId]
                if not wins: raise RuntimeError("fenêtre absente de ScreenCaptureKit")
                self.sckFilter = SCK.SCContentFilter.alloc().initWithDesktopIndependentWindow_(wins[0])
            _, _, w, h = self.bounds()
            cfg = SCK.SCStreamConfiguration.alloc().init()
            cfg.setWidth_(round(w * 2)); cfg.setHeight_(round(h * 2))  # Retina 2x (vérifié dans getScreen)
            cfg.setColorSpaceName_(Quartz.kCGColorSpaceSRGB)
            cfg.setShowsCursor_(False)
            cg = _sckCall(lambda cb: SCK.SCScreenshotManager
                .captureImageWithFilter_configuration_completionHandler_(self.sckFilter, cfg, cb))
        return Image.fromarray(drawImage(cg, Quartz.CGImageGetColorSpace(cg))[..., :3])

    def captureLegacy(self) -> Image.Image:
        """Ancienne capture (CGWindowListCreateImage) : couleurs converties par l'écran, recalées par ColorSnapper."""
        cg = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, self.windowId,
            Quartz.kCGWindowImageBoundsIgnoreFraming,
        )
        if cg is None:
            raise MacWindowError("Capture impossible (permission « Enregistrement de l'écran » ?)")
        # La capture est dans le profil couleur de l'écran (Display P3 sur ce Mac), alors que le jeu
        # et les images de référence du bot sont en sRGB, et que le bot compare souvent les pixels
        # exactement : voir ColorSnapper.
        displaySpace = Quartz.CGImageGetColorSpace(cg)
        raw = drawImage(cg, displaySpace)[..., :3]  # octets tels qu'à l'écran
        approx = drawImage(cg, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB))[..., :3]
        if getattr(self, "snapper", None) is None:
            self.snapper = ColorSnapper(displaySpace)
        return Image.fromarray(self.snapper.apply(raw, approx))

    def getScreen(self) -> Image.Image:
        """Capture dans le repère du bot (WINDOW_SIZE), comme ImageGrab sur la fenêtre Windows."""
        _, _, scale, titleBar = self.geometry()
        raw = self.capture()
        top = round(titleBar * scale)
        game = raw.crop((0, top, GAME_SIZE_PX[0], top + GAME_SIZE_PX[1]))
        if game.size != GAME_SIZE_PX:
            raise MacWindowError(f"Zone de jeu capturée de taille {game.size}, attendu {GAME_SIZE_PX}")
        frame = Image.new("RGB", WINDOW_SIZE)
        frame.paste(game, CONTENT_OFFSET)
        return frame

    def toScreenPoints(self, x: int, y: int) -> tuple[int, int]:
        """Point du repère du bot -> point écran (unités de pyautogui)."""
        gx, gy, scale, _ = self.geometry()
        return (
            round(gx + (x - CONTENT_OFFSET[0]) / scale),
            round(gy + (y - CONTENT_OFFSET[1]) / scale),
        )
