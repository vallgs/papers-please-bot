# MIT License
#
# Copyright (c) 2024 Amari Calipso, Bryan Allaire
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

# **TODO**
# - skip end menu fade on endings
# - check for end of day via day duration instead of using sleep button
# - figure out occasional parsing errors in transcription and text recognition rare bugs
# - make methods to handle special encounters in different ways
# - maybe make a simple scripting language for runs
# - ~~linux compatibility~~ (technically done but not quite. also not tested)

from PIL               import ImageGrab, ImageFont, Image
from pathlib           import Path
from deskew            import determine_skew
from datetime          import date, timedelta
from skimage.color     import rgb2gray
from skimage.transform import rotate
from typing            import Callable, ClassVar, Type, TYPE_CHECKING
import platform, time, os, math, pyautogui as pg, numpy as np

from modules.constants.delays import *
from modules.constants.screen import *
from modules.constants.other  import *
from modules.utils            import *

from modules.textRecognition          import STATIC_OBJ, parseText, digitCheck, digitLength
from modules.faceRecognition          import Face
from modules.transcription            import Transcription
from modules.person                   import Person
from modules.documentStack            import DocumentStack, TASException
from modules.documents.document       import Document, BaseDocument
from modules.documents.entryTicket    import EntryTicket
from modules.documents.entryPermit    import EntryPermit
from modules.documents.workPass       import WorkPass
from modules.documents.diplomaticAuth import DiplomaticAuth
from modules.documents.arstotzkanID   import ArstotzkanID
from modules.documents.idSupplement   import IDSupplement
from modules.documents.grantOfAsylum  import GrantOfAsylum
from modules.documents.accessPermit   import AccessPermit
from modules.documents.vaxCert        import VaxCert
from modules.documents.passport       import (
    City, Nation, Sex, PassportData, PassportType, Passport
)

import logging

logger = logging.getLogger('tas.' + __name__)

WINDOWS = platform.system() == "Windows"
MAC     = platform.system() == "Darwin"
if WINDOWS:
    import win32gui
elif MAC:
    from modules.macWindow import MacWindow

if TYPE_CHECKING:
    from modules.run import Run

class TAS:
    SETTINGS: ClassVar[dict] = {
        "debug": True
    }

    DAY3_PICTURE_CHECK: ClassVar[bool]      = False
    DAY4_PICTURE_CHECK: ClassVar[bool]      = True
    ID_CHECK: ClassVar[bool]                = True
    APPEARANCE_HEIGHT_CHECK: ClassVar[bool] = True

    # this is *really* slow, and wanted criminals don't happen that often,
    # so i'm keeping this off. it's not fully tested so enable at your own risk
    WANTED_CHECK: ClassVar[bool] = False

    PROGRAM_DIR: ClassVar[str] = str(Path(__file__).parent.absolute())
    RUNS_DIR: ClassVar[str]    = os.path.join(PROGRAM_DIR, "runs")
    ASSETS: ClassVar[str]      = os.path.join(PROGRAM_DIR, "assets")

    DAY_1: ClassVar[date]  = date(1982, 11, 23) # beginning
    DAY_2: ClassVar[date]  = date(1982, 11, 24) # we start actually checking documents
    DAY_3: ClassVar[date]  = date(1982, 11, 25) # needed for DAY3_PICTURE_CHECK
    DAY_5: ClassVar[date]  = date(1982, 11, 27) # detain
    DAY_7: ClassVar[date]  = date(1982, 11, 29) # search all kolechians
    DAY_11: ClassVar[date] = date(1982, 12,  3) # seal forgeries start appearing
    DAY_14: ClassVar[date] = date(1982, 12,  6) # wanted criminals
    DAY_18: ClassVar[date] = date(1982, 12, 10) # reason of denial stamp (ugh)
    DAY_19: ClassVar[date] = date(1982, 12, 11) # no entry from impor
    DAY_20: ClassVar[date] = date(1982, 12, 12) # poison
    DAY_24: ClassVar[date] = date(1982, 12, 16) # confiscate all altan district passports
    DAY_25: ClassVar[date] = date(1982, 12, 17) # no entry from united federation
    DAY_27: ClassVar[date] = date(1982, 12, 19) # rulebook changes
    DAY_28: ClassVar[date] = date(1982, 12, 20) # confiscate all arstotzkan passports
    DAY_29: ClassVar[date] = date(1982, 12, 21) # you can now confiscate and keep obristan passports

    DOCUMENTS: ClassVar[list[Type[Document]]]          = None
    MOA_SEALS: ClassVar[tuple[Image.Image, ...]]       = None
    PASSPORT_TYPES: ClassVar[tuple[PassportType, ...]] = None

    NEXT_BUBBLE: ClassVar[np.ndarray]            = None
    MATCHING_DATA: ClassVar[Image.Image]         = None
    MATCHING_DATA_LINES: ClassVar[Image.Image]   = None
    VISA_SLIP: ClassVar[Image.Image]             = None
    WEIGHT_BG: ClassVar[np.ndarray]              = None
    WEIGHT_FILTER: ClassVar[np.ndarray]          = None
    BUTTONS: ClassVar[dict[str, Image.Image]]    = None
    DOLLAR_SIGN: ClassVar[Image.Image]           = None
    WANTED_CRIMINALS: ClassVar[Image.Image]      = None
    NO_CORRELATION: ClassVar[Image.Image]        = None
    SCREW: ClassVar[Image.Image]                 = None
    WIRES: ClassVar[Image.Image]                 = None
    TRANQ_GUN_KEYHOLE: ClassVar[Image.Image]     = None
    SNIPER_KEYHOLE: ClassVar[Image.Image]        = None
    DARTS: ClassVar[Image.Image]                 = None
    BULLETS: ClassVar[Image.Image]               = None
    SEIZURE_SLIP: ClassVar[Image.Image]          = None
    TICKS: ClassVar[dict[str, Image.Image]]      = None
    GIVE_BANNER: ClassVar[Image.Image]           = None
    PASSPORT_KORDON_KALLO: ClassVar[Image.Image] = None
    CLOSE_BUTTON: ClassVar[Image.Image]          = None

    SEX_F_GENERIC: ClassVar[np.ndarray]  = None
    SEX_M_OBRISTAN: ClassVar[np.ndarray] = None

    FONTS: ClassVar[dict[str, ImageFont.FreeTypeFont | dict[str, np.ndarray]]] = None
    NAMES: ClassVar[dict[str, dict[Sex, set[str]]]]                            = None

    checkDayEnd: bool
    allowWrongWeight: bool
    wrongWeight: bool
    skipReason: bool
    needId: bool
    newData: bool
    poison: bool
    doConfiscate: bool
    confiscate: bool
    detain: bool
    skipGive: bool
    needObri: int
    shutter: bool
    sTime: float | None
    endingsTime: dict[int, float]
    lastGiveArea: np.ndarray | None
    wanted: list[tuple[int, int]]
    currRun: "Run"

    person:        Person
    documentStack: DocumentStack
    transcription: Transcription

    def __init__(self):
        pg.useImageNotFoundException(False)
        pg.PAUSE = 0.05

        if WINDOWS: self.hwnd   = None
        else:       self.winPos = None  # sur Mac : un MacWindow

        self.mouseHeld = False

        self.checkDayEnd = False

        self.allowWrongWeight = False
        self.wrongWeight      = False

        self.skipReason = False

        # TODO this system needs further testing but in the AllEndings run
        # this can only happen in days 25 and 27, and has an approximately
        # 0.6% chance of happening with every entrant
        self.needId  = False
        self.newData = True

        self.poison       = False
        self.doConfiscate = True
        self.confiscate   = False
        self.detain       = False

        self.skipGive = False
        self.needObri = 0

        self.shutter      = False
        self.lastGiveArea = None
        self.date         = None

        self.sTime       = None
        self.endingsTime = {}

        self.wanted = []

        self.currRun = None

        self.person        = Person()
        self.documentStack = DocumentStack(self)
        self.transcription = Transcription(self)

        logger.info("Preparing generic assets...")
        TAS.NEXT_BUBBLE = np.asarray(Image.open(
            os.path.join(TAS.ASSETS, "nextBubble.png")
        ).convert("RGB"))
        if MAC:
            TAS.MAC_NEXT_BUBBLE = Image.open(os.path.join(TAS.ASSETS, "mac", "nextBubble.png")).convert("RGB")

        TAS.MATCHING_DATA = Image.open(
            os.path.join(TAS.ASSETS, "matchingData.png")
        ).convert("RGB")
        TAS.MATCHING_DATA_LINES = Image.open(
            os.path.join(TAS.ASSETS, "matchingDataLines.png")
        ).convert("RGB")
        TAS.NO_CORRELATION = Image.open(
            os.path.join(TAS.ASSETS, "noCorrelation.png")
        ).convert("RGB")

        TAS.VISA_SLIP = np.asarray(doubleImage(Image.open(
            os.path.join(TAS.ASSETS, "papers", "VisaSlipInner.png")
        ).convert("RGB")))
        TAS.SEIZURE_SLIP = np.asarray(doubleImage(Image.open(
            os.path.join(TAS.ASSETS, "papers", "SeizureSlipInner.png")
        ).convert("RGB")))

        weightBg = Image.open(
            os.path.join(TAS.ASSETS, "weightBG.png")
        ).convert("RGB")
        weightFilter = weightBg.copy()
        weightFilter.paste((255, 255, 255), (0, 0) + weightFilter.size)
        TAS.WEIGHT_BG = np.asarray(weightBg)
        TAS.WEIGHT_FILTER = weightFilter

        TAS.DOLLAR_SIGN = Image.open(
            os.path.join(TAS.ASSETS, "dollarSign.png")
        ).convert("RGB")
        TAS.WANTED_CRIMINALS = Image.open(
            os.path.join(TAS.ASSETS, "wantedCriminals.png")
        ).convert("RGB")
        TAS.SCREW = Image.open(
            os.path.join(TAS.ASSETS, "screw.png")
        ).convert("RGB")
        TAS.WIRES = Image.open(
            os.path.join(TAS.ASSETS, "wires.png")
        ).convert("RGB")
        TAS.TRANQ_GUN_KEYHOLE = Image.open(
            os.path.join(TAS.ASSETS, "tranqGunKeyHole.png")
        ).convert("RGB")
        TAS.SNIPER_KEYHOLE = Image.open(
            os.path.join(TAS.ASSETS, "sniperKeyHole.png")
        ).convert("RGB")
        TAS.DARTS = Image.open(
            os.path.join(TAS.ASSETS, "darts.png")
        ).convert("RGB")
        TAS.BULLETS = Image.open(
            os.path.join(TAS.ASSETS, "bullets.png")
        ).convert("RGB")
        TAS.GIVE_BANNER = Image.open(
            os.path.join(TAS.ASSETS, "give.png")
        ).convert("RGB")
        TAS.PASSPORT_KORDON_KALLO = Image.open(
            os.path.join(TAS.ASSETS, "passportKordonKallo.png")
        ).convert("RGB")
        TAS.CLOSE_BUTTON = Image.open(
            os.path.join(TAS.ASSETS, "closeButton.png")
        ).convert("RGB")

        sealsPath = os.path.join(TAS.ASSETS, "sealsMOA")
        TAS.MOA_SEALS = tuple(
            Image.open(os.path.join(sealsPath, file)).convert("RGB")
            for file in os.listdir(sealsPath)
        )

        buttonsPath = os.path.join(TAS.ASSETS, "buttons")
        TAS.BUTTONS = {
            file.split(".")[0]: Image.open(os.path.join(buttonsPath, file)).convert("RGB")
            for file in os.listdir(buttonsPath)
        }

        ticksPath = os.path.join(TAS.ASSETS, "ticks")
        TAS.TICKS = {
            file.split(".")[0]: Image.open(os.path.join(ticksPath, file)).convert("RGB")
            for file in os.listdir(ticksPath)
        }

        # just the first two i got while taking screenshots
        # obristan needs different texture cause the passport has different text and bg colors
        TAS.SEX_F_GENERIC = np.asarray(Image.open(
            os.path.join(TAS.ASSETS, "passports", "sex", "f.png")
        ).convert("RGB"))
        TAS.SEX_M_OBRISTAN = np.asarray(Image.open(
            os.path.join(TAS.ASSETS, "passports", "sex", "m_obristan.png")
        ).convert("RGB"))

        TAS.FONTS = {
            "bm-mini": ImageFont.truetype(
                os.path.join(TAS.ASSETS, "fonts", "BMmini.TTF"),
                size = 16
            ),
            "mini-kylie": ImageFont.truetype(
                os.path.join(TAS.ASSETS, "fonts", "MiniKylie.ttf"),
                size = 16
            ),
            "04b03": ImageFont.truetype(
                os.path.join(TAS.ASSETS, "fonts", "04B_03.TTF"),
                size = 16
            ),
            "digits": None
        }

        digits = doubleImage(Image.open(os.path.join(TAS.ASSETS, "fonts", "digits.png")).convert("RGB"))
        TAS.FONTS["digits"] = {
            str(c): np.asarray(digits.crop((x * DIGITS_LENGTH, 0, (x + 1) * DIGITS_LENGTH, DIGITS_HEIGHT)))
            for x, c in enumerate(DIGITS)
        }

        # TODO remove this once face recognition is ready
        TAS.NAMES = {
            "full":  {Sex.M: None, Sex.F: None},
            "first": {Sex.M: None, Sex.F: None},
            "last":  {Sex.M: None, Sex.F: None}
        }

        for fold in TAS.NAMES:
            for s in ("m", "f"):
                with open(os.path.join(TAS.ASSETS, "names", fold, f"{s}.txt"), "r") as f:
                    TAS.NAMES[fold][Sex(s == "f")] = set(x.strip() for x in f.read().splitlines())

        TAS.PASSPORT_TYPES = (
            PassportType(
                Nation.ANTEGRIA,
                os.path.join(TAS.ASSETS, "passports", "antegria"),
                (City.ST_MARMERO, City.GLORIAN, City.OUTER_GROUSE),
                PassportData(
                    name       = ( 16, 278, 246, 294),
                    birth      = ( 70, 202, 136, 214),
                    sex        = ( 50, 220,  60, 232),
                    city       = ( 50, 238, 164, 254),
                    expiration = ( 70, 256, 136, 268),
                    number     = ( 16, 298, 250, 310),
                    picture    = (166, 176, 246, 272),
                    label      = ( 16, 176, 136, 194)
                )
            ),
            PassportType(
                Nation.ARSTOTZKA,
                os.path.join(TAS.ASSETS, "passports", "arstotzka"),
                (City.ORVECH_VONOR, City.EAST_GRESTIN, City.PARADIZNA),
                PassportData(
                    name       = ( 16, 176, 249, 192),
                    birth      = (156, 196, 222, 208),
                    sex        = (136, 212, 146, 224),
                    city       = (136, 228, 252, 244),
                    expiration = (156, 244, 222, 256),
                    number     = ( 16, 296, 140, 308),
                    picture    = ( 16, 196,  96, 292),
                    label      = (158, 266, 246, 286)
                )
            ),
            PassportType(
                Nation.IMPOR,
                os.path.join(TAS.ASSETS, "passports", "impor"),
                (City.ENKYO, City.HAIHAN, City.TSUNKEIDO),
                PassportData(
                    name       = ( 14, 172, 249, 188),
                    birth      = (160, 194, 228, 206),
                    sex        = (140, 210, 150, 222),
                    city       = (140, 226, 244, 242),
                    expiration = (160, 242, 228, 254),
                    number     = ( 80, 292, 246, 304),
                    picture    = ( 18, 192,  98, 288),
                    label      = ( 20, 294,  80, 306)
                )
            ),
            PassportType(
                Nation.KOLECHIA,
                os.path.join(TAS.ASSETS, "passports", "kolechia"),
                (City.YURKO_CITY, City.VEDOR, City.WEST_GRESTIN),
                PassportData(
                    name       = ( 16, 196, 248, 212),
                    birth      = (158, 214, 224, 226),
                    sex        = (138, 230, 148, 242),
                    city       = (138, 246, 248, 262),
                    expiration = (158, 262, 224, 274),
                    number     = ( 99, 296, 251, 308),
                    picture    = ( 16, 214,  96, 310),
                    label      = ( 16, 172, 244, 190)
                )
            ),
            PassportType(
                Nation.OBRISTAN,
                os.path.join(TAS.ASSETS, "passports", "obristan"),
                (City.SKAL, City.LORNDAZ, City.MERGEROUS),
                PassportData(
                    name       = ( 16, 196, 248, 212),
                    birth      = ( 74, 222, 140, 234),
                    sex        = ( 54, 238,  64, 250),
                    city       = ( 54, 254, 162, 270),
                    expiration = ( 74, 270, 140, 282),
                    number     = ( 20, 296, 168, 308),
                    picture    = (168, 214, 248, 310),
                    label      = ( 14, 172, 250, 192)
                )
            ),
            PassportType(
                Nation.REPUBLIA,
                os.path.join(TAS.ASSETS, "passports", "republia"),
                (City.TRUE_GLORIAN, City.LESRENADI, City.BOSTAN),
                PassportData(
                    name       = ( 16, 174, 249, 190),
                    birth      = ( 74, 196, 140, 208),
                    sex        = ( 54, 212,  64, 224),
                    city       = ( 54, 228, 169, 244),
                    expiration = ( 74, 244, 140, 256),
                    number     = ( 16, 296, 253, 308),
                    picture    = (170, 192, 250, 288),
                    label      = ( 18, 272, 142, 288)
                )
            ),
            PassportType(
                Nation.UNITEDFED,
                os.path.join(TAS.ASSETS, "passports", "unitedFed"),
                (City.GREAT_RAPID, City.SHINGLETON, City.KORISTA_CITY),
                PassportData(
                    name       = ( 16, 196, 250, 212),
                    birth      = (158, 212, 225, 224),
                    sex        = (138, 228, 148, 240),
                    city       = (138, 244, 250, 260),
                    expiration = (158, 260, 225, 272),
                    number     = (100, 296, 253, 308),
                    picture    = ( 16, 212,  96, 308),
                    label      = ( 16, 174, 250, 190)
                )
            )
        )

        _defaultEq = relativedelta.__eq__
        def _customEq(self, other):
            if not isinstance(other, relativedelta): return False  # durée non comprise (texte brut)
            if _defaultEq(self, PERMIT_DURATIONS["VALID"]) or _defaultEq(other, PERMIT_DURATIONS["VALID"]):
                return True
            return _defaultEq(self, other)
        relativedelta.__eq__ = _customEq

        TAS.DOCUMENTS = Document.__subclasses__()

        # this weird thing avoids circular imports
        STATIC_OBJ.BM_MINI    = TAS.FONTS["bm-mini"]
        STATIC_OBJ.MINI_KYLIE = TAS.FONTS["mini-kylie"]
        STATIC_OBJ._04B03     = TAS.FONTS["04b03"]

        Face.TAS          = TAS
        Passport.TAS      = TAS
        Document.TAS      = TAS
        BaseDocument.TAS  = TAS
        Transcription.TAS = TAS

        logger.info("Initializing face recognition system...")
        Face.load()
        logger.info("Initializing Transcription...")
        Transcription.load()

        for DocumentSubclass in TAS.DOCUMENTS:
            logger.info(f"Initializing {DocumentSubclass.__name__}...")
            DocumentSubclass.TAS = TAS
            DocumentSubclass.load()

        logger.info("TASBOT initialized!")

    @staticmethod
    def getWinPos() -> tuple[int, int]:
        if MAC:
            # fenêtre trouvée via Quartz ; sa position est relue à chaque capture/mouvement
            win = MacWindow.find()
            win.activate()
            time.sleep(0.5)
            return win

        pos = pg.locateOnScreen(TAS.CLOSE_BUTTON)
        if pos is None:
            raise TASException("Unable to get window position")
        return offsetPoint(tuple(pos), (-CLOSE_BUTTON_OFFSET[0], -CLOSE_BUTTON_OFFSET[1]))

    if WINDOWS:
        @staticmethod
        def getWinHWND() -> str:
            """Get the Windows handle for a currently open Papers Please window.

            Returns:
                Handle for the Papers Please window.

            Raises:
                TASException: If no matching window exists.
            """
            topList = []
            winList = []
            win32gui.EnumWindows(
                lambda h, _: winList.append((h, win32gui.GetWindowText(h))),
                topList
            )

            for h, t, in winList:
                if t in ("Papers Please", "PapersPlease"):
                    return h

            raise TASException('No "Papers Please" window was found')

        def getScreen(self) -> Image.Image:
            """Get a screenshot of the window in its current state.

            Returns:
                Screenshot of the window as an Image in RGB format.
            """
            return ImageGrab.grab(win32gui.GetWindowRect(self.hwnd)).convert("RGB")

        def mouseOffset(self, x: int, y: int) -> tuple[int, int]:
            """Converts point from window coordinates to screen coordinates."""
            bX, bY, _, _ = win32gui.GetWindowRect(self.hwnd)
            return (bX + x, bY + y)
    else:
        @staticmethod
        def getWinHWND() -> str:
            raise NotImplementedError

        def getScreen(self) -> Image.Image:
            """Get a screenshot of the window in its current state.

            Returns:
                Screenshot of the window as an Image in RGB format.
            """
            if MAC: return self.winPos.getScreen()
            return ImageGrab.grab(self.winPos + offsetPoint(WINDOW_SIZE, self.winPos)).convert("RGB")

        def mouseOffset(self, x: int, y: int) -> tuple[int, int]:
            """Converts point from window coordinates to screen coordinates."""
            if MAC: return self.winPos.toScreenPoints(x, y)  # pixels Retina -> points
            return offsetPoint((x, y), self.winPos)

    # Sous macOS, le jeu n'attrape un document que si le bouton reste enfoncé un instant avant le
    # mouvement, et si le mouvement arrive en plusieurs événements "glisser" (mesuré sur la 1.4).
    MAC_DRAG_HOLD     = 0.05
    MAC_DRAG_DURATION = 0.12

    def mouseDown(self) -> None:
        pg.mouseDown()
        self.mouseHeld = True
        if MAC: time.sleep(TAS.MAC_DRAG_HOLD)

    def mouseUp(self) -> None:
        if MAC and self.mouseHeld: time.sleep(TAS.MAC_DRAG_HOLD)
        pg.mouseUp()
        self.mouseHeld = False

    def moveTo(self, at: tuple[int, int]) -> None:
        """Moves mouse to point given in window coordinates."""
        if MAC and self.mouseHeld:
            # sous macOS, un simple moveTo bouton enfoncé n'envoie pas d'événement "glisser"
            pg.dragTo(
                *self.mouseOffset(*at), duration = TAS.MAC_DRAG_DURATION,
                button = 'left', mouseDownUp = False
            )
        else:
            pg.moveTo(*self.mouseOffset(*at))
            self.macLastFreePos = at

    def click(self, at: tuple[int, int]) -> None:
        """Click on the point given in window coordinates."""
        # Mac : le tiroir des confiscations touche le bord bas de la fenêtre, on clique un peu plus haut
        if MAC and tuple(at) == PASSPORT_CONFISCATE_POS: at = MAC_DRAWER_CLICK_POS
        self.moveTo(at)
        pg.mouseDown()
        pg.mouseUp()

    def dragTo(self, at: tuple[int, int]) -> None:
        """Drags from the current mouse position to the point given in window coordinates and releases."""
        self.mouseDown()
        self.moveTo(at)
        self.mouseUp()

    def dragToWithGive(self, at: tuple[int, int]) -> None:
        """Drags from the current mouse position to the point given, but waits for a "Give" banner before releasing.

        After dragging to the given coordinates, waits for a "Give" banner to appear indicating that the entrant
        will accept a document dropped on them. While waiting, moves the mouse around in a small area near the given
        point to allow the give banner to move out from behind textboxes.
        """
        self.macGiveOK = True
        start = getattr(self, "macLastFreePos", None)
        if MAC and self.macInspectOn():
            # 1.4 : en mode inspection, l'entrant ne peut rien recevoir : on le referme d'abord
            logger.info("mode inspection actif au moment de rendre un document : on le referme")
            self.click(INSPECT_BUTTON); time.sleep(0.4)
            if start is not None: self.moveTo(start)
        if MAC and start is not None and self.macParkCitation(avoid = start):
            self.moveTo(start)
        self.mouseDown()
        self.moveTo(at)

        if self.skipGive: self.skipGive = False
        else:
            pos = list(at)
            th  = [0, 0]
            t0 = time.time(); retried = False
            while True:
                screen = self.getScreen()
                if pg.locate(TAS.GIVE_BANNER, screen.crop(PERSON_AREA), confidence = 0.5) is not None: break

                if MAC and time.time() - t0 > 8:
                    # 1.4 : l'entrant ne prend pas ce qu'on lui tend (souvent une contravention ramassée à la
                    # place du passeport) : on repose, on écarte la contravention, et on réessaie une fois
                    self.mouseUp()
                    if retried or start is None:
                        logger.info("l'entrant ne prend pas le document tendu : on abandonne ce don")
                        self.macGiveOK = False
                        return
                    # il a pu le prendre au lâcher et partir en râlant : ne rien ramasser d'autre à sa place
                    t1 = time.time(); gone = 0
                    while time.time() - t1 < 4 and gone < 2:
                        gone = gone + 1 if Face.getPalette(self.getScreen().crop(PERSON_AREA)) is None else 0
                        time.sleep(0.4)
                    if gone >= 2:
                        logger.info("document pris au lâcher : l'entrant est parti")
                        return
                    logger.info("l'entrant ne prend pas le document tendu : contravention écartée, nouvel essai")
                    self.macParkCitation(avoid = None, force = True)
                    self.moveTo(start); self.mouseDown(); self.moveTo(at)
                    t0 = time.time(); retried = True
                    continue

                # needed in some edge cases so it doesn't get stuck
                if self.checkDayEnd and pg.locate(TAS.BUTTONS["sleep"], screen) is not None: break

                pos[0] = at[0] + math.sin(th[0]) * DRAG_TO_WITH_GIVE_AMPLITUDE[0] - DRAG_TO_WITH_GIVE_POS_OFFS[0]
                pos[1] = at[1] + math.sin(th[1]) * DRAG_TO_WITH_GIVE_AMPLITUDE[1] - DRAG_TO_WITH_GIVE_POS_OFFS[1]
                th[0] += DRAG_TO_WITH_GIVE_THETA_INC[0]
                th[1] += DRAG_TO_WITH_GIVE_THETA_INC[1]
                self.moveTo(pos)

        self.mouseUp()

    def waitForAreaChange(self, area: tuple[int, int, int, int]) -> np.ndarray:
        """Wait for a change in the given screen area, continuously scanning that area of the screen.

        Args:
            area: The (left, top, right, bottom) of an area on the screen in window coordinates.

        Returns:
            The cropped screen image of the give area after a change is seen.
        """
        before = np.asarray(self.getScreen().crop(area))
        while np.array_equal(before, np.asarray(self.getScreen().crop(area))): pass
        return before

    def macWaitForDocs(self) -> None:
        """Mac / 1.4 : comme waitForGiveAreaChange, mais si rien n'arrive sur le comptoir en 15 s et que la
        cabine est vide (ex. la « personne » vue était le superviseur qui repartait), on rappelle quelqu'un."""
        while True:
            before = np.asarray(self.getScreen().crop(GIVE_AREA))
            start = time.time()
            while time.time() - start < 15:
                if not np.array_equal(before, np.asarray(self.getScreen().crop(GIVE_AREA))):
                    self.lastGiveArea = before
                    time.sleep(0.25)
                    return
            shutterWasClosed = self.macEnsureShutterOpen()
            if not shutterWasClosed and Face.getPalette(self.getScreen().crop(PERSON_AREA)) is not None: continue
            logger.info("cabine vide et rien sur le comptoir depuis 15 s : on rappelle le suivant")
            self.macHangPlaque()
            self.click(HORN)
            self.moveTo(HORN)
            waitStart = time.time()
            while Face.getPalette(self.getScreen().crop(PERSON_AREA)) is None:
                time.sleep(0.2)
                if time.time() - waitStart > 6:
                    self.macEnsureShutterOpen()
                    self.click(HORN)
                    self.moveTo(HORN)
                    waitStart = time.time()
            self.person.reset(self.getScreen().crop(PERSON_AREA))

    def waitForGiveAreaChange(self, *, update: bool = True, sleep: bool = True) -> None:
        """Waits for a change in the "give area" of the screen.

        Continuously scans the give area of the screen (the counter on the left side of the booth where the entrant
        gives their documents), waiting for a change.

        Args:
            update: Whether to update lastGiveArea with the current cropped screen image after waiting.
            sleep: Whether to sleep for an additional 0.25 seconds after waiting.
        """
        if update: self.lastGiveArea = self.waitForAreaChange(GIVE_AREA)
        else:                          self.waitForAreaChange(GIVE_AREA)

        if sleep: time.sleep(0.25)

    def waitFor(self, button: Image.Image, *, move: bool = True) -> pg.Point:
        """Waits for the button image to appear on screen.

        Continuously scans the screen, waiting for the button image to be visible.

        Args:
            button: The image of a button to wait for.
            move: Whether to move the mouse to the upper-left corner of the screen at the start before waiting, to
                ensure it is not in the way of the button.

        Returns:
            The coordinates of the center of the button.
        """
        if move: self.moveTo((0, 0))
        while True:
            box = pg.locate(button, self.getScreen())
            if box is not None: return pg.center(box)

    def waitForSleepButton(self) -> None:
        """Waits for the sleep button to appear, then waits an additional 0.5 seconds."""
        self.waitFor(TAS.BUTTONS["sleep"])
        time.sleep(0.5)

    def goToWantedCriminals(self) -> None:
        """Turns the page of the bulletin until the wanted criminals page is seen."""
        while pg.locate(TAS.WANTED_CRIMINALS, self.getScreen()) is None:
            self.click(BULLETIN_NEXT_BUTTON)

    def openShutter(self, *, wait = True) -> None:
        if not self.shutter:
            self.shutter = True
            self.click(SHUTTER_LEVER)

        if wait:
            time.sleep(SHUTTER_OPEN_TIME)

    def closeShutter(self, *, wait = True) -> None:
        if self.shutter:
            self.shutter = False
            self.click(SHUTTER_LEVER)

        if wait:
            time.sleep(SHUTTER_OPEN_TIME)

    MAC_SHUTTER_CLOSED = None

    def macEnsureShutterOpen(self) -> bool:
        """Mac / 1.4 : le volet peut être fermé alors que self.shutter dit ouvert (reprise d'un jour, scène
        d'intro) ; on le reconnaît à l'image de ses lattes et on actionne le levier."""
        if TAS.MAC_SHUTTER_CLOSED is None:
            TAS.MAC_SHUTTER_CLOSED = np.asarray(Image.open(
                os.path.join(TAS.ASSETS, "mac", "shutterClosed.png")).convert("RGB")).astype(int)
        cur = np.asarray(self.getScreen().crop(PERSON_AREA).convert("RGB")).astype(int)
        if np.abs(cur - TAS.MAC_SHUTTER_CLOSED).mean() > 6: return False
        logger.info("volet de la cabine fermé : on l'ouvre")
        self.click(SHUTTER_LEVER)
        self.shutter = True
        time.sleep(SHUTTER_OPEN_TIME)
        return True

    def macHangPlaque(self) -> bool:
        """1.4 : un cadre (ex. « Recognition » du jour 10) posé sur le comptoir bloque l'arrivée du
        suivant tant qu'il n'est pas accroché au mur de la cabine. Repéré à son or et à sa crème."""
        a = np.asarray(self.getScreen().crop(GIVE_AREA)).astype(int)
        gold  = (np.abs(a - (219, 182, 103)).max(axis = -1) <= 4)
        cream = (np.abs(a - (245, 243, 214)).max(axis = -1) <= 4)
        if gold.sum() < 1000 or cream.sum() < 1000:
            # cadre gris du jour 20 (blanc cassé + bois clair)
            white = (np.abs(a - (234, 233, 224)).max(axis = -1) <= 4)
            wood  = (np.abs(a - (179, 167, 143)).max(axis = -1) <= 4)
            if white.sum() >= 1500 and wood.sum() >= 1000:
                gold, cream = white, wood
            else:
                return self.macHangPennantFromCounter()
        ys, xs = np.where(gold | cream)
        at = (int(xs.mean()) + GIVE_AREA[0], int(ys.mean()) + GIVE_AREA[1])
        logger.info(f"cadre sur le comptoir en {at} : accroché au mur")
        self.moveTo(at)
        self.dragTo(MAC_WALL_POS)
        time.sleep(1)
        return True

    def macEnsurePassportAt(self, pos: tuple[int, int]) -> None:
        """Mac / 1.4 : avant de tamponner, vérifie que le passeport est bien sous le tampon (sinon le tampon
        frappe dans le vide et l'entrant ne reprend rien) ; s'il est ailleurs sur la table, on l'y amène."""
        passport = getattr(self.documentStack, "passport", None)
        if passport is None or getattr(passport, "docImg", None) is None: return
        import cv2
        tpl = np.asarray(passport.docImg.convert("RGB")).astype(np.float32)
        tab = np.asarray(self.getScreen().crop(TABLE_AREA).convert("RGB")).astype(np.float32)
        if tpl.shape[0] > tab.shape[0] or tpl.shape[1] > tab.shape[1]: return
        res = cv2.matchTemplate(tab, tpl, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score < 0.6: return
        c = (TABLE_AREA[0] + loc[0] + tpl.shape[1] // 2, TABLE_AREA[1] + loc[1] + tpl.shape[0] // 2)
        if abs(c[0] - pos[0]) <= 30 and abs(c[1] - pos[1]) <= 30: return
        logger.info(f"passeport en {c} et non sous le tampon ({pos}) : replacé ({score:.2f})")
        self.moveTo(c)
        self.dragTo(pos)
        time.sleep(0.2)

    MAC_CITATION_RGB  = (243, 215, 230)
    MAC_CITATION_PARK = (370, 668)   # coin bas-gauche de la table (le jeu garde le papier dans la table)

    def macParkCitation(self, *, avoid: tuple[int, int] | None, force: bool = False) -> bool:
        """Mac / 1.4 : une contravention imprimée atterrit au milieu de la table, souvent sur le passeport.
        On la pousse dans le coin bas-gauche. Sans force, seulement si elle couvre le point `avoid`."""
        a = np.asarray(self.getScreen().crop(TABLE_AREA)).astype(int)
        pink = (np.abs(a - TAS.MAC_CITATION_RGB).max(axis = -1) <= 4)
        if pink.sum() < 3000: return False
        ys, xs = np.where(pink)
        box = (xs.min() + TABLE_AREA[0], ys.min() + TABLE_AREA[1], xs.max() + TABLE_AREA[0], ys.max() + TABLE_AREA[1])
        if box[0] < TAS.MAC_CITATION_PARK[0] + 40 and box[3] > TAS.MAC_CITATION_PARK[1] - 40 and not force:
            return False  # déjà dans le coin
        if not force and avoid is not None and not (box[0] <= avoid[0] <= box[2] and box[1] <= avoid[1] <= box[3]):
            return False
        grab = (box[0] + 30, box[1] + 12)  # l'en-tête, au-dessus des autres papiers
        logger.info(f"contravention sur la table en {box[:2]} : écartée dans le coin")
        self.moveTo(grab)
        self.dragTo(TAS.MAC_CITATION_PARK)
        time.sleep(0.3)
        return True

    def macHangPennantFromCounter(self) -> bool:
        a = np.asarray(self.getScreen().crop(GIVE_AREA)).astype(int)
        green = (np.abs(a - (125, 173, 146)).max(axis = -1) <= 4)
        slate = (np.abs(a - (89, 115, 123)).max(axis = -1) <= 4)
        if green.sum() < 1500 or slate.sum() < 1500: return False
        ys, xs = np.where(green | slate)
        # saisir un point visible du fanion : son centre peut être couvert (contravention, papiers)
        import cv2
        inside = cv2.distanceTransform(np.pad((green | slate).astype(np.uint8), 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
        y, x = np.unravel_index(int(np.argmax(inside)), inside.shape)
        at = (int(x) + GIVE_AREA[0], int(y) + GIVE_AREA[1])
        logger.info(f"fanion Arskickers sur le comptoir en {at} : accroché au mur")
        self.moveTo(at)
        self.dragTo(MAC_WALL_POS)
        self.macPennantOnWall = True
        time.sleep(1)
        return True

    def macReturnStrayDocs(self) -> bool:
        """Mac / 1.4 : rend à l'entrant tout document reconnu (par son titre) resté sur la table."""
        import cv2
        tab = np.asarray(self.getScreen().crop(TABLE_AREA).convert("RGB")).astype(np.float32)
        given = False
        for D in TAS.DOCUMENTS:
            layout = getattr(D, "LAYOUT", None) or {}
            ref = getattr(D, "LABEL", None)
            if ref is None: ref = (getattr(D, "BACKGROUNDS", None) or {}).get("label")
            if "label" not in layout or ref is None: continue
            tpl = (np.asarray(ref.convert("RGB")) if hasattr(ref, "convert") else np.asarray(ref)).astype(np.float32)
            if tpl.ndim == 2: tpl = np.stack([tpl] * 3, -1)
            tpl = tpl[..., :3]
            if tpl.shape[0] > tab.shape[0] or tpl.shape[1] > tab.shape[1]: continue
            r = cv2.matchTemplate(tab, tpl, cv2.TM_CCOEFF_NORMED)
            _, mx, _, (x, y) = cv2.minMaxLoc(r)
            if mx < 0.95: continue
            at = (TABLE_AREA[0] + x + tpl.shape[1] // 2, TABLE_AREA[1] + y + tpl.shape[0] // 2)
            logger.info(f"{D.__name__} oublié sur la table en {at} : rendu à l'entrant")
            self.moveTo(at)
            self.dragTo(PERSON_POS)
            time.sleep(0.5)
            given = True
        return given

    MAC_GOLD_KEY_RGB: ClassVar[tuple] = (203, 162, 90)

    def macLooseDocs(self, screen = None) -> list:
        """Mac / 1.4 : papiers clairs (> 4000 px) posés n'importe où sur la table, hors objets à nous
        (clé dorée, prospectus, contravention). Renvoie leurs centres, du plus grand au plus petit."""
        import cv2
        a = np.asarray((screen or self.getScreen()).crop(TABLE_AREA).convert("RGB")).astype(int)
        mask = (a.mean(axis = -1) > 170)
        for c in (TAS.MAC_CITATION_RGB, TAS.MAC_FLIER_RGB):
            mask &= ~(np.abs(a - c).max(axis = -1) <= 4)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
        out = []
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] < 4000: continue
            px = a[lab == i]
            if (np.abs(px - TAS.MAC_GOLD_KEY_RGB).max(axis = -1) <= 30).mean() > 0.3: continue
            # bulletin (blanc) et photo de la fille (gris-beige) sont peu colorés : on ne les tend jamais
            if np.median(px.max(axis = -1) - px.min(axis = -1)) < 40: continue
            if self.macProtected(px): continue
            out.append((stats[i, cv2.CC_STAT_AREA], (TABLE_AREA[0] + int(cent[i][0]), TABLE_AREA[1] + int(cent[i][1]))))
        return [c for _, c in sorted(out, reverse = True)]

    def macReturnLooseDocs(self) -> bool:
        """Dernier recours quand l'entrant reste planté : lui tendre tout papier clair resté sur la table
        (titre hors de la table, document inconnu...). On ne lâche que si l'entrant le prend (bandeau GIVE)."""
        tried = getattr(self, "macLooseTried", set())
        given = False
        for at in self.macLooseDocs():
            key = (at[0] // 40, at[1] // 40)
            if key in tried: continue
            tried.add(key)
            logger.info(f"entrant toujours là : papier resté sur la table en {at}, on le lui tend")
            self.moveTo(at)
            self.macLastFreePos = at
            self.dragToWithGive(PERSON_POS)
            time.sleep(0.5)
            given = True
            break
        self.macLooseTried = tried
        return given

    MAC_COUNTER_BOX: ClassVar[tuple]   = (110, 484, 245, 562)  # milieu du comptoir, où tombent les papiers
    MAC_COUNTER_RIGHT: ClassVar[tuple] = (246, 484, 345, 562)
    MAC_COUNTER_KEEP: ClassVar[tuple]  = (60, 525)             # bord gauche : objets refusés, donc à nous

    def macCounterItem(self, screen = None, box = None) -> tuple | None:
        """Centre de l'objet posé dans `box` (milieu du comptoir par défaut), None si le comptoir y est nu."""
        box = box or TAS.MAC_COUNTER_BOX
        a = np.asarray((screen or self.getScreen()).crop(box).convert("RGB")).astype(int)
        bare = np.zeros(a.shape[:2], bool)
        for c in ((132, 138, 107), (103, 108, 84)): bare |= np.abs(a - c).max(axis = -1) <= 4
        if (~bare).sum() < 400: return None
        ys, xs = np.where(~bare)
        return (box[0] + int(np.median(xs)), box[1] + int(np.median(ys)))

    def macStampForgottenPassport(self, tpl = None) -> bool:
        """Mac / 1.4 : tant que le passeport n'est pas tamponné, l'entrant refuse tous ses papiers. S'il en reste
        un sur la table alors que l'entrant est planté, on le refuse et on le rend. La recherche porte sur la
        moitié basse du passeport : la moitié haute dépasse de la table quand il est rangé sur un emplacement."""
        import cv2
        need = 0.7
        if tpl is None:
            passport = getattr(self.documentStack, "passport", None)
            fromLast = passport is None
            if fromLast: passport = getattr(self, "macLastPassport", None)
            tpl = getattr(passport, "docImg", None)
            if tpl is None: return False
            # un passeport d'avant ne sert qu'une fois, et seulement s'il est reconnu sans doute possible
            if fromLast: self.macLastPassport = None; need = 0.9
        self.macEnsureInspectOff()
        tpl = np.asarray(tpl.convert("RGB")).astype(np.float32)
        h, w = tpl.shape[:2]
        tab = np.asarray(self.getScreen().crop(TABLE_AREA).convert("RGB")).astype(np.float32)
        # le passeport peut dépasser de la table ou être en partie couvert : on cherche ses moitiés, puis ses quarts
        parts = [(.5, 1, 0, 1), (0, .5, 0, 1), (0, .5, .5, 1), (.5, 1, .5, 1), (0, .5, 0, .5), (.5, 1, 0, .5), (0, .35, .5, 1)]
        for (y0, y1, x0, x1) in parts:
            piece = tpl[int(h * y0):int(h * y1), int(w * x0):int(w * x1)]
            if piece.shape[0] > tab.shape[0] or piece.shape[1] > tab.shape[1]: continue
            _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(tab, piece, cv2.TM_CCOEFF_NORMED))
            if score >= need: break
        else: return False
        at = (TABLE_AREA[0] + loc[0] + piece.shape[1] // 2, TABLE_AREA[1] + loc[1] + piece.shape[0] // 2)
        logger.info(f"entrant toujours là : passeport non rendu en {at} ({score:.2f}), on le tamponne et on le rend")
        self.moveTo(at)
        # on saisit un morceau : on vise pour que le centre du passeport arrive sous le tampon
        self.dragTo((PASSPORT_DENY_POS[0] + int(w * ((x0 + x1) / 2 - .5)), PASSPORT_DENY_POS[1] + int(h * ((y0 + y1) / 2 - .5))))
        time.sleep(0.3)
        self.denyAndGive(close = True)
        return True

    def macCounterChanged(self, before) -> bool:
        """Un objet a-t-il été posé sur le comptoir depuis l'image `before` (crop GIVE_AREA) ?"""
        now = np.asarray(self.getScreen().crop(GIVE_AREA)).astype(int)
        return int((np.abs(now - np.asarray(before).astype(int)).max(axis = -1) > 12).sum()) >= 400

    def macReturnHiddenDocs(self) -> bool:
        """Mac / 1.4 : un objet refusé (publicité, photo, clé...) peut couvrir un papier de l'entrant sur le
        comptoir. On tend chaque objet un par un ; ceux qu'il refuse sont à nous et vont sur le bord gauche."""
        given = False; kept = 0
        for _ in range(10):
            screen = self.getScreen()
            if Face.getPalette(screen.crop(PERSON_AREA)) is None: break  # l'entrant est parti
            at = self.macCounterItem(screen) or self.macCounterItem(screen, TAS.MAC_COUNTER_RIGHT)
            if at is None: break
            before = np.asarray(screen.crop(GIVE_AREA)).astype(int)
            self.moveTo(at)
            self.dragTo(PERSON_POS)
            time.sleep(0.7)
            after = np.asarray(self.getScreen().crop(GIVE_AREA)).astype(int)
            if np.abs(after - before).mean() < 2:
                logger.info(f"comptoir : objet en {at} refusé, mis de côté")
                self.moveTo(at)
                if getattr(self, "macParked", False): self.dragTo(MAC_ASIDE_POS)  # bord gauche déjà pris
                else:
                    self.dragTo(TAS.MAC_COUNTER_KEEP)
                    kept += 1
                time.sleep(0.3)
            else:
                logger.info(f"comptoir : papier en {at} tendu à l'entrant")
                given = True
        if kept and self.macCounterItem() is None:  # l'objet mis de côté reprend sa place habituelle
            self.moveTo(TAS.MAC_COUNTER_KEEP)
            self.dragTo(PAPER_POS)
        return given

    # Couleurs des objets à garder pour un jeton (cartes, montre, mot d'amour, photo). Rempli par
    # runs/Completionist.py ; vide, rien ne change.
    macProtectRGB: tuple = ()

    def macProtected(self, patch) -> bool:
        """Ce morceau d'image montre-t-il surtout un objet à garder ?"""
        px = np.asarray(patch).astype(int).reshape(-1, 3)
        hit = np.zeros(len(px), bool)
        for c in self.macProtectRGB: hit |= (np.abs(px - c) <= 3).all(axis = -1)
        return len(px) > 0 and hit.mean() > 0.4

    def macReturnSlotDocs(self) -> bool:
        """Mac / 1.4 : repli quand un titre est illisible (tampon dessus, document au bord) : tout papier clair
        posé sur un emplacement de document du bot est rendu à l'entrant."""
        screen = np.asarray(self.getScreen()).astype(int)
        given = False
        for (x, y) in SLOTS:
            patch = screen[max(0, y - 6):y + 6, max(0, x - 6):x + 6].reshape(-1, 3)
            bright = np.median(patch.mean(axis = 1)); sat = np.median(patch.max(axis = 1) - patch.min(axis = 1))
            pink = (np.abs(patch - TAS.MAC_CITATION_RGB).max(axis = 1) <= 4).mean() > 0.5
            flier = (np.abs(patch - TAS.MAC_FLIER_RGB).max(axis = 1) <= 3).mean() > 0.5  # prospectus de Jorji : à nous
            if bright > 170 and sat < 60 and not pink and not flier and not self.macProtected(patch):
                logger.info(f"papier resté sur l'emplacement {(x, y)} : rendu à l'entrant")
                self.moveTo((x, y))
                self.dragTo(PERSON_POS)
                time.sleep(0.5)
                given = True
        return given

    def nextPartial(self) -> bool:
        # TODO rewrite this doc to explain new behavior
        """Waits for a change in the areas outside the door, then clicks the horn. Does not wait for entrant's arrival.

        If "weight" is None, indicating this is the first entrant, prepares the bulletin, flipping to the wanted
        criminals change if "WANTED_CHECK" is True, or otherwise moving the bulletin to its slot on the left desk.
        If "checkHorn" is True, checks the area above the horn for the "Next" message bubble and waits for the end of
        day sleep button if it did not appear.
        Once the entrant arrives, saves a picture of them.

        Returns:
            True if the next entrant was called, False it waited for the sleep button.
        """

        if MAC: self.macHangPlaque()

        # if weight is none, this is first person: no need to wait
        if self.person.weight is None:
            if TAS.WANTED_CHECK and self.date >= TAS.DAY_14:
                self.goToWantedCriminals()
                self.moveTo(INITIAL_BULLETIN_POS)
                self.dragTo(RIGHT_BULLETIN_POS)
                self.wanted = list(WANTED)

            self.click(HORN)
            self.openShutter(wait = False) # make sure shutter is open so you can quickly detect first person
            self.moveTo(HORN) # move cursor away so face recognition doesn't get confused
        else:
            # waits for "next!" bubble to appear
            hornTries = 0; empty = 0
            while True:
                if MAC:
                    # le suivant est déjà là alors que la bulle « NEXT! » nous a échappé (bot occupé à ranger) :
                    # cabine vue vide plusieurs fois, puis quelqu'un
                    if Face.getPalette(self.getScreen().crop(PERSON_AREA)) is None: empty += 1
                    elif empty >= 3:
                        logger.info("entrant suivant déjà arrivé (bulle NEXT! non vue)")
                        break
                    else: empty = 0
                    self.macHangPlaque()
                    hornTries += 1
                    if hornTries % 4 == 1: self.macEnsureShutterOpen()
                    # 1.4 : un entrant qui ne part pas attend souvent un papier resté sur la table
                    if hornTries == 1: self.macLooseTried = set()
                    if hornTries % 8 == 0 and Face.getPalette(self.getScreen().crop(PERSON_AREA)) is not None:
                        ((hornTries % 16 == 8 and (self.macStampForgottenPassport() or self.macReturnHiddenDocs()))
                         or self.macReturnStrayDocs() or self.macReturnSlotDocs()
                         or (hornTries >= 16 and self.macReturnLooseDocs()))
                self.click(HORN)
                screen = self.getScreen()

                if MAC:  # version 1.4 : bulle "NEXT!" déplacée, nouveau modèle
                    if pg.locate(TAS.MAC_NEXT_BUBBLE, screen.crop(NEXT_BUBBLE_SEARCH_AREA), confidence = 0.95): break
                elif np.array_equal(TAS.NEXT_BUBBLE, np.asarray(screen.crop(NEXT_BUBBLE_AREA))): break
                if self.checkDayEnd and pg.locate(TAS.BUTTONS["sleep"], screen) is not None: return False

        # wait for person to appear (if the palette is detected, the person is there)
        waitStart = time.time()
        while True:
            screen = self.getScreen()
            appearance = screen.crop(PERSON_AREA)

            if Face.getPalette(appearance) is not None: break
            if self.checkDayEnd and pg.locate(TAS.BUTTONS["sleep"], screen) is not None: return False

            # Mac / 1.4 : personne ne vient au bout de 4 s -> un cadre bloque peut-être le comptoir,
            # ou le klaxon n'a pas été pris en compte : on accroche le cadre éventuel et on reklaxonne
            if MAC and time.time() - waitStart > 4:
                self.macEnsureShutterOpen()
                self.macHangPlaque()
                self.click(HORN)
                self.moveTo(HORN)
                waitStart = time.time()

        self.documentStack.reset()
        self.macLastPassport = None
        self.transcription.reset()

        self.person.reset(appearance)
        if TAS.SETTINGS["debug"]: logger.info(self.person)

        return True

    def next(self) -> bool:
        # TODO rewrite this doc to explain new behavior
        """Waits for a change in the areas outside the door, clicks the horn, and waits for documents to appear.

        If "weight" is None, indicating this is the first entrant, prepares the bulletin, flipping to the wanted
        criminals change if "WANTED_CHECK" is True, or otherwise moving the bulletin to its slot on the left desk.
        If "checkHorn" is True, checks the area above the horn for the "Next" message bubble and waits for the end of
        day sleep button if it did not appear.
        Once the entrant arrives, saves a picture of them, waits for them to present their documents, then records their weight.

        Returns:
            True if it waited for the sleep button, False if the next entrant was called.
        """
        if self.nextPartial():
            if MAC: self.macWaitForDocs()
            else:   self.waitForGiveAreaChange()

            # this converts the colored image from the screenshot to an image with
            # black background and white text (so it's easier to compare to the digits' images)
            def readWeight() -> str:
                diff = bgFilter(TAS.WEIGHT_BG, np.asarray(self.getScreen().crop(WEIGHT_AREA)))
                np.copyto(diff, TAS.WEIGHT_FILTER, where = diff != 0)
                return parseText(
                    Image.fromarray(diff), None, TAS.FONTS["digits"], None,
                    DIGITS, checkFn = digitCheck, lenFn = digitLength
                )

            weightCheck = readWeight()
            if MAC and weightCheck != "":
                # 1.4 : la balance se met à jour après les papiers ; tant qu'elle affiche encore le poids de
                # l'entrant précédent, on attend (2 s max : deux entrants peuvent avoir le même poids)
                prev = getattr(self, "macLastWeight", None)
                start = time.time()
                while weightCheck == prev and time.time() - start < 2:
                    time.sleep(0.2)
                    weightCheck = readWeight() or weightCheck
                self.macLastWeight = weightCheck

            if weightCheck == "":
                self.waitForSleepButton()
                return True

            self.person.weight = int(weightCheck)
            self.wrongWeight = False
            return False

        return True

    # menu utilities
    def waitForAllTicks(self) -> None:
        """Waits for all ticks on the night screen to appear."""
        self.waitFor(TAS.DOLLAR_SIGN)
        self.moveTo((0, 0))

    def clickOnTick(self, tick: str) -> None:
        """Clicks on a tick on the night screen.

        Locates the given tick on the night screen and clicks on the center of it.

        Args:
            tick: The name of the tick to click.

        Raises:
            TypeError: If tick is not located on screen.
        """
        self.click((END_TICK_X, pg.center(pg.locate(TAS.TICKS[tick], self.getScreen())).y))

    def story(self) -> None:
        """Clicks the Story button on the main menu of the game."""
        self.click(STORY_BUTTON)
        time.sleep(MENU_DELAY)

    def startRun(self) -> None:
        """Starts the run timer."""
        self.sTime = time.time()

    def endingTime(self, endingN: int) -> float:
        """Gets the time since the run started and records it in the endingTime dictionary.

        Args:
            endingN: The ending number and the key of endingTime to record to.

        Returns:
            The current time since the run started.

        Raises:
            TASException: If the timer was never started.
        """
        if self.sTime is None:
            raise TASException("Timer was never started (tas.sTime is None)")

        t = time.time() - self.sTime
        self.endingsTime[endingN] = t
        return t

    def newGame(self) -> None:
        """Starts a new run from the main menu and clicks through the intro cutscene."""
        self.date = TAS.DAY_1
        self.story()
        self.click(NEW_BUTTON)
        self.startRun()
        time.sleep(MENU_DELAY)
        self.skipIntro()
        time.sleep(MENU_DELAY)

    def skipIntro(self) -> None:
        """Clicks through the introduction cutscene."""
        if MAC:
            # sous macOS, pg.click(clicks = n) envoie des double/triple-clics que le jeu ignore ;
            # et en 1.4 la page "Glory to Arstotzka" bloque NEXT quelques secondes.
            # On clique donc une fois à la fois jusqu'à voir "Walk to work" (cliqué ensuite par daySetup).
            walk = Image.open(os.path.join(TAS.ASSETS, "mac", "walkToWork.png")).convert("RGB")
            seen = lambda: pg.locate(walk, self.getScreen().crop(WALK_TO_WORK_AREA), confidence = 0.9) is not None
            deadline = time.time() + 60
            while not seen():
                if time.time() > deadline:
                    raise TASException('Bouton "Walk to work" introuvable après l\'intro')
                self.click(INTRO_BUTTON)
                # laisser la transition se faire avant de recliquer, sinon on clique
                # sur "Walk to work" sans l'avoir vu
                t = time.time()
                while time.time() - t < 1.2 and not seen():
                    time.sleep(0.1)
        else:
            pg.click(*self.mouseOffset(*INTRO_BUTTON), clicks = 11, interval = 0.05) # skip introduction

    def daySetup(self) -> None:
        """Sets up for the day by clicking "Walk to work" and setting flags to their default state."""
        self.click(INTRO_BUTTON)
        time.sleep(DAY_DELAY)
        self.person.reset()
        self.checkDayEnd      = False
        self.allowWrongWeight = False
        self.doConfiscate     = True
        self.shutter          = False
        self.wanted           = []

    def dayEnd(self) -> None:
        """Ends the day by clicking the sleep button and incrementing the date."""
        self.checkDayEnd = False
        sleepAt = SLEEP_BUTTON
        if MAC:  # 1.4 : le bouton est ~30 px plus haut ; on clique au centre du bouton repéré
            # 1.4 : le bilan s'imprime lentement ; attendre qu'il ne bouge plus (max 20 s) avant de cliquer
            screen = self.getScreen(); stable = 0; start = time.time()
            while stable < 3 and time.time() - start < 20:
                time.sleep(0.5)
                nxt = self.getScreen()
                stable = stable + 1 if np.array_equal(np.asarray(nxt.crop((300, 100, 1000, 680))), np.asarray(screen.crop((300, 100, 1000, 680)))) else 0
                screen = nxt
            try:  # garde une image du bilan du soir (argent, dépenses) pour comprendre les fins imprévues
                os.makedirs("mac/captures/soirs", exist_ok = True)
                screen.save(f"mac/captures/soirs/{self.date}_{time.strftime('%H%M%S')}.png")
            except Exception: pass
            if getattr(self, "macEveningHook", None) is not None: self.macEveningHook(screen)
            box = pg.locate(TAS.BUTTONS["sleep"], screen)
            if box is not None: sleepAt = tuple(int(v) for v in pg.center(box))
            else:
                # jour 31 : le bouton s'appelle ESCAPE quand une fuite est cochée ; même place que SLEEP
                sleepAt = (SLEEP_BUTTON[0], SLEEP_BUTTON[1] - 30)
                logger.info(f"bouton SLEEP introuvable (ESCAPE ?) : clic en {sleepAt}")
        self.click(sleepAt)
        time.sleep(MENU_DELAY)
        self.date += timedelta(days = 1)

    def restartFrom(self, day: tuple[int, int], date: date, story: bool = True) -> None:
        """Restarts from an earlier day by clicking on given coordinates for the save and setting the date.

        Args:
            day: The point to click for the day save in window coordinates.
            date: The date of the day to load.
            story: Whether to click the story button before the day save. Should be True if currently on the main menu.
        """
        if story: self.story()
        self.click(day)
        time.sleep(0.25)
        self.click(CONTINUE_BUTTON)
        time.sleep(MENU_DELAY)
        self.date = date

    # endings
    def ending(self, endingN: int, clicks: int, *, credits: bool = False) -> None:
        """Clicks the "Next" button until an ending cutscene is complete and returns to the main menu.

        Args:
            endingN: The ending number. Only used for logging and recording when the ending was completed.
            clicks: How many times to click "Next" in the ending.
            credits: Whether the ending has credits. Determines how it returns to the main menu.
        """
        for _ in range(clicks):
            self.waitFor(TAS.BUTTONS["next"])
            self.click(INTRO_BUTTON)

        logger.info(f"ENDING {endingN}: {str(timedelta(seconds = self.endingTime(endingN)))}")

        if credits:
            self.waitFor(TAS.BUTTONS["credits"])
            time.sleep(2)
            self.click(INTRO_BUTTON)

            pos = self.waitFor(TAS.BUTTONS["done"])
            time.sleep(1)
            self.click(pos)
        else:
            self.waitFor(TAS.BUTTONS["mainMenu"])
            time.sleep(2)
            self.click(INTRO_BUTTON)

        time.sleep(2)

    def ending1(self) -> None:
        """Completes ending 1 by clicking the Next button several times and returning to the main menu."""
        self.ending(1, 5)

    def ending2(self) -> None:
        """Completes ending 2 by clicking the Next button several times and returning to the main menu."""
        self.ending(2, 5)

    def ending3(self) -> None:
        """Completes ending 3 by clicking the Next button several times and returning to the main menu."""
        self.ending(3, 3)

    def ending4(self) -> None:
        """Completes ending 4 by clicking the Next button several times and returning to the main menu."""
        self.ending(4, 5)

    def ending5(self) -> None:
        """Completes ending 5 by clicking the Next button several times and returning to the main menu."""
        self.ending(5, 5)

    def ending6(self) -> None:
        """Completes ending 6 by clicking the Next button several times and returning to the main menu."""
        self.ending(6, 5)

    def ending7(self) -> None:
        """Completes ending 7 by clicking the Next button several times and returning to the main menu."""
        self.ending(7, 5)

    def ending8(self) -> None:
        """Completes ending 8 by clicking the Next button several times and returning to the main menu."""
        self.ending(8, 5)

    def ending9(self) -> None:
        """Completes ending 9 by clicking the Next button several times and returning to the main menu."""
        self.ending(9, 10)

    def ending10(self) -> None:
        """Completes ending 10 by clicking the Next button several times and returning to the main menu."""
        self.ending(10, 10)

    def ending11(self) -> None:
        """Completes ending 11 by clicking the Next button several times and returning to the main menu."""
        self.ending(11, 5)

    def ending12(self) -> None:
        """Completes ending 12 by clicking the Next button several times and returning to the main menu."""
        self.ending(12, 5)

    def ending13(self) -> None:
        """Completes ending 13 by clicking the Next button several times and returning to the main menu."""
        self.ending(13, 5)

    def ending14(self) -> None:
        """Completes ending 14 by clicking the Next button several times and returning to the main menu."""
        self.ending(14, 14)

    def ending15(self) -> None:
        """Completes ending 15 by clicking the Next button several times and returning to the main menu."""
        self.ending(15, 7)

    def ending16(self) -> None:
        """Completes ending 16 by clicking the Next button several times and returning to the main menu."""
        self.ending(16, 16)

    def ending17(self) -> None:
        """Completes ending 17 by clicking the Next button several times and returning to the main menu."""
        self.ending(17, 11)

    def ending18(self) -> None:
        """Completes ending 18 by clicking the Next button several times and returning to the main menu."""
        self.ending(18, 19, credits = True)

    def ending19(self) -> None:
        """Completes ending 19 by clicking the Next button several times and returning to the main menu."""
        self.ending(19, 7, credits = True)

    def ending20(self) -> None:
        """Completes ending 20 by clicking the Next button several times and returning to the main menu."""
        self.ending(20, 11, credits = True)

    # basic document handling utilities
    def handleConfiscate(self, pos: tuple[int, int], *, detain: bool = False) -> None:
        """Confiscates the passport depending on the state of the "confiscate" flag.

        Confiscates the passport if the "confiscate" flag is set and this is not running from within "noConfiscate()".
        If confiscating, sets the "confiscate" flag to False.

        Args:
            pos: The position of the passport in window coordinates.
            detain: Whether the entrant will be detained after confiscation. If False, moves the Visa slip to "pos".

        Raises:
            TASException: If the "confiscate" flag is True and current date is a day before day 24, making
                confiscation impossible.
        """
        if self.doConfiscate and self.confiscate:
            self.confiscate = False

            if self.date < TAS.DAY_24:
                raise TASException(f"Cannot confiscate on day {dateToDay(self.date)}")

            self.moveTo(pos)
            self.dragTo(PASSPORT_CONFISCATE_POS)
            time.sleep(PASSPORT_DRAWER_OPEN_TIME)

            self.click(PASSPORT_CONFISCATE_POS)
            time.sleep(max(CONFISCATE_SLIP_APPEAR_TIME, PASSPORT_DRAWER_CLOSE_TIME))

            if (not detain) and pos != PASSPORT_ALLOW_POS:
                self.moveTo(onTable(centerOf(VISA_SLIP_AREA)))
                self.dragTo(pos)


        if not detain: self.detain = False

    def handleConfiscateAndDetain(self, pos: tuple[int, int]) -> bool:
        """Confiscates the passport and detains depending on the states of the "confiscate" and "detain" flags.

        Confiscates the passport if the "confiscate" flag is set and this is not running from within "noConfiscate()".
        If confiscating, sets the "confiscate" flag to False, and if detaining, sets the "detain" flag to False.

        Args:
            pos: The position of the passport in window coordinates.

        Returns:
            Whether the entrant was detained.

        Raises:
            TASException: If the "confiscate" flag is True and current date is a day before day 24, making
                confiscation impossible, or the "detain" flag is True and current date is a day before day 5,
                making detention impossible.
        """
        self.handleConfiscate(pos, detain = self.detain)

        if self.detain:
            self.detain = False

            if self.date < TAS.DAY_5:
                raise TASException(f"Cannot detain on day {dateToDay(self.date)}")

            if MAC:
                # 1.4 : la lecture du dialogue peut échouer (lignes vides) : si le bouton DETAIN est
                # allumé, la détention est possible, on n'attend pas le texte
                detainable, start = None, time.time()
                while detainable is None and time.time() - start < 20:
                    detainable = self.transcription.getDetainable()
                    if detainable is None and pg.locate(TAS.BUTTONS["detain"], self.getScreen(), confidence = 0.8) is not None:
                        logger.info("bouton DETAIN allumé : détention sans attendre la transcription")
                        detainable = True
                    if detainable is None: time.sleep(0.3)
            else:
                detainable = self.transcription.waitFor(self.transcription.getDetainable)
            if detainable:
                pos = self.waitFor(TAS.BUTTONS["detain"])
                time.sleep(0.5)
                self.click(pos)

                # shutter gets closed when you detain, so this ensures it stays open
                # for the next entrant for quicker detection
                self.shutter = False
                self.openShutter(wait = False)

                self.documentStack.reset() # all documents disappear when you press detain
                return True
        return False

    def allowAndGive(self, *, close: bool = False, waitClose: bool = True) -> None:
        """Approves the entrant and returns their passport.

        Opens the stamp bar and presses the approval stamp, then returns the passport.
        If the "confiscate" flag is True, confiscates the passport before approval.

        Args:
            close: Whether to close the stamp bar after stamping.
            waitClose: Whether to wait for the stamp bar to finish closing before returning the passport.
                Ignored if "close" is False.
        """
        self.handleConfiscate(PASSPORT_ALLOW_POS)
        if MAC: self.macEnsurePassportAt(PASSPORT_ALLOW_POS)

        self.click(STAMP_ENABLE)
        time.sleep(STAMP_OPEN_TIME)
        self.click(STAMP_APPROVE)

        if close:
            time.sleep(0.25)
            self.click(STAMP_DISABLE)
            if waitClose: time.sleep(STAMP_CLOSE_TIME)

        self.moveTo(PASSPORT_ALLOW_POS)
        self.dragToWithGive(PERSON_PASSPORT_POS)

    def denyAndGive(self, *, close: bool = False, waitClose: bool = True) -> None:
        """Denies the entrant and returns their passport.

        Opens the stamp bar and presses the deny stamp, then returns the passport.
        If the "confiscate" flag is True, confiscates the passport before denial.

        Args:
            close: Whether to close the stamp bar after stamping.
            waitClose: Whether to wait for the stamp bar to finish closing before returning the passport.
                Ignored if "close" is False.
        """
        self.handleConfiscate(PAPER_SCAN_POS)
        if MAC: self.macEnsurePassportAt(PASSPORT_DENY_POS)

        self.click(STAMP_ENABLE)
        time.sleep(STAMP_OPEN_TIME)
        self.click(STAMP_DENY)

        if close:
            time.sleep(0.25)
            self.click(STAMP_DISABLE)
            if waitClose: time.sleep(STAMP_CLOSE_TIME)

        self.moveTo(PASSPORT_DENY_POS)
        self.dragToWithGive(PERSON_PASSPORT_POS)

    def passportOnlyAllow(self, *, nextCheck: bool = True) -> bool:
        """Takes the passport from the left counter, approves it, and returns it to the entrant.

        Args:
            nextCheck: Whether to call the next entrant and wait for their documents first.

        Returns:
            True if the entrant was approved, False if no next entrant was available, and it waited for the sleep
            button instead.
        """
        if nextCheck:
            if self.next(): return False

        self.moveTo(PAPER_POS)
        self.dragTo(PASSPORT_ALLOW_POS)
        self.allowAndGive()

        return True

    def passportOnlyDeny(self, *, nextCheck: bool = True) -> bool:
        """Takes the passport from the left counter, denies it, and returns it to the entrant.

        Args:
            nextCheck: Whether to call the next entrant and wait for their documents first.

        Returns:
            True if the entrant was denied, False if no next entrant was available, and it waited for the sleep
            button instead.
        """
        if nextCheck:
            if self.next(): return False

        self.moveTo(PAPER_POS)
        self.dragTo(PASSPORT_DENY_POS)
        self.denyAndGive()

        return True

    MAC_BLANK_PAGES: ClassVar[dict] = {}

    @staticmethod
    def macBlankPage(passportType) -> np.ndarray:
        """Page intérieure vierge du passeport (assets/passports/<pays>/inner.png), agrandie x2, en gris."""
        page = TAS.MAC_BLANK_PAGES.get(passportType.nation)
        if page is None:
            folder = next(d for d in os.listdir(os.path.join(TAS.ASSETS, "passports"))
                          if d.lower() == passportType.nation.name.lower())
            im = Image.open(os.path.join(TAS.ASSETS, "passports", folder, "inner.png")).convert("L")
            page = np.asarray(im.resize((im.width * 2, im.height * 2), Image.NEAREST)).astype(np.float32)
            TAS.MAC_BLANK_PAGES[passportType.nation] = page
        return page

    def docScan(self, *, move: bool = True) -> Document | Passport | Nation | None:
        """Drags the next document from the left counter and scans it, returning the appropriate document object.


        Raises:
            TASException: If the "poison" flag is True and current date is not day 20, making poisoning impossible.
        """
        # take document screenshot
        if MAC: self.macExitInspect(); self.macCloseDrawerIfOpen()
        before = np.asarray(self.getScreen().crop(TABLE_AREA))
        if move: self.moveTo(PAPER_POS)
        self.dragTo(PAPER_SCAN_POS)
        self.moveTo(PAPER_POS) # get cursor out of the way
        docImg = bgFilter(before, np.asarray(self.getScreen().crop(TABLE_AREA)))
        # only crop document out of picture
        mask = (docImg != (0, 0, 0)).all(axis = -1)
        if MAC:
            # 1.4 : une contravention imprimée pendant le scan n'est pas un document de l'entrant
            mask &= ~(np.abs(docImg.astype(int) - TAS.MAC_CITATION_RGB).max(axis = -1) <= 4)
            if mask.sum() < 200: mask[:] = False
        if MAC and not mask.any() and getattr(self, "macEmptyTries", 0) >= 8:
            logger.info("docScan : rien de nouveau sur la table, plus de document")
            return None
        if MAC and not mask.any() and getattr(self, "macEmptyTries", 0) < 8:
            # 1.4 : l'entrant pose le document plus tard (ex. passeport réclamé) : on réessaie
            self.macEmptyTries = getattr(self, "macEmptyTries", 0) + 1
            try:
                time.sleep(0.5)
                return self.docScan(move = True)
            finally:
                self.macEmptyTries -= 1
        if MAC:
            # ne garder que le plus grand morceau d'un seul tenant (un objet mis de côté ou un reflet
            # ailleurs sur la table ne doit pas élargir le cadre du document)
            from scipy import ndimage
            labels, n = ndimage.label(ndimage.binary_dilation(mask, iterations = 3))
            if n > 1:
                sizes = ndimage.sum(mask, labels, range(1, n + 1))
                mask &= labels == (int(np.argmax(sizes)) + 1)
        ys, xs = np.where(mask)
        offs = (min(xs), min(ys))
        docImg = Image.fromarray(docImg).crop(offs + (max(xs) + 1, max(ys) + 1))

        if MAC and getattr(self, "macAsideDepth", 0) < 3:
            # 1.4 : cadre (« Recognition ») glissé sur la table comme un document : on l'accroche au mur
            a = np.asarray(docImg).astype(int)
            gold  = (np.abs(a - (219, 182, 103)).max(axis = -1) <= 4).mean()
            cream = (np.abs(a - (245, 243, 214)).max(axis = -1) <= 4).mean()
            green = (np.abs(a - (125, 173, 146)).max(axis = -1) <= 4).mean()
            slate = (np.abs(a - ( 89, 115, 123)).max(axis = -1) <= 4).mean()
            if green > 0.3 and slate > 0.15:
                # fanion « Arskickers » : trop grand pour rester sur la table sans gêner (il revenait sous les
                # documents) ; on l'accroche au mur comme le ferait AllEndings.day20 (banner)
                logger.info("fanion Arskickers glissé sur la table : accroché au mur")
                at = (TABLE_AREA[0] + offs[0] + docImg.size[0] // 2, TABLE_AREA[1] + offs[1] + docImg.size[1] // 2)
                self.moveTo(at)
                self.dragTo(MAC_WALL_POS)
                self.macPennantOnWall = True
                time.sleep(0.5)
                self.macAsideDepth = getattr(self, "macAsideDepth", 0) + 1
                try:
                    return self.docScan(move = move)
                finally:
                    self.macAsideDepth -= 1
            if gold > 0.15 and cream > 0.15:
                logger.info("cadre glissé sur la table : accroché au mur")
                at = (TABLE_AREA[0] + offs[0] + docImg.size[0] // 2, TABLE_AREA[1] + offs[1] + docImg.size[1] // 2)
                self.moveTo(at)
                self.dragTo(MAC_WALL_POS)
                time.sleep(1)
                self.macAsideDepth = getattr(self, "macAsideDepth", 0) + 1
                try:
                    return self.docScan(move = move)
                finally:
                    self.macAsideDepth -= 1

        if MAC and docImg.size[0] < 100 and docImg.size[1] < 100 and getattr(self, "macAsideDepth", 0) < 3:
            # 1.4 : petit objet laissé sur le comptoir (ex. cadeau de Jorji) : on le pose dans un coin
            # de la table, hors des emplacements du bot, puis on prend le vrai document suivant.
            logger.info(f"docScan : petit objet {docImg.size} mis de côté")
            self.moveTo(PAPER_SCAN_POS)
            self.dragTo(MAC_ASIDE_POS)
            self.macAsideDepth = getattr(self, "macAsideDepth", 0) + 1
            try:
                return self.docScan(move = True)
            finally:
                self.macAsideDepth -= 1

        if MAC and TAS.macIsMoney(docImg):
            # 1.4 : billet (pot-de-vin) posé sur le comptoir : ce n'est pas un document à rendre ; on le
            # laisse sur la table, à l'écart des emplacements du bot (il est encaissé en fin d'entrant)
            logger.info(f"docScan : billet {docImg.size} (pot-de-vin) laissé de côté sur la table")
            self.moveTo(PAPER_SCAN_POS)
            self.dragTo(MAC_MONEY_POS)
            if self.counterEmpty(): return None
            self.moveTo(PAPER_POS)
            return self.docScan(move = move)

        matched = next((D for D in TAS.DOCUMENTS if D.checkMatch(docImg)), None)
        if matched is None and MAC:
            # 1.4 : teintes des documents décalées (±1 à ±3) : titre comparé à 4 près (>= 90 % des pixels)
            for D in TAS.DOCUMENTS:
                layout = getattr(D, "LAYOUT", None) or {}
                ref = getattr(D, "LABEL", None)
                if ref is None: ref = (getattr(D, "BACKGROUNDS", None) or {}).get("label")
                if "label" not in layout or ref is None: continue
                got = np.asarray(docImg.crop(layout["label"])).astype(int); ref = np.asarray(ref).astype(int)
                if got.shape == ref.shape and (np.abs(got - ref) <= 4).all(axis = -1).mean() >= 0.90:
                    matched = D
                    logger.info(f"docScan : {D.__name__} reconnu à 4 près")
                    break
        for Document in ([matched] if matched is not None else []):
            if True:
                doc = Document(docImg, offs)

                if self.doConfiscate and self.currRun.confiscatePassportWhen(doc):
                    self.confiscate = True

                if TAS.SETTINGS["debug"]: logger.info(doc)
                return doc

        if self.poison:
            self.poison = False

            if self.date != TAS.DAY_20:
                raise TASException(f"Unable to use poison on day {dateToDay(self.date)}")

            self.moveTo(SLOTS[-1])
            self.dragTo(PAPER_SCAN_POS)

            # open poison
            self.click((820, 505))
            self.click((740, 400))
            self.click((670, 455))

            # drag over passport and apply
            self.dragTo((520, 355))
            self.click((790, 370))

            # put aside
            self.dragTo(SLOTS[-1])

        type_ = None
        for passportType in TAS.PASSPORT_TYPES:
            if np.array_equal(np.asarray(docImg.crop(passportType.layout.label)), passportType.backgrounds.label):
                type_ = passportType
                break
        if type_ is None and MAC:
            # 1.4 : l'étiquette du pays a été redessinée (teinte ±1, lettres retracées ou espacées
            # autrement) : on compare par corrélation, avec quelques pixels de jeu, et on garde le
            # pays nettement en tête.
            # Score = ressemblance de la page entière avec la page vierge du pays (motifs propres à
            # chaque pays) + la moitié de la ressemblance de l'étiquette.
            gray = np.asarray(docImg.convert("L")).astype(np.float32)
            scores = []
            for passportType in TAS.PASSPORT_TYPES:
                x0, y0, x1, y1 = passportType.layout.label; m = 4
                region = gray[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m]
                ref = np.asarray(Image.fromarray(np.asarray(passportType.backgrounds.label)).convert("L")).astype(np.float32)
                if region.shape[0] < ref.shape[0] or region.shape[1] < ref.shape[1]: continue
                labelScore = float(cv2.matchTemplate(region, ref, cv2.TM_CCOEFF_NORMED).max())
                page = TAS.macBlankPage(passportType)
                pageScore = float(cv2.matchTemplate(gray, page, cv2.TM_CCOEFF_NORMED)[0, 0]) if page.shape == gray.shape else 0.0
                scores.append((pageScore + labelScore / 2, passportType))
            scores.sort(key = lambda s: -s[0])
            if scores and scores[0][0] >= 0.9 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.05):
                type_ = scores[0][1]
                logger.info(f"docScan : passeport {type_.nation.name} reconnu par ressemblance ({scores[0][0]:.2f})")
        if type_ is None:
            if MAC:  # diagnostic : document non reconnu, on garde les images pour comprendre
                dbg = os.path.join(TAS.PROGRAM_DIR, "mac", "captures", "docscan_inconnu", time.strftime("%H%M%S"))
                os.makedirs(dbg, exist_ok = True)
                Image.fromarray(before).save(os.path.join(dbg, "avant.png"))
                self.getScreen().save(os.path.join(dbg, "apres_ecran.png"))
                docImg.save(os.path.join(dbg, "document.png"))
                logger.warning(f"docScan : document non reconnu (images dans {dbg})")
            return None

        if self.date == TAS.DAY_1: return type_.nation

        passport = Passport(docImg, offs, type_)

        if self.doConfiscate and self.currRun.confiscatePassportWhen(passport):
            self.confiscate = True

        if TAS.SETTINGS["debug"]: logger.info(passport)
        return passport

    def fastPassportScan(self, before: np.ndarray, after: np.ndarray) -> Nation:
        papers = np.asarray(bgFilter(before, after))
        gray   = rgb2gray(papers)

        for i in range(3): # tries no rotation, max 45 degree rotation, and max 90 degree rotation
            rotated = Image.fromarray(papers)

            if i != 0:
                skew = determine_skew(gray, angle_pm_90 = bool(i - 1))
                if skew is not None:
                    rotated = Image.fromarray((rotate(papers, skew, resize = True) * 255).astype(np.uint8))

            for passportType in TAS.PASSPORT_TYPES:
                if passportType.nation in (Nation.ANTEGRIA, Nation.UNITEDFED, Nation.OBRISTAN): continue # only used on day 1, and these passports can't appear
                if pg.locate(passportType.outerTexture, rotated, grayscale = False, confidence = 0.6) is not None:
                    return passportType.nation

    def interrogate(self) -> None:
        self.click(INTERROGATE_BUTTON)
        time.sleep(0.35) # otherwise it doesn't rly work

    def getRulebook(self) -> dict[str, dict | tuple[int, int]]:
        if self.date < TAS.DAY_27:
            return RULEBOOK
        return RULEBOOK_DAY_27

    def interrogateFailsafe(self) -> bool:
        # we allow if we hit the failsafe in final check.
        # might get citations, but whatever, it doesn't really happen.
        # it's just here to avoid problems

        time.sleep(INSPECT_ALPHACHANGE_TIME)
        before = np.asarray(self.getScreen().crop(TABLE_AREA))
        time.sleep(INSPECT_TIME - INSPECT_ALPHACHANGE_TIME)
        msg = bgFilter(before, np.asarray(self.getScreen().crop(TABLE_AREA)))

        if (
            pg.locate(TAS.MATCHING_DATA,  msg, confidence = 0.6) is None and
            pg.locate(TAS.NO_CORRELATION, msg, confidence = 0.6) is None
        ): return False

        self.click(INSPECT_BUTTON)
        return True

    def interrogateMissingDoc(self, rule: str) -> bool:
        self.moveTo(RULEBOOK_POS)
        self.dragTo(PAPER_SCAN_POS)
        self.click(self.getRulebook()["basic-rules"]["pos"])
        self.click(INSPECT_BUTTON)
        self.click(self.getRulebook()["basic-rules"][rule])
        self.click(NO_PASSPORT_CLICK_POS)

        cond = self.interrogateFailsafe()
        if not cond:
            time.sleep(INSPECT_INTERROGATE_TIME - INSPECT_TIME)
            self.interrogate()

        return cond

    def noPassport(self, *, backToIndex: bool = True) -> None:
        self.interrogateMissingDoc("entrants-must-have-passport")

        if backToIndex:
            self.click(RULEBOOK_BOOKMARK_BUTTON)

        self.moveTo(PAPER_SCAN_POS)
        self.dragTo(RULEBOOK_POS)

    def giveAllGiveAreaDocs(self, before: np.ndarray, *, delay: bool = False) -> None:
        stuck = 0; last = None
        while True:
            screen = self.getScreen()

            if np.array_equal(before, np.asarray(screen.crop(GIVE_AREA))): break

            if MAC:
                # 1.4 : certains objets posés sur le comptoir sont pour l'inspecteur (prospectus de Jorji,
                # passeport offert...) : l'entrant ne les reprend jamais. On s'arrête après 3 essais sans effet.
                cur = np.asarray(screen.crop(GIVE_AREA))
                if last is not None and np.abs(cur.astype(int) - last.astype(int)).mean() < 2: stuck += 1
                else: stuck = 0
                last = cur
                if stuck >= 3:
                    logger.info("objet sur le comptoir que l'entrant ne reprend pas : on le laisse")
                    break

            # needed in some edge cases so it doesn't get stuck
            if self.checkDayEnd and pg.locate(TAS.BUTTONS["sleep"], screen) is not None: break

            self.moveTo(PAPER_POS)
            self.dragTo(PERSON_POS)
            if delay: time.sleep(0.5)

    def denyAndGiveWithReason(self, *, close: bool = False, waitClose: bool = True) -> None:
        if self.handleConfiscateAndDetain(PAPER_SCAN_POS): return
        if MAC: self.macEnsureInspectOff()

        self.click(STAMP_ENABLE)
        time.sleep(STAMP_OPEN_TIME)
        self.click(STAMP_DENY)

        self.moveTo(PAPER_SCAN_POS)
        self.dragTo(PASSPORT_REASON_POS)
        self.click(REASON_STAMP)

        if close:
            time.sleep(0.25)
            self.click(STAMP_DISABLE)
            if waitClose: time.sleep(STAMP_CLOSE_TIME)

        self.moveTo(PASSPORT_REASON_POS)
        self.dragToWithGive(PERSON_PASSPORT_POS)

    def passportCheck(self, before: np.ndarray, befCheck: bool, denyWhen: Callable[[Passport], bool]) -> bool:
        if denyWhen(self.documentStack.passport):
            cond = befCheck and not np.array_equal(before, np.asarray(self.getScreen().crop(GIVE_AREA)))

            # speedrun strategy - weight discrepancy: if we get a weight discrepancy after
            # a specific entrant, on some days, bombers are randomly generated and can end day early
            if self.allowWrongWeight and self.wrongWeight:
                self.allowAndGive(
                    close = self.documentStack.mulDocs(),
                    waitClose = cond
                )
            elif self.date >= TAS.DAY_18 and not self.skipReason:
                self.denyAndGiveWithReason(
                    close = self.documentStack.mulDocs(),
                    waitClose = cond
                )
            else:
                self.skipReason = False

                self.denyAndGive(
                    close = self.documentStack.mulDocs(),
                    waitClose = cond
                )

            t = time.time()
            if cond:
                self.giveAllGiveAreaDocs(before)
                if self.documentStack.mulDocs():
                    t = STAMP_CLOSE_TIME - (time.time() - t)
                    if t > 0: time.sleep(t)

            if self.documentStack.mulDocs(): self.giveAllDocs()
            return True
        return False

    def multiDocNoPassport(self, denyWhen: Callable[[Passport], bool], forceAllow: bool = False) -> bool:
        if self.documentStack.passport is None:
            if MAC: self.moveTo(MAC_NEUTRAL_POS)  # 1.4 : le pointeur apparaît sur les captures
            before = np.asarray(self.getScreen().crop(GIVE_AREA))
            self.noPassport()

            def handleSlip(slipAt) -> bool:
                time.sleep(0.25)

                if not forceAllow:
                    self.moveTo(slipAt)
                    self.dragTo(VISA_SLIP_DENY_POS)

                self.click(STAMP_ENABLE)
                time.sleep(STAMP_OPEN_TIME)

                if forceAllow:
                    self.click(STAMP_APPROVE)
                else:
                    self.click(STAMP_DENY)

                    if self.date >= TAS.DAY_18 and not self.skipReason:
                        self.moveTo(VISA_SLIP_DENY_POS)
                        self.dragTo(PASSPORT_REASON_POS)
                        self.click(REASON_STAMP)

                if len(self.documentStack) != 0:
                    time.sleep(0.25)
                    self.click(STAMP_DISABLE)
                    wait = True
                else: wait = False

                t = time.time()
                self.giveAllGiveAreaDocs(before)

                if   forceAllow:                                      self.moveTo(VISA_SLIP_ALLOW_POS)
                elif self.date >= TAS.DAY_18 and not self.skipReason: self.moveTo(PASSPORT_REASON_POS)
                else:                                                 self.moveTo(VISA_SLIP_DENY_POS)

                self.dragToWithGive(PERSON_PASSPORT_POS)

                if wait:
                    t = STAMP_CLOSE_TIME - (time.time() - t)
                    if t > 0: time.sleep(t)

                self.giveAllDocs()
                return True

            while True:
                if MAC: self.moveTo(MAC_NEUTRAL_POS)
                screen = self.getScreen()
                slip = pg.locate(TAS.VISA_SLIP, screen, confidence = 0.75 if MAC else 0.9)  # 1.4 : texte décalé d.1 px
                if not np.array_equal(before, np.asarray(screen.crop(GIVE_AREA))):
                    if not MAC: break
                    # 1.4 : le comptoir bouge aussi quand l'entrant pose son visa temporaire : on vérifie
                    # le visa avant de conclure à un passeport
                    time.sleep(0.6)
                    slip = slip or pg.locate(TAS.VISA_SLIP, self.getScreen(), confidence = 0.75)
                    if slip is None: break

                if slip is not None:
                    return handleSlip(onTable(centerOf(VISA_SLIP_AREA)))

            time.sleep(0.5)
            self.moveTo(PAPER_POS)
            doc = self.docScan(move = False)
            self.documentStack.passport = doc
            self.moveTo(PAPER_SCAN_POS)
            if MAC and doc is None:
                # 1.4 : le visa temporaire posé au comptoir n'est pas reconnu tant qu'il n'est pas sur la table
                box = pg.locate(TAS.VISA_SLIP, self.getScreen(), confidence = 0.7)
                if box is not None:
                    logger.info("visa temporaire reconnu sur la table après coup")
                    c = pg.center(box)
                    return handleSlip((int(c.x), int(c.y)))
            if MAC and type(doc) is not Passport:
                raise TASException(f"multiDocNoPassport : attendu un passeport ou un visa, reçu {type(doc).__name__}")
            if self.passportCheck(before, False, denyWhen):
                return True
        return False

    def checkDiscrepancies(self, doc: Document | Passport) -> bool:
        res = getattr(self.currRun, f"check{type(doc).__name__}Discrepancies")(doc)
        # 1.4 : l'interrogatoire ne referme pas toujours le mode inspection ; laissé ouvert, il fait tomber
        # dans le vide tous les gestes suivants (passeport jamais tamponné, l'entrant refuse tout)
        if MAC and res: self.macEnsureInspectOff()
        return res

    MAC_MONEY_RGB: ClassVar[tuple] = ((157, 158, 177), (114, 100, 121), (177, 177, 173), (145, 139, 157))

    @staticmethod
    def macIsMoney(docImg) -> bool:
        """Billet de banque arstotzkan (palette mauve-gris propre aux billets) ?"""
        a = np.asarray(docImg.convert("RGB")).astype(int).reshape(-1, 3)
        hit = np.zeros(len(a), bool)
        for c in TAS.MAC_MONEY_RGB: hit |= (np.abs(a - c) <= 3).all(axis = -1)
        return hit.mean() >= 0.6

    def counterEmpty(self) -> bool:
        """Le comptoir est-il vide (identique à lastGiveArea) ? Sur Mac / 1.4, les entrants posent parfois
        leurs papiers en deux fois : on laisse 1,2 s à un éventuel document en retard avant de conclure."""
        if not np.array_equal(self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA))): return False
        if not MAC: return True
        for _ in range(6):
            time.sleep(0.2)
            if not np.array_equal(self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA))): return False
        return True

    def getAllDocs(self, *, nextCheck: bool = True) -> tuple[bool, bool]:
        if nextCheck:
            if self.next(): return True, False
        else:
            self.documentStack.reset()
            self.transcription.reset()

        discrepancy = False
        while True:
            self.moveTo(PAPER_POS)
            doc: Document | Passport = self.docScan(move = False)
            self.moveTo(PAPER_SCAN_POS)
            if MAC and doc is None and self.counterEmpty(): break

            if type(doc) is Passport:
                self.documentStack.passport = doc

                if self.needId:
                    discrepancy |= self.checkDiscrepancies(doc)
                elif self.passportCheck(
                    self.lastGiveArea, True,
                    lambda x: discrepancy or self.checkDiscrepancies(x)
                ): return False, True

                if self.counterEmpty(): break

                self.documentStack.push(doc)
            else:
                if (discrepancy and self.needId) or ((not discrepancy) and doc is not None and self.checkDiscrepancies(doc)):
                    if type(doc) is ArstotzkanID:
                        self.needId = False

                    if self.documentStack.passport is None or self.needId: discrepancy = True
                    else:
                        self.documentStack.push(doc)
                        self.moveTo(SLOTS[0])

                        # check "speedrun strategy - weight discrepancy"
                        if self.allowWrongWeight and self.wrongWeight:
                            self.dragTo(PASSPORT_ALLOW_POS)
                            self.allowAndGive(close = True, waitClose = False)
                        else:
                            self.dragTo(PASSPORT_DENY_POS)

                            if self.date >= TAS.DAY_18 and not self.skipReason:
                                self.denyAndGiveWithReason(close = True, waitClose = False)
                            else:
                                self.skipReason = False
                                self.denyAndGive(close = True, waitClose = False)

                        t = time.time()
                        self.giveAllGiveAreaDocs(self.lastGiveArea)
                        t = STAMP_CLOSE_TIME - (time.time() - t)
                        if t > 0: time.sleep(t)

                        self.giveAllDocs()
                        return False, True
                elif type(doc) is ArstotzkanID: self.needId = False

                if MAC and doc is None:
                    # 1.4 : rien de lisible (objet, lecture ratée) : on ne l'empile pas, on prend la suite
                    self.macNoneScans = getattr(self, "macNoneScans", 0) + 1
                    if self.macNoneScans <= 4: continue
                    if len(self.documentStack) >= len(SLOTS) - 2:
                        logger.warning("plus de place pour des documents illisibles : on arrête de les ranger")
                        self.macNoneScans = 0
                        break
                self.macNoneScans = 0
                self.documentStack.push(doc)

                if self.counterEmpty(): break

        self.needId = False
        return False, self.multiDocNoPassport(
            lambda x: discrepancy or self.checkDiscrepancies(x),
        )

    def noConfiscate(self, fn: Callable):
        tmp = self.doConfiscate
        self.doConfiscate = False
        res = fn()
        self.doConfiscate = tmp
        return res

    def multiDocAction(self, allow: bool, *, nextCheck: bool = True, force: bool = False) -> bool:
        if nextCheck:
            if self.next(): return True

        self.documentStack.reset()
        while True:
            self.moveTo(PAPER_POS)
            doc = self.noConfiscate(lambda: self.docScan(move = False))
            self.moveTo(PAPER_SCAN_POS)
            if MAC and doc is None and self.counterEmpty(): break

            if type(doc) is Passport:
                if allow:
                    self.dragTo(PASSPORT_ALLOW_POS)
                    self.allowAndGive(close = self.documentStack.mulDocs())
                else:
                    self.denyAndGive(close = self.documentStack.mulDocs())

                if not np.array_equal(self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA))):
                    self.giveAllGiveAreaDocs(self.lastGiveArea)

                if self.documentStack.mulDocs(): self.giveAllDocs()
                return False

            self.documentStack.push(doc)

            if self.counterEmpty(): break

        if self.multiDocNoPassport(lambda _: not allow, forceAllow = force and allow): return

        self.dragTo(PASSPORT_ALLOW_POS)
        self.allowAndGive(close = self.documentStack.mulDocs())
        if not np.array_equal(self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA))):
            self.giveAllGiveAreaDocs(self.lastGiveArea)
        if self.documentStack.mulDocs(): self.giveAllDocs()
        return False

    def giveAllDocs(self) -> None:
        while self.documentStack.pop() is not None: pass
        self.documentStack.reset()

    def compareDocs(self, leftPos: int, rightPos: int, moved: bool = True) -> None:
        self.moveTo(SLOTS[rightPos])
        if leftPos < 2: # the click will interfere with document we just placed
            self.dragTo(SLOTS[-1])
        else:
            self.dragTo(RIGHT_SCAN_SLOT)

        if moved: self.moveTo(SLOTS[leftPos])
        self.dragTo(LEFT_SCAN_SLOT)

        if leftPos < 2:
            self.moveTo(SLOTS[-1])
            self.dragTo(RIGHT_SCAN_SLOT)

        self.click(INSPECT_BUTTON)

    def comparePassportAndDoc(self, pos: int) -> None:
        self.compareDocs(0, pos, self.documentStack.moved)

    def putCompareDocsBack(self, leftPos: int, rightPos: int) -> None:
        self.moveTo(RIGHT_SCAN_SLOT)
        self.dragTo(SLOTS[rightPos])

        self.moveTo(LEFT_SCAN_SLOT)
        self.dragTo(SLOTS[leftPos])

    def interrogateAndDeny(self, leftPos: int, rightPos: int, delaySub: float = 0) -> None:
        time.sleep(INSPECT_INTERROGATE_TIME - delaySub)
        self.interrogate()

        self.putCompareDocsBack(leftPos, rightPos)

        self.moveTo(SLOTS[0])
        self.dragTo(PASSPORT_DENY_POS)
        self.denyAndGiveWithReason(close = True)

    def interrogateAndDenyWithPassport(self, pos: int, delaySub: float = 0) -> None:
        time.sleep(INSPECT_INTERROGATE_TIME - delaySub)
        self.interrogate()

        self.moveTo(RIGHT_SCAN_SLOT)
        if pos < 3:
            self.dragTo(SLOTS[-1])
        else:
            self.dragTo(SLOTS[pos])

        self.moveTo(LEFT_SCAN_SLOT)
        self.dragTo(PASSPORT_DENY_POS)
        self.denyAndGiveWithReason(close = True)

        if pos < 3:
            self.moveTo(SLOTS[-1])
            self.dragTo(SLOTS[pos])

    def allowWithPassport(self, pos: int) -> None:
        self.moveTo(RIGHT_SCAN_SLOT)
        if pos < 3:
            self.dragTo(SLOTS[-1])
        else:
            self.dragTo(SLOTS[pos])

        self.moveTo(LEFT_SCAN_SLOT)
        self.dragTo(PASSPORT_ALLOW_POS)
        self.allowAndGive(close = True)

        if pos < 3:
            self.moveTo(SLOTS[-1])
            self.dragTo(SLOTS[pos])

    def putRulebookBack(self) -> None:
        self.click(RULEBOOK_BOOKMARK_BUTTON)
        self.moveTo(PAPER_SCAN_POS)
        self.dragTo(RULEBOOK_POS)

    def missingDoc(self, rule: str, Type_: Type[Document]) -> bool:
        self.interrogateMissingDoc(rule)
        self.putRulebookBack()

        if self.newData:
            tmp = self.lastGiveArea
            self.lastGiveArea = np.asarray(self.getScreen().crop(GIVE_AREA))

            given = self.transcription.waitFor(lambda: self.transcription.getMissingDocGiven(Type_.__name__),
                                               timeout = 10 if MAC else None)
            if MAC and given is None:
                # réponse illisible : l'entrant a-t-il posé quelque chose sur le comptoir ?
                # on compare à l'état d'avant l'entrant (tmp) : la référence prise juste au-dessus peut l'avoir été
                # pendant le fondu du mode inspection, et tout le comptoir paraît alors avoir changé
                given = self.macCounterChanged(tmp)
                logger.info(f"document manquant : réponse non lue, papier posé au comptoir = {given}")
            if given:
                if MAC:
                    # 1.4 : l'entrant pose parfois le papier avant la prise de référence du comptoir : on
                    # attend 3 s au plus un changement, puis on prend ce qui est sur le comptoir
                    start = time.time()
                    while time.time() - start < 3 and np.array_equal(
                        self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA))): time.sleep(0.1)
                    time.sleep(0.5)
                else:
                    self.waitForGiveAreaChange(update = False)
                # comptoir vide : docScan ramasserait à la place le passeport posé sur la table
                doc = None if MAC and not self.macCounterChanged(tmp) else self.docScan()

                if MAC and doc is None:
                    # rien de reconnaissable n'a été donné : c'est un refus (« Yes I know. I just told you that. »)
                    logger.info("document manquant : rien de reconnu au comptoir, l'entrant ne l'a pas")
                else:
                    discrepancy = self.checkDiscrepancies(doc)
                    self.moveTo(PAPER_SCAN_POS)
                    self.documentStack.push(doc)
                    if not discrepancy:
                        self.lastGiveArea = tmp
                        return False

            self.lastGiveArea = tmp

        if self.documentStack.moved:
            self.moveTo(SLOTS[0])
            self.dragTo(PASSPORT_DENY_POS)

        self.denyAndGiveWithReason(close = True)
        self.giveAllDocs()
        self.giveAllGiveAreaDocs(self.lastGiveArea)
        return True

    # guns and attacks
    def getTranqGun(self) -> None:
        # wait for keyhole
        while pg.locate(TAS.TRANQ_GUN_KEYHOLE, self.getScreen()) is None: pass
        time.sleep(0.5)
        # open rifle
        self.moveTo(SLOTS[-1])
        self.dragTo(TRANQ_GUN_ENABLE_KEY_POS)
        # wait for darts
        while pg.locate(TAS.DARTS, self.getScreen().crop(TABLE_AREA)): pass
        time.sleep(GUN_BULLETS_APPEAR_TIME)
        # click on darts
        self.click(pg.center(pg.locate(TAS.DARTS, self.getScreen())))

    def getSniper(self) -> None:
        # wait for keyhole
        while pg.locate(TAS.SNIPER_KEYHOLE, self.getScreen()) is None: pass
        time.sleep(0.5)
        # open rifle
        self.moveTo(SLOTS[-1])
        self.dragTo(SNIPER_ENABLE_KEYPOS)
        # wait for bullets
        while pg.locate(TAS.BULLETS, self.getScreen().crop(TABLE_AREA)): pass
        time.sleep(GUN_BULLETS_APPEAR_TIME)
        # click on bullets
        self.click(pg.center(pg.locate(TAS.BULLETS, self.getScreen())))

    def detectPeople(self, area: tuple[int, int, int, int], *, tranq: bool = False) -> tuple[tuple[int, int], ...]:
        ys, xs = np.where((np.asarray(self.getScreen().crop(area)) == PEOPLE_COLOR).all(axis = -1))
        if tranq:
            return (
                offsetPoint((xs[0           ], ys[0           ]), area[:2]),
                offsetPoint((xs[len(xs) // 2], ys[len(ys) // 2]), area[:2]),
                offsetPoint((xs[-1          ], ys[-1          ]), area[:2])
            )
        else:
            return (
                offsetPoint((xs[ 0], ys[ 0]), area[:2]),
                offsetPoint((xs[-1], ys[-1]), area[:2])
            )

    def macInspectOn(self, screen = None) -> bool:
        """Mode « surligner les incohérences » actif (bandeau rouge HIGHLIGHT DISCREPANCIES en bas à droite) ?"""
        a = np.asarray((screen or self.getScreen()).crop((800, 645, 1080, 672))).astype(int)
        return int(((a[..., 0] > 150) & (a[..., 1] < 80) & (a[..., 2] < 80)).sum()) >= 300

    MAC_DRAWER_PANEL_RGB: ClassVar[tuple] = (189, 181, 166)

    def macDrawerOpen(self, screen = None) -> bool:
        """Tiroir des passeports confisqués ouvert (grand panneau beige au milieu de la table) ?"""
        a = np.asarray((screen or self.getScreen()).crop((430, 300, 650, 440)).convert("RGB")).astype(int)
        return (np.abs(a - TAS.MAC_DRAWER_PANEL_RGB).max(axis = -1) <= 3).mean() >= 0.6

    def macCloseDrawerIfOpen(self, wait: float = 0) -> bool:
        """Referme le tiroir des confiscations s'il est ouvert (en l'attendant jusqu'à `wait` s)."""
        t = time.time()
        while not self.macDrawerOpen():
            if time.time() - t >= wait: return False
            time.sleep(0.3)
        time.sleep(0.4)
        logger.info("tiroir des confiscations resté ouvert : on le referme")
        for _ in range(3):
            self.click(PASSPORT_CONFISCATE_POS)
            time.sleep(PASSPORT_DRAWER_CLOSE_TIME + 0.3)
            if not self.macDrawerOpen(): return True
        logger.warning("tiroir des confiscations : impossible de le refermer")
        return True

    def macEnsureInspectOff(self) -> None:
        """Laisse 1,2 s au bandeau rouge pour disparaître de lui-même, puis referme le mode s'il est resté."""
        t = time.time()
        while self.macInspectOn():
            if time.time() - t > 1.2:
                self.macExitInspect()
                return
            time.sleep(0.15)

    def macExitInspect(self) -> None:
        """1.4 : le mode inspection resté actif assombrit la table et fausse la lecture des documents."""
        if self.macInspectOn():
            logger.info("mode inspection resté actif : on le referme avant de lire les documents")
            # le bandeau rouge met près d'une seconde à disparaître : recliquer trop tôt réactive le mode
            for attempt in range(2):
                self.click(INSPECT_BUTTON)
                t = time.time()
                while time.time() - t < 2.0:
                    time.sleep(0.25)
                    if not self.macInspectOn(): return
            logger.warning("mode inspection : impossible de le refermer")

    def macPennantOnTableNear(self, at, r = 120) -> bool:
        a = np.asarray(self.getScreen().crop((at[0] - r, at[1] - r, at[0] + r, at[1] + r))).astype(int)
        green = (np.abs(a - (125, 173, 146)) <= 4).all(axis = -1).sum()
        return green >= 1500

    def macTakePennantFromWall(self, to: tuple[int, int]) -> None:
        """Mac / 1.4 : décroche le fanion du mur et le pose en `to`. Le cadre du jour 20 peut être accroché
        par-dessus : on décroche d'abord l'objet du dessus, et si ce n'est pas le fanion, on prend le fanion
        puis on raccroche le cadre."""
        def drag(a, b):
            self.moveTo(a); time.sleep(0.15); self.mouseDown(); time.sleep(0.15)
            self.moveTo(((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)); self.moveTo(b); time.sleep(0.15)
            self.mouseUp(); time.sleep(0.5)
        park = (560, 430)
        drag(MAC_WALL_POS, park)
        if self.macPennantOnTableNear(park):
            logger.info("fanion décroché du mur")
            drag(park, to)
            return
        logger.info("cadre décroché (il couvrait le fanion) : on prend le fanion, puis on raccroche le cadre")
        drag(MAC_WALL_POS, to)
        drag(park, MAC_WALL_POS)
        if not self.macPennantOnTableNear(to):
            logger.warning("fanion introuvable sur la table après décrochage")

    def macPeopleBlobs(self, area) -> list[tuple[float, float, int]]:
        from scipy import ndimage
        a = np.asarray(self.getScreen().crop(area)).astype(int)
        mask = (np.abs(a - PEOPLE_COLOR).max(axis = -1) <= 3)
        mask |= (np.abs(a - (3, 3, 3)).max(axis = -1) <= 2)  # fusil sorti : les silhouettes deviennent presque noires
        labels, n = ndimage.label(ndimage.binary_dilation(mask, iterations = 2))
        res = []
        for i in range(1, n + 1):
            ys, xs = np.where(mask & (labels == i))
            if len(xs) >= 12: res.append((area[0] + xs.mean(), area[1] + ys.mean(), len(xs)))
        return res

    def macShootTruckAttackers(self, *, timeout: float = 40, targets: int = 2) -> None:
        """Mac / 1.4, jour 31 : les deux agents d'EZIC sortent du camion (~(685, 90) et (685, 140)) puis
        marchent, l'un vers le mur, l'autre vers la cabine (s'il l'atteint, l'inspecteur meurt : retour au
        menu). On ne suit que les silhouettes nées au camion (pas la foule qui fuit) et on tire deux fois sur
        chacune, celle du bas d'abord."""
        area, truck = (380, 55, 780, 236), (470, 60, 780, 236)  # à droite de la foule qui fuit (x < 450)
        inTruck = lambda b: truck[0] <= b[0] <= truck[2] and truck[1] <= b[1] <= truck[3]
        start = time.time(); tracks = []
        while len(tracks) < 2 and time.time() - start < timeout:
            for b in self.macPeopleBlobs(area):
                if inTruck(b) and all((b[0] - t[0]) ** 2 + (b[1] - t[1]) ** 2 > 20 ** 2 for t in tracks):
                    tracks.append([b[0], b[1], 0.0, 0.0, time.time()])
            time.sleep(0.05)
        if not tracks:
            logger.warning("jour 31 : aucun assaillant vu à la sortie du camion"); return
        logger.info(f"jour 31 : assaillants repérés au camion : {[(int(t[0]), int(t[1])) for t in tracks]}")

        def update():
            blobs = self.macPeopleBlobs(area); now = time.time()
            for t in tracks:
                if not blobs: continue
                b = min(blobs, key = lambda b: (b[0] - t[0]) ** 2 + (b[1] - t[1]) ** 2)
                if (b[0] - t[0]) ** 2 + (b[1] - t[1]) ** 2 <= 60 ** 2:
                    dt = max(now - t[4], 1e-3)
                    t[2], t[3] = 0.5 * t[2] + 0.5 * (b[0] - t[0]) / dt, 0.5 * t[3] + 0.5 * (b[1] - t[1]) / dt
                    t[0], t[1], t[4] = b[0], b[1], now

        for t, maxShots in zip(sorted(tracks, key = lambda t: -t[1])[:targets], (2, 3)):   # celui du bas (vers la cabine) d'abord
            for shot in range(maxShots):
                for _ in range(6): update(); time.sleep(0.05)
                if shot > 0 and abs(t[2]) + abs(t[3]) < 8:
                    logger.info(f"assaillant immobile en ({int(t[0])}, {int(t[1])}) : touché"); break
                target = (int(t[0] + t[2] * 0.3), int(t[1] + t[3] * 0.3))
                logger.info(f"tir sur un assaillant en {target} (suivi depuis le camion, vitesse {t[2]:.0f},{t[3]:.0f} px/s)")
                self.click(target)
                time.sleep(0.6)

    def macShootRunners(self, area, *, shots: int, timeout: float = 20) -> None:
        """Mac / 1.4 : tire sur les assaillants qui courent (silhouettes sombres en mouvement), en visant
        un peu devant eux selon leur vitesse ; ignore les corps immobiles."""
        prev, prevT = self.macPeopleBlobs(area), time.time()
        start, fired = time.time(), 0
        while fired < shots and time.time() - start < timeout:
            time.sleep(0.05)
            cur, t = self.macPeopleBlobs(area), time.time()
            dt = max(t - prevT, 1e-3)
            moving = []
            for (x, y, n) in cur:
                if not prev: continue
                px, py, _ = min(prev, key = lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
                d2 = (px - x) ** 2 + (py - y) ** 2
                if 1.5 ** 2 <= d2 <= 40 ** 2:
                    moving.append((x, y, (x - px) / dt, (y - py) / dt))
            prev, prevT = cur, t
            if not moving: continue
            x, y, vx, vy = max(moving, key = lambda m: abs(m[2]) + abs(m[3]))
            lead = 0.25 + 0.12 * fired   # si on a raté, on vise un peu plus loin devant
            target = (int(x + vx * lead), int(y + vy * lead))
            logger.info(f"tir sur un assaillant en {target} (vu en {int(x)},{int(y)}, vitesse {vx:.0f},{vy:.0f} px/s)")
            self.click(target)
            fired += 1
            time.sleep(0.3)
            prev, prevT = self.macPeopleBlobs(area), time.time()

    def day15Bomb(self) -> None:
        # bomb on desk
        self.next()
        self.moveTo(PAPER_POS)
        self.dragTo(PAPER_SCAN_POS)
        # wait for screws
        while pg.locate(TAS.SCREW, self.getScreen().crop(TABLE_AREA)) is None: pass
        time.sleep(0.25)
        if MAC: return self.macDay15Bomb()
        # unscrew
        self.click((695, 405))
        self.click((800, 405))
        self.click((695, 490))
        self.click((800, 490))
        # wait for wires and calensk
        while pg.locate(TAS.WIRES, self.getScreen().crop(TABLE_AREA)) is None: pass
        while pg.locate(TAS.WIRES, self.getScreen().crop(TABLE_AREA)) is not None:
            # try to cut first wire
            self.click((735, 440))
            self.moveTo(TABLE_AREA[:2])
        # when cutting first wire succeeds, wires is no longer located,
        # so it falls here and cuts all other wires
        self.click((700, 440))
        self.click((785, 440))
        self.click((760, 440))
        # give bomb to calensk
        self.dragTo(PAPER_POS)
        self.giveAllGiveAreaDocs(self.lastGiveArea, delay = True)

    MAC_BOMB_AREA = (600, 340, 900, 560)
    MAC_WIRE_RGB  = (171, 79, 60)

    def macWireColumns(self) -> list[tuple[int, int, int]]:
        """Fils rouges de la bombe : liste (x centre, y médian, nb de pixels) de gauche à droite."""
        a = np.asarray(self.getScreen().crop(TAS.MAC_BOMB_AREA)).astype(int)
        red = np.abs(a - TAS.MAC_WIRE_RGB).max(axis = -1) <= 14
        cols = red.sum(axis = 0)
        res, x = [], 0
        while x < len(cols):
            if cols[x] >= 3:
                x0 = x
                while x < len(cols) and cols[x] >= 1: x += 1
                ys = np.where(red[:, x0:x].any(axis = 1))[0]
                n = int(red[:, x0:x].sum())
                if n >= 40:
                    res.append((TAS.MAC_BOMB_AREA[0] + (x0 + x) // 2, TAS.MAC_BOMB_AREA[1] + int(ys.min()) + 6, n))
            x += 1
        return res

    def macDay15Bomb(self) -> None:
        """1.4 : la bombe est un peu plus large ; vis et fils repérés à l'écran."""
        # dévisser : cliquer chaque vis repérée, jusqu'à ce qu'il n'en reste plus
        start = time.time()
        while time.time() - start < 25:
            tab = self.getScreen().crop(TABLE_AREA)
            screws = list(pg.locateAll(TAS.SCREW, tab, confidence = 0.85))
            if not screws: break
            done = []
            for b in screws:
                c = (int(b.left) + TABLE_AREA[0] + b.width // 2, int(b.top) + TABLE_AREA[1] + b.height // 2)
                if any(abs(c[0] - d[0]) < 10 and abs(c[1] - d[1]) < 10 for d in done): continue
                done.append(c)
                self.click(c)
            time.sleep(0.3)
        logger.info("bombe : vis retirées")
        # attendre les 4 fils
        start = time.time()
        while time.time() - start < 20:
            wires = self.macWireColumns()
            if len(wires) >= 4: break
            time.sleep(0.1)
        logger.info(f"bombe : fils repérés {[(w[0], w[1]) for w in wires]}")
        if len(wires) < 4:
            logger.warning("bombe : fils introuvables, coupe aux positions d'origine")
            wires = [(700, 440, 0), (735, 440, 0), (760, 440, 0), (785, 440, 0)]
        wires = sorted(wires[:4]) if len(wires) == 4 else sorted(wires, key = lambda w: -w[2])[:4]
        wires.sort()
        # le 2e fil se coupe quand Calensk le dit : on insiste jusqu'à ce qu'il change
        x, y, n0 = wires[1]
        box = (x - 14, y - 30, x + 14, y + 60)
        self.moveTo(TABLE_AREA[:2])
        time.sleep(0.1)
        ref = np.asarray(self.getScreen().crop(box))
        start = time.time()
        while time.time() - start < 40:
            self.click((x, y))
            self.moveTo(TABLE_AREA[:2])
            time.sleep(0.15)
            if (np.abs(np.asarray(self.getScreen().crop(box)).astype(int) - ref).max(axis = -1) > 20).sum() > 15: break
        for i in (0, 3, 2):
            self.click(wires[i][:2])
        logger.info("bombe : fils coupés")
        # rendre la bombe à Calensk
        self.dragTo(PAPER_POS)
        # 1.4 : un simple glisser ne suffit pas, le garde ne la prend qu'au bandeau GIVE (sinon il attend
        # et le bot klaxonne sans fin) ; on la saisit en son centre, puis repli sur le don classique
        time.sleep(0.5)
        for _ in range(2):
            if np.abs(np.asarray(self.getScreen().crop(GIVE_AREA)).astype(int) - self.lastGiveArea.astype(int)).mean() < 2: break
            self.moveTo((170, 515)); self.macLastFreePos = (170, 515)
            self.dragToWithGive(PERSON_POS)
            time.sleep(1)
        logger.info("bombe : rendue au garde")
        self.giveAllGiveAreaDocs(self.lastGiveArea, delay = True)

    # document handling
    def handleNoDocs(self) -> bool:
        if len(self.documentStack) == 0:
            if self.documentStack.moved:
                self.moveTo(SLOTS[0])
                self.dragTo(PASSPORT_DENY_POS)

            self.denyAndGive(close = False)
            return True
        return False

    def handleArstotzkanId(self) -> bool:
        if self.documentStack.passport.type_.nation == Nation.ARSTOTZKA:
            arstotzkanId: ArstotzkanID = self.documentStack.get(ArstotzkanID)

            if self.documentStack.moved: self.moveTo(SLOTS[0])
            if arstotzkanId is None or (
                arstotzkanId.birth != self.documentStack.passport.birth or
                arstotzkanId.name  != self.documentStack.passport.name
            ):
                if self.documentStack.moved: self.dragTo(PASSPORT_DENY_POS)
                self.denyAndGive(close = True)
            else:
                self.dragTo(PASSPORT_ALLOW_POS)
                self.allowAndGive(close = True)

            self.giveAllDocs()
            return True
        return False

    def handleEntryPermit(self) -> bool:
        entryPermit: EntryPermit = self.documentStack.get(EntryPermit)

        if entryPermit is None or (
            entryPermit.name   != self.documentStack.passport.name   or
            entryPermit.number != self.documentStack.passport.number
        ):
            if self.documentStack.moved:
                self.moveTo(SLOTS[0])
                self.dragTo(PASSPORT_DENY_POS)

            self.denyAndGive(close = True)
            self.giveAllDocs()
            return True
        return False

    def handlePurposeDuration(self) -> bool:
        entryPermit: EntryPermit = self.documentStack.get(EntryPermit)

        duration = self.transcription.waitFor(self.transcription.getDuration)
        purpose  = self.transcription.getPurpose()

        if self.documentStack.moved: self.moveTo(SLOTS[0])
        if MAC and (entryPermit.purpose != purpose or entryPermit.duration != duration):
            # 1.4 : la transcription peut encore montrer les répliques de l'entrant précédent au moment de
            # la lecture ; avant de refuser, on relit une page fraîche
            time.sleep(1.0)
            self.transcription.reset()
            duration = self.transcription.waitFor(self.transcription.getDuration)
            purpose  = self.transcription.getPurpose()
            logger.info(f"objet/durée relus : {purpose!r}/{duration!r}")
            # la relecture a déplacé la souris : sans ce retour, le passeport restait sur la table, jamais tamponné
            self.moveTo(SLOTS[0] if self.documentStack.moved else PAPER_SCAN_POS)
        if MAC: logger.info(f"objet/durée : permis {entryPermit.purpose}/{entryPermit.duration}, dit {purpose!r}/{duration!r}")
        if (
            entryPermit.purpose  != purpose or
            entryPermit.duration != duration
        ):
            if self.documentStack.moved: self.dragTo(PASSPORT_DENY_POS)
            self.denyAndGive(close = True)
            self.giveAllDocs()
            return True
        return False

    def handleWorkPass(self) -> bool:
        entryPermit: EntryPermit = self.documentStack.get(EntryPermit)

        if entryPermit.purpose == Purpose.WORK:
            workPass: WorkPass = self.documentStack.get(WorkPass)

            if workPass is None or (
                workPass.name != self.documentStack.passport.name or
                workPass.until < self.date + entryPermit.duration
            ):
                if self.documentStack.moved:
                    self.moveTo(SLOTS[0])
                    self.dragTo(PASSPORT_DENY_POS)

                self.denyAndGive(close = True)
                self.giveAllDocs()
                return True
        return False

    def handleDiplomaticAuth(self) -> bool:
        diplomaticAuth: DiplomaticAuth = self.documentStack.get(DiplomaticAuth)
        if diplomaticAuth is None: return False

        if self.documentStack.moved: self.moveTo(SLOTS[0])
        if (
            diplomaticAuth.name   != self.documentStack.passport.name   or
            diplomaticAuth.number != self.documentStack.passport.number or
            diplomaticAuth.nation != self.documentStack.passport.type_.nation
        ):
            if self.documentStack.moved: self.dragTo(PASSPORT_DENY_POS)
            self.denyAndGive(close = True)
        else:
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive(close = True)
        self.giveAllDocs()
        return True

    def handleIdSuppl(self) -> bool:
        idSupplement: IDSupplement = self.documentStack.get(IDSupplement)

        if idSupplement is None:
            if self.documentStack.moved:
                self.moveTo(SLOTS[0])
                self.dragTo(PASSPORT_DENY_POS)

            self.denyAndGive(close = True)
            self.giveAllDocs()
            return True
        return False

    def handleArstotzkanIdWithReason(self) -> bool:
        if self.documentStack.passport.type_.nation == Nation.ARSTOTZKA:
            arstotzkanId: ArstotzkanID = self.documentStack.get(ArstotzkanID)

            if arstotzkanId is None and self.missingDoc("citizens-must-have-id", ArstotzkanID):
                return True

            arstotzkanId    = self.documentStack.get(ArstotzkanID)
            arstotzkanIdPos = self.documentStack.getSlot(ArstotzkanID)

            birthDiscrepancy = arstotzkanId.birth != self.documentStack.passport.birth
            nameDiscrepancy  = arstotzkanId.name  != self.documentStack.passport.name

            if birthDiscrepancy or nameDiscrepancy:
                self.comparePassportAndDoc(arstotzkanIdPos)

                if birthDiscrepancy:
                    self.click(onTable(textFieldOffset(rightSlot(arstotzkanId.getTableBox("birth")[:2]))))
                    self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("birth")[:2]))))
                else:
                    self.click(onTable(textFieldOffset(rightSlot(arstotzkanId.getTableBox("last-name")[:2]))))
                    self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))

                if self.interrogateFailsafe():
                    self.allowWithPassport(arstotzkanIdPos)
                else:
                    self.interrogateAndDenyWithPassport(arstotzkanIdPos, INSPECT_TIME)
                self.giveAllDocs()
            else:
                if self.documentStack.moved: self.moveTo(SLOTS[0])
                self.dragTo(PASSPORT_ALLOW_POS)
                self.allowAndGive(close = True)
                self.giveAllDocs()

            return True

    def handleDiplomaticAuthWithReason(self) -> bool:
        diplomaticAuth: DiplomaticAuth = self.documentStack.get(DiplomaticAuth)
        if diplomaticAuth is None: return False

        diplomaticAuthPos = self.documentStack.getSlot(DiplomaticAuth)

        nameDiscrepancy   = diplomaticAuth.name   != self.documentStack.passport.name
        numberDiscrepancy = diplomaticAuth.number != self.documentStack.passport.number
        nationDiscrepancy = diplomaticAuth.nation != self.documentStack.passport.type_.nation

        if nameDiscrepancy or numberDiscrepancy or nationDiscrepancy:
            self.comparePassportAndDoc(diplomaticAuthPos)

            if nameDiscrepancy:
                self.click(onTable(rightSlot(centerOf(diplomaticAuth.getTableBox("name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))
            elif numberDiscrepancy:
                self.click(onTable(rightSlot(centerOf(diplomaticAuth.getTableBox("number")))))
                self.click(onTable(leftSlot(self.documentStack.passport.getNumberClick())))
            else:
                self.click(onTable(textFieldOffset(rightSlot(diplomaticAuth.getTableBox("nation")[:2]))))
                self.click(onTable(leftSlot(centerOf(self.documentStack.passport.getTableBox("label")))))

            if self.interrogateFailsafe():
                self.allowWithPassport(diplomaticAuthPos)
            else:
                self.interrogateAndDenyWithPassport(diplomaticAuthPos, INSPECT_TIME)
        else:
            if self.documentStack.moved: self.moveTo(SLOTS[0])
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive(close = True)
        self.giveAllDocs()
        return True

    def handleEntryPermitWithReason(self) -> bool:
        entryPermit: EntryPermit = self.documentStack.get(EntryPermit)

        if entryPermit is None and self.missingDoc("foreigners-require-entry-permit", EntryPermit):
            return True

        entryPermit    = self.documentStack.get(EntryPermit)
        entryPermitPos = self.documentStack.getSlot(EntryPermit)

        nameDiscrepancy   = entryPermit.name   != self.documentStack.passport.name
        numberDiscrepancy = entryPermit.number != self.documentStack.passport.number

        if nameDiscrepancy or numberDiscrepancy:
            self.comparePassportAndDoc(entryPermitPos)

            if nameDiscrepancy:
                self.click(onTable(rightSlot(centerOf(entryPermit.getTableBox("name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))
            else:
                self.click(onTable(rightSlot(centerOf(entryPermit.getTableBox("number")))))
                self.click(onTable(leftSlot(self.documentStack.passport.getNumberClick())))

            if self.interrogateFailsafe():
                self.allowWithPassport(entryPermitPos)
            else:
                self.interrogateAndDenyWithPassport(entryPermitPos, INSPECT_TIME)
            self.giveAllDocs()
            return True
        return False

    def handleWorkPassWithReason(self, PermitType: type) -> bool:
        permit: EntryPermit | AccessPermit = self.documentStack.get(PermitType)

        if permit.purpose == Purpose.WORK:
            workPass: WorkPass = self.documentStack.get(WorkPass)

            if workPass is None and self.missingDoc("workers-must-have-workpass", WorkPass):
                return True

            workPass    = self.documentStack.get(WorkPass)
            workPassPos = self.documentStack.getSlot(WorkPass)

            nameDiscrepancy     = workPass.name != self.documentStack.passport.name
            durationDiscrepancy = workPass.until < self.date + permit.duration

            if nameDiscrepancy:
                self.comparePassportAndDoc(workPassPos)
                self.click(onTable(rightSlot(centerOf(workPass.getTableBox("name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))

                if self.interrogateFailsafe():
                    self.allowWithPassport(workPassPos)
                else:
                    self.interrogateAndDenyWithPassport(workPassPos, INSPECT_TIME)
                self.giveAllDocs()
                return True
            elif durationDiscrepancy:
                self.moveTo(SLOTS[workPassPos])
                self.dragTo(PAPER_SCAN_POS)

                self.click(INSPECT_BUTTON)
                self.click(centerOf(workPass.getTableBox("until")))
                self.click(CLOCK_POS)

                if self.interrogateFailsafe():
                    self.moveTo(PAPER_SCAN_POS)
                    self.dragTo(SLOTS[workPassPos])

                    if self.documentStack.moved: self.moveTo(SLOTS[0])
                    else:                        self.moveTo(PAPER_SCAN_POS)

                    self.dragTo(PASSPORT_ALLOW_POS)
                    self.allowAndGive(close = True)
                else:
                    time.sleep(INSPECT_INTERROGATE_TIME - INSPECT_TIME)
                    self.interrogate()

                    self.moveTo(PAPER_SCAN_POS)
                    self.dragTo(SLOTS[workPassPos])

                    if self.documentStack.moved:
                        self.moveTo(SLOTS[0])
                        self.dragTo(PASSPORT_DENY_POS)

                    self.denyAndGiveWithReason(close = True)
                self.giveAllDocs()
                return True
        return False

    def handleIdSupplWithReason(self) -> bool:
        idSupplement: IDSupplement = self.documentStack.get(IDSupplement)

        if idSupplement is None and self.missingDoc("foreigners-require-idsuppl", IDSupplement):
            return True
        return False

    def handlePurposeDurationWithReason(self, PermitType: Type[EntryPermit | AccessPermit], alignFn: Callable[[tuple[int, int, int, int]], tuple[int, int]]) -> bool:
        duration = self.transcription.waitFor(self.transcription.getDuration)
        purpose  = self.transcription.getPurpose()

        permit: EntryPermit | AccessPermit = self.documentStack.get(PermitType)

        purposeDiscrepancy  = permit.purpose  != purpose
        durationDiscrepancy = permit.duration != duration

        if purposeDiscrepancy or durationDiscrepancy:
            purposePos  = self.transcription.getPurposePos()
            durationPos = self.transcription.getDurationPos()

            permitPos = self.documentStack.getSlot(PermitType)

            self.moveTo(SLOTS[permitPos])
            self.dragTo(RIGHT_SCAN_SLOT)

            self.moveTo(TRANSCRIPTION_POS)
            self.dragTo(LEFT_SCAN_SLOT)

            self.click(INSPECT_BUTTON)

            if purposeDiscrepancy:
                self.click(onTable(textFieldOffset(leftSlot(purposePos[:2]))))
                self.click(onTable(rightSlot(alignFn(permit.getTableBox("purpose")))))
            else:
                self.click(onTable(textFieldOffset(leftSlot(durationPos[:2]))))
                self.click(onTable(rightSlot(alignFn(permit.getTableBox("duration")))))

            if not self.interrogateFailsafe():
                time.sleep(INSPECT_INTERROGATE_TIME - INSPECT_TIME)
                self.interrogate()

            self.moveTo(LEFT_SCAN_SLOT)
            self.dragTo(TRANSCRIPTION_POS)

            self.moveTo(RIGHT_SCAN_SLOT)
            self.dragTo(SLOTS[permitPos])

        if self.documentStack.moved:
            self.moveTo(SLOTS[0])
        else:
            self.moveTo(PAPER_SCAN_POS)

        self.dragTo(PASSPORT_ALLOW_POS)
        self.allowAndGive(close = True) # entrants always correct themselves on wrong purposes or durations
        self.giveAllDocs()
        return True

    def handleGrantOfAsylumWithReason(self) -> bool:
        grantOfAsylum: GrantOfAsylum = self.documentStack.get(GrantOfAsylum)

        if grantOfAsylum is None and self.missingDoc("asylum-seekers-need-grant", GrantOfAsylum):
            return True

        grantOfAsylum    = self.documentStack.get(GrantOfAsylum)
        grantOfAsylumPos = self.documentStack.getSlot(GrantOfAsylum)

        nameDiscrepancy   = grantOfAsylum.name   != self.documentStack.passport.name
        numberDiscrepancy = grantOfAsylum.number != self.documentStack.passport.number
        nationDiscrepancy = grantOfAsylum.nation != self.documentStack.passport.type_.nation
        birthDiscrepancy  = grantOfAsylum.birth  != self.documentStack.passport.birth

        if nameDiscrepancy or numberDiscrepancy or nationDiscrepancy or birthDiscrepancy:
            self.comparePassportAndDoc(grantOfAsylumPos)

            if nameDiscrepancy:
                self.click(onTable(rightSlot(textFieldOffset(grantOfAsylum.getTableBox("first-name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))
            elif numberDiscrepancy:
                self.click(onTable(rightSlot(textFieldOffset(grantOfAsylum.getTableBox("number")))))
                self.click(onTable(leftSlot(self.documentStack.passport.getNumberClick())))
            elif nationDiscrepancy:
                self.click(onTable(textFieldOffset(rightSlot(grantOfAsylum.getTableBox("nation")[:2]))))
                self.click(onTable(leftSlot(centerOf(self.documentStack.passport.getTableBox("label")))))
            else:
                self.click(onTable(textFieldOffset(rightSlot(grantOfAsylum.getTableBox("birth")[:2]))))
                self.click(onTable(leftSlot(textFieldOffset(self.documentStack.passport.getTableBox("birth")))))

            if self.interrogateFailsafe():
                self.allowWithPassport(grantOfAsylumPos)
            else:
                self.interrogateAndDenyWithPassport(grantOfAsylumPos, INSPECT_TIME)
        else:
            if self.documentStack.moved: self.moveTo(SLOTS[0])
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive(close = True)
        self.giveAllDocs()
        return True

    def handleVaxCertWithReason(self) -> bool:
        vaxCert: VaxCert = self.documentStack.get(VaxCert)

        if vaxCert is None and self.missingDoc("entrants-must-have-vaxcert", VaxCert):
            return True

        vaxCert    = self.documentStack.get(VaxCert)
        vaxCertPos = self.documentStack.getSlot(VaxCert)

        nameDiscrepancy   = vaxCert.name   != self.documentStack.passport.name
        numberDiscrepancy = vaxCert.number != self.documentStack.passport.number

        if nameDiscrepancy or numberDiscrepancy:
            self.comparePassportAndDoc(vaxCertPos)

            if nameDiscrepancy:
                self.click(onTable(rightSlot(centerOf(vaxCert.getTableBox("name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))
            else:
                self.click(onTable(rightSlot(centerOf(vaxCert.getTableBox("number")))))
                self.click(onTable(leftSlot(self.documentStack.passport.getNumberClick())))

            if self.interrogateFailsafe():
                self.allowWithPassport(vaxCertPos)
            else:
                self.interrogateAndDenyWithPassport(vaxCertPos, INSPECT_TIME)
            self.giveAllDocs()
            return True
        return False

    def handleAccessPermitWithReason(self) -> bool:
        accessPermit: AccessPermit = self.documentStack.get(AccessPermit)

        if accessPermit is None and self.missingDoc("foreigners-require-access-permit", AccessPermit):
            return True

        accessPermit    = self.documentStack.get(AccessPermit)
        accessPermitPos = self.documentStack.getSlot(AccessPermit)

        nameDiscrepancy   = accessPermit.name   != self.documentStack.passport.name
        numberDiscrepancy = accessPermit.number != self.documentStack.passport.number
        nationDiscrepancy = accessPermit.nation != self.documentStack.passport.type_.nation

        if nameDiscrepancy or numberDiscrepancy or nationDiscrepancy:
            self.comparePassportAndDoc(accessPermitPos)

            if nameDiscrepancy:
                self.click(onTable(rightSlot(centerOf(accessPermit.getTableBox("name")))))
                self.click(onTable(textFieldOffset(leftSlot(self.documentStack.passport.getTableBox("name")[:2]))))
            elif numberDiscrepancy:
                self.click(onTable(rightSlot(textFieldOffset(accessPermit.getTableBox("number")[:2]))))
                self.click(onTable(leftSlot(self.documentStack.passport.getNumberClick())))
            else:
                self.click(onTable(rightSlot(textFieldOffset(accessPermit.getTableBox("nation")[:2]))))
                self.click(onTable(leftSlot(centerOf(self.documentStack.passport.getTableBox("label")))))

            if self.interrogateFailsafe():
                self.allowWithPassport(accessPermitPos)
            else:
                self.interrogateAndDenyWithPassport(accessPermitPos, INSPECT_TIME)
            self.giveAllDocs()
            return True
        return False

    def endAllow(self) -> None:
        if self.documentStack.moved: self.moveTo(SLOTS[0])
        self.dragTo(PASSPORT_ALLOW_POS)
        self.allowAndGive(close = True)
        self.giveAllDocs()

    # checks
    def day1Check(self) -> bool:
        if self.next(): return False
        nation = self.fastPassportScan(self.lastGiveArea, np.asarray(self.getScreen().crop(GIVE_AREA)))

        if nation is None:
            fastScan = False
            nation = self.docScan()
        else:
            fastScan = True
            self.moveTo(PAPER_POS)

        if nation == Nation.ARSTOTZKA:
            if not fastScan: self.moveTo(PAPER_SCAN_POS)
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive()
        else:
            if fastScan: self.dragTo(PASSPORT_DENY_POS)
            self.denyAndGive()

        return True

    def day2Check(self, *, wrong: bool) -> bool:
        if self.next(): return False
        passport: Passport = self.docScan()

        cond = self.checkDiscrepancies(passport)

        if (cond if wrong else not cond):
            self.moveTo(PAPER_SCAN_POS)
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive()
        else:
            self.denyAndGive()

        return True

    def day3Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.documentStack.moved: self.moveTo(SLOTS[0])
        if self.documentStack.passport.type_.nation == Nation.ARSTOTZKA or len(self.documentStack) != 0:
            self.dragTo(PASSPORT_ALLOW_POS)
            self.allowAndGive(close = True)
        else:
            if self.documentStack.moved: self.dragTo(PASSPORT_DENY_POS)
            self.denyAndGive(close = True)
        self.giveAllDocs()
        return True

    def day4Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleNoDocs():          return True
        if self.handleArstotzkanId():    return True
        if self.handleEntryPermit():     return True
        if self.handlePurposeDuration(): return True

        self.endAllow()
        return True

    def day6Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleNoDocs():          return True
        if self.handleArstotzkanId():    return True
        if self.handleEntryPermit():     return True
        if self.handleWorkPass():        return True
        if self.handlePurposeDuration(): return True

        self.endAllow()
        return True

    def day8Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleNoDocs():          return True
        if self.handleArstotzkanId():    return True
        if self.handleDiplomaticAuth():  return True
        if self.handleEntryPermit():     return True
        if self.handleWorkPass():        return True
        if self.handlePurposeDuration(): return True

        self.endAllow()
        return True

    def day13Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleNoDocs():          return True
        if self.handleArstotzkanId():    return True
        if self.handleDiplomaticAuth():  return True
        if self.handleEntryPermit():     return True
        if self.handleWorkPass():        return True
        if self.handleIdSuppl():         return True
        if self.handlePurposeDuration(): return True

        self.endAllow()
        return True

    def day18Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleArstotzkanIdWithReason():        return True
        if self.handleDiplomaticAuthWithReason():      return True
        if self.handleEntryPermitWithReason():         return True
        if self.handleWorkPassWithReason(EntryPermit): return True
        if self.handleIdSupplWithReason():             return True
        if self.handlePurposeDurationWithReason(EntryPermit, centerOf):
            return True

        self.endAllow()
        return True

    def day21Check(self) -> bool:
        nextRet, done = self.getAllDocs()
        if nextRet: return False
        if done:    return True

        if self.handleArstotzkanIdWithReason():   return True
        if self.handleDiplomaticAuthWithReason(): return True

        purpose = self.transcription.waitFor(self.transcription.getPurpose)
        if purpose == Purpose.ASYLUM:
            if self.handleGrantOfAsylumWithReason(): return True
        else:
            if self.handleEntryPermitWithReason():         return True
            if self.handleWorkPassWithReason(EntryPermit): return True
            if self.handleIdSupplWithReason():             return True
            if self.handlePurposeDurationWithReason(EntryPermit, centerOf):
                return True

        self.endAllow()
        return True

    def day26Check(self, *, nextCheck: bool = True) -> bool:
        nextRet, done = self.getAllDocs(nextCheck = nextCheck)
        if nextRet: return False
        if done:    return True

        if self.handleVaxCertWithReason():        return True
        if self.handleArstotzkanIdWithReason():   return True
        if self.handleDiplomaticAuthWithReason(): return True

        purpose = self.transcription.waitFor(self.transcription.getPurpose)
        if purpose == Purpose.ASYLUM:
            if self.handleGrantOfAsylumWithReason(): return True
        else:
            if self.handleEntryPermitWithReason():         return True
            if self.handleWorkPassWithReason(EntryPermit): return True
            if self.handleIdSupplWithReason():             return True
            if self.handlePurposeDurationWithReason(EntryPermit, centerOf):
                return True

        self.endAllow()
        return True

    def day27Check(self, *, nextCheck: bool = True) -> bool:
        nextRet, done = self.getAllDocs(nextCheck = nextCheck)
        if nextRet: return False
        if done:    return True

        if self.handleVaxCertWithReason():        return True
        if self.handleArstotzkanIdWithReason():   return True
        if self.handleDiplomaticAuthWithReason(): return True

        purpose = self.transcription.waitFor(self.transcription.getPurpose)
        if purpose == Purpose.ASYLUM:
            if self.handleGrantOfAsylumWithReason(): return True
        else:
            if self.handleAccessPermitWithReason():         return True
            if self.handleWorkPassWithReason(AccessPermit): return True
            if self.handlePurposeDurationWithReason(
                AccessPermit, lambda box: textFieldOffset(box[:2])
            ): return True

        self.endAllow()
        return True

    # special encounters and utilities
    MAC_FLIER_RGB = (246, 249, 252)  # fond bleuté du prospectus « Need forged Obristan docs? »

    def macJorjiDay29(self) -> None:
        """Mac / 1.4, jour 29 : Jorji pose sur le comptoir un prospectus (« faux papiers d'Obristan ») et son
        passeport rouge. Le prospectus est pour nous (on le range), on lui rend son passeport et ses papiers."""
        # attend que le passeport rouge (et le prospectus) soient posés sur le comptoir
        start = time.time()
        while time.time() - start < 20:
            a = np.asarray(self.getScreen().crop((0, 450, 370, 600))).astype(int)
            if ((a[..., 0] > 120) & (a[..., 1] < 60) & (a[..., 2] < 60)).sum() > 1500: break
            time.sleep(0.3)
        else:
            logger.warning("jour 29 : Jorji n'a rien posé sur le comptoir")
        time.sleep(1)
        self.moveTo(PAPER_POS)
        self.dragTo(MAC_MONEY_POS)
        logger.info("jour 29 : prospectus de Jorji rangé sur la table")
        time.sleep(0.5)
        a = np.asarray(self.getScreen().crop((0, 450, 370, 600))).astype(int)
        mask = (a[..., 0] > 120) & (a[..., 1] < 60) & (a[..., 2] < 60)
        if mask.sum() > 1500:
            ys, xs = np.nonzero(mask)
            pos = (int(xs.mean()), int(ys.mean()) + 450)
            self.moveTo(pos)
            self.dragToWithGive(PERSON_PASSPORT_POS)
            logger.info(f"jour 29 : passeport rendu à Jorji (pris en {pos})")
        else:
            logger.warning("jour 29 : pas de passeport rouge sur le comptoir")
        time.sleep(0.5)
        # certificat de vaccination resté sur la table
        try:
            self.giveAllDocs()
        except Exception as e:
            logger.warning(f"jour 29 : giveAllDocs a échoué ({e})")
        self.macReturnStrayDocs()
        # Ensuite, jusqu'au départ de Jorji : le prospectus revenu au comptoir est rangé, tout autre papier du
        # comptoir (permis d'accès tamponné...) lui est retendu, et le tiroir qu'il ouvre est refermé.
        start = time.time(); tries = 0; drawerDone = False
        while time.time() - start < 60:
            screen = self.getScreen()
            if Face.getPalette(screen.crop(PERSON_AREA)) is None:
                logger.info("jour 29 : Jorji est parti"); return
            panel = np.asarray(screen.crop((430, 300, 650, 440)).convert("L"))
            if panel.mean() > 150:
                time.sleep(0.5)
                self.click(PASSPORT_CONFISCATE_POS)
                logger.info("jour 29 : tiroir ouvert par Jorji, refermé")
                time.sleep(PASSPORT_DRAWER_CLOSE_TIME)
                # « You memorize flyer and give back if you finish reading » : on lui rend le prospectus
                time.sleep(2)
                self.macGiveFlierBack()
                drawerDone = True
                continue
            a = np.asarray(screen.crop(GIVE_AREA).convert("RGB")).astype(int)
            flier = np.abs(a - TAS.MAC_FLIER_RGB).max(axis = -1) <= 3
            paper = (a.mean(axis = -1) > 170) & ~flier
            if flier.sum() > 2000 and not drawerDone:
                ys, xs = np.nonzero(flier)
                self.moveTo((GIVE_AREA[0] + int(xs.mean()), GIVE_AREA[1] + int(ys.mean())))
                self.dragTo(MAC_MONEY_POS)
                logger.info("jour 29 : prospectus revenu au comptoir, rangé à nouveau")
                continue
            if paper.sum() > 2000 and tries < 4:
                ys, xs = np.nonzero(paper)
                self.moveTo((GIVE_AREA[0] + int(xs.mean()), GIVE_AREA[1] + int(ys.mean())))
                self.dragToWithGive(PERSON_POS)
                tries += 1
                logger.info("jour 29 : papier resté au comptoir retendu à Jorji")
                continue
            time.sleep(0.5)
        logger.warning("jour 29 : Jorji toujours là après 60 s")

    def macGiveFlierBack(self) -> bool:
        """Jour 29 : rend à Jorji le prospectus posé sur la table (repéré à son fond bleuté)."""
        a = np.asarray(self.getScreen().crop(TABLE_AREA).convert("RGB")).astype(int)
        m = np.abs(a - TAS.MAC_FLIER_RGB).max(axis = -1) <= 3
        if m.sum() < 2000:
            logger.warning("jour 29 : prospectus introuvable sur la table"); return False
        ys, xs = np.nonzero(m)
        self.moveTo((TABLE_AREA[0] + int(np.median(xs)), TABLE_AREA[1] + int(np.median(ys))))
        self.dragToWithGive(PERSON_POS)
        logger.info("jour 29 : prospectus rendu à Jorji")
        return True

    def macOpenDrawerFor(self, item: Image.Image, timeout: float = 25) -> pg.Point:
        """Mac / 1.4 : ouvre le tiroir des passports confisqués et renvoie la position de "item".
        Le simple clic du PC ne suffit pas toujours : on essaie plusieurs gestes."""
        # le tiroir est collé au bord bas de la fenêtre : à y=665, macOS garde le clic pour redimensionner
        attempts = [
            ("clic à y=657", lambda: self.click(MAC_DRAWER_CLICK_POS)),
            ("clic sur la poignée", lambda: self.click((MAC_DRAWER_CLICK_POS[0] + 22, MAC_DRAWER_CLICK_POS[1]))),
            ("clic long", lambda: (self.moveTo(MAC_DRAWER_CLICK_POS), pg.mouseDown(), time.sleep(0.25), pg.mouseUp())),
        ]
        start = time.time(); i = 0
        while time.time() - start < timeout:
            name, act = attempts[i % len(attempts)]
            act(); self.moveTo((0, 0)); time.sleep(PASSPORT_DRAWER_OPEN_TIME + 0.5)
            try: box = pg.locate(item, self.getScreen(), confidence = 0.9)
            except pg.ImageNotFoundException: box = None
            if box is not None:
                logger.info(f"tiroir des confiscations ouvert ({name})")
                return pg.center(box)
            logger.info(f"tiroir des confiscations : rien après « {name} », on essaie autre chose")
            i += 1
        self.getScreen().save(os.path.join("mac", "captures", "tas_test", "drawer_fail.png"))
        raise TASException("impossible d'ouvrir le tiroir des confiscations")

    def prepareItem(self, pos: tuple[int, int]) -> None:
        self.moveTo(pos)
        self.dragTo(SLOTS[-1])

    def ezicMessenger(self, *, nextCheck: bool = True) -> None:
        if nextCheck: self.next()
        # "read" message and give it back
        self.moveTo(PAPER_POS)
        self.dragTo(PAPER_SCAN_POS)
        self.click(EZIC_MESSAGE_OPEN)
        self.dragTo(PERSON_POS)

    def knownCriminal(self, checkFn: Callable) -> None:
        # if we do have the wanted check, we have to see which one of
        # the criminals the first person is so we can remove them from the list
        if TAS.WANTED_CHECK: checkFn()
        else:                self.multiDocAction(self.date >= TAS.DAY_18)

    def noPictureCheck(self, func: Callable) -> None:
        tmp = TAS.DAY4_PICTURE_CHECK
        TAS.DAY4_PICTURE_CHECK = False
        func()
        TAS.DAY4_PICTURE_CHECK = tmp

# Mac / 1.4 : journal des décisions, pour comprendre les citations (refus d'entrants en règle, etc.)
if MAC:
    import functools

    def _macLogTrue(cls, name, label):
        fn = getattr(cls, name)
        @functools.wraps(fn)
        def wrapper(self, *args, **kwargs):
            res = fn(self, *args, **kwargs)
            if res is True:
                detail = ""
                if args and hasattr(args[0], "__class__") and not isinstance(args[0], (int, float, str)):
                    detail = f" ({type(args[0]).__name__})"
                logger.info(f"DÉCISION : {label}{detail}")
            return res
        setattr(cls, name, wrapper)

    for _name in ("handleNoDocs", "handleArstotzkanId", "handleDiplomaticAuth", "handleEntryPermit",
                  "handleWorkPass", "handleIdSuppl", "handlePurposeDuration"):
        if hasattr(TAS, _name): _macLogTrue(TAS, _name, f"refus par {_name}")

    from modules.run import Run as _Run
    for _name in [n for n in dir(_Run) if n.startswith("check") and n.endswith("Discrepancies")]:
        _macLogTrue(_Run, _name, f"anomalie trouvée par {_name}")
