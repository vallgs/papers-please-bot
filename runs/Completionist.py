"""Les succès que AllEndings ne donne pas : 6 jetons et l'appartement classe 5 (« Worker's Best »).

Le scénario reprend les journées d'AllEndings (déjà jouées sur le Mac) et n'y change que l'entrant
concerné par un jeton, repéré par son numéro de passage. Conditions tirées des dialogues du jeu
(loc/en.zip, version 1.4.11) et vérifiées sur nos enregistrements :

    Impor           jour 4, 5e entrante     signaler l'anomalie, puis l'admettre
    Antegria        jour 5, 8e et 9e        admettre le mari, réclamer le permis de sa femme, l'admettre
    Arstotzka       jours 12 à 16           donner une carte de Messof à 4 ingénieurs, puis le revoir
    Republia        jours 21 à 23           garder la montre, la rendre, puis rendre l'argent
    Kolechia        jour 25, 5e et 7e       garder le mot d'amour, le donner au 7e
    United Fed.     jours 29 et 30          prendre le passeport de Wens, le donner au père, l'approuver, rendre la photo
    Worker's Best   soirs, dès le jour 12   prendre chaque « MOVE TO CLASS » : 7, puis 6, puis 5

Chaque soir, le bilan montre un cercle par jeton : si le jeton du jour n'y est pas, le run s'arrête
avant SLEEP, pour rejouer ce jour-là au lieu de continuer pour rien.

Lancement (le jeu attend sur le journal du jour indiqué) :
    .venv/bin/python -u mac/run_steps.py --scenario Completionist --resume-day 4  "run.partA()"
    .venv/bin/python -u mac/run_steps.py --scenario Completionist --resume-day 12 "run.partB()"
Reprise au jour N de la partie B : --resume-day N "run.partB(start=N)"
"""

import os, time, logging, numpy as np
import cv2, pyautogui as pg
from PIL import Image

from runs.AllEndings import AllEndings, Day23Mode, Day28Mode, Day31ShootMode, Day31EscapeMode
from modules.documentStack import TASException
from modules.documents.entryPermit import EntryPermit
from modules.documents.workPass    import WorkPass, Field
from modules.documents.passport    import Nation

from modules.constants.screen import *
from modules.constants.delays import *
from modules.utils            import *

logger = logging.getLogger("tas.tas")

CARD_RGB   = ((234, 234, 234), (80, 78, 56))
WATCH_RGB  = ((159, 159, 159), (197, 197, 197), (65, 85, 106))
NOTE_RGB   = ((118, 189, 234), (57, 76, 114))
PHOTO_RGB  = ((215, 203, 192), (101, 95, 90), (246, 231, 219))
KEY_RGB    = (203, 162, 90)

# cercles du bilan du soir, de haut en bas (ordre chronologique des jetons)
TOKENS   = ("Impor", "Antegria", "Obristan", "Arstotzka", "Republia", "Kolechia", "United Federation")
TOKEN_X  = 88
TOKEN_YS = (180, 241, 301, 366, 426, 487, 550)

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


# --- lecture d'écran (fonctions pures : testables sur des captures) ---

def findColor(screen, colors, *, box = TABLE_AREA, tol = 3, minPixels = 400):
    """Point le plus « à l'intérieur » du plus grand morceau de ces couleurs, ou None."""
    a = np.asarray(screen.crop(box).convert("RGB")).astype(int)
    mask = np.zeros(a.shape[:2], np.uint8)
    for c in colors: mask |= (np.abs(a - c).max(axis = -1) <= tol).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    if n < 2: return None
    i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[i, cv2.CC_STAT_AREA] < minPixels: return None
    inside = cv2.distanceTransform(np.pad((lab == i).astype(np.uint8), 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
    y, x = np.unravel_index(int(np.argmax(inside)), inside.shape)
    return (box[0] + int(x), box[1] + int(y))

def findCard(screen):
    """Carte de visite sur la table : point le plus intérieur de sa partie visible (les papiers EZIC peuvent
    en couvrir le bas, et leur bord bouge d'un jour à l'autre)."""
    return findColor(screen, CARD_RGB, box = (365, 240, 700, 420), minPixels = 600)

def readTokens(screen):
    a = np.asarray(screen.convert("L")).astype(int)
    return [name for name, y in zip(TOKENS, TOKEN_YS)
            if a[y - 10:y + 10, TOKEN_X - 10:TOKEN_X + 10].mean() > 90]

_glyphs = None
def readMoves(screen):
    """Lignes « MOVE TO CLASS-N » du bilan : {classe: (y, déjà cochée)}."""
    global _glyphs
    if _glyphs is None:
        load = lambda n: np.asarray(Image.open(os.path.join(ASSETS, "mac", n)).convert("L")).astype(np.float32)
        _glyphs = (load("moveToClass.png"), {k: load(f"class{k}.png") for k in (5, 6, 7, 8)})
    prefix, digits = _glyphs
    rgb = np.asarray(screen.convert("RGB")).astype(int)
    txt = ((rgb.max(axis = -1) > 40) * 255).astype(np.uint8)
    res = cv2.matchTemplate(txt[:, 360:640].astype(np.float32), prefix, cv2.TM_CCOEFF_NORMED)
    moves = {}
    for y in range(res.shape[0]):
        x = int(np.argmax(res[y]))
        if res[y, x] < 0.95: continue
        x0 = 360 + x + prefix.shape[1]
        zone = txt[y:y + 24, x0:x0 + 18].astype(np.float32)
        score = {k: float(cv2.matchTemplate(zone, g, cv2.TM_CCOEFF_NORMED).max()) for k, g in digits.items()}
        k = max(score, key = score.get)
        if score[k] < 0.9: continue
        px = rgb[y:y + 24, 360 + x:x0].reshape(-1, 3)
        px = px[px.max(axis = 1) > 40]
        moves[k] = (y + 12, bool(np.median(px[:, 0]) > np.median(px[:, 1]) + 60))
    return moves


class Completionist(AllEndings):
    @staticmethod
    def description():
        return "** Completionist **\n6 jetons + appartement classe 5 (Mac / 1.4)"

    armed = False

    # --- mécanique : remplacer un entrant précis dans une journée d'AllEndings ---

    def arm(self) -> None:
        if self.armed: return
        self.armed = True
        tas = self.tas
        self.count, self.specials, self.setup, self.expect = 0, {}, None, None
        self.upgrade = False
        self.wensPassport = Image.open(os.path.join(ASSETS, "passportSimonWens.png")).convert("RGB")

        nextPartial, daySetup, prepareItem = tas.nextPartial, tas.daySetup, tas.prepareItem

        def countedNext():
            res = nextPartial()
            if res: self.count += 1
            return res

        def setupDay():
            daySetup()
            self.count = 0
            tas.macParked = False
            if self.setup: self.setup()

        def smartPrepare(pos):
            # AllEndings donne une position fixe pour la clé du fusil ; elle change si l'on garde
            # d'autres objets (cartes, montre). On la cherche donc à l'écran.
            if pos[0] == 395:
                x, y = SLOTS[-1]
                if findColor(tas.getScreen(), (KEY_RGB,), box = (x - 90, y - 70, x + 90, 670), tol = 8, minPixels = 500):
                    logger.info("clé du fusil déjà rangée")
                    return
                at = findColor(tas.getScreen(), (KEY_RGB,), box = (365, 240, 620, 670), tol = 8, minPixels = 500)
                if at is not None:
                    logger.info(f"clé du fusil en {at} (prévue en {pos})")
                    pos = at
                else: logger.info(f"clé du fusil non repérée, position prévue {pos}")
            prepareItem(pos)

        tas.nextPartial, tas.daySetup, tas.prepareItem = countedNext, setupDay, smartPrepare
        tas.macEveningHook = self.evening

        for name in ("multiDocAction", "passportOnlyAllow", "passportOnlyDeny",
                     "day4Check", "day13Check", "day21Check"):
            setattr(tas, name, self.divert(getattr(tas, name)))

    def divert(self, fn):
        def wrapper(*args, **kwargs):
            special = self.specials.get(self.count + 1) if kwargs.get("nextCheck", True) else None
            if special is None: return fn(*args, **kwargs)
            self.specials.pop(self.count + 1)
            logger.info(f"entrant {self.count + 1} : étape spéciale « {special.__name__} »")
            special()
            return True
        return wrapper

    def play(self, day, *, specials = None, setup = None, token = None, protect = ()) -> None:
        self.arm()
        self.specials = dict(specials or {})
        self.setup, self.expect = setup, token
        self.tas.macProtectRGB = protect
        day()
        if self.specials:
            raise TASException(f"entrant(s) {sorted(self.specials)} jamais vus aujourd'hui")

    def evening(self, screen) -> None:
        tokens = readTokens(screen)
        logger.info(f"BILAN : {len(tokens)} jeton(s) {tokens}")
        if self.expect and self.expect not in tokens:
            raise TASException(f"JETON {self.expect} MANQUÉ : rejouer ce jour (arrêt avant SLEEP)")
        if self.expect: logger.info(f"JETON {self.expect} OBTENU")

        if not self.upgrade: return
        better = [k for k in readMoves(screen) if k < 8]  # « class 8 » est un déménagement vers le bas
        if not better:
            logger.info("APPARTEMENT : rien de mieux proposé ce soir")
            return
        k = min(better)
        for _ in range(3):
            y, ticked = readMoves(self.tas.getScreen())[k]
            if ticked: break
            self.tas.click((END_TICK_X, y))
            self.tas.moveTo((0, 0))
            time.sleep(0.6)
        else:
            if not readMoves(self.tas.getScreen())[k][1]:
                raise TASException(f"case « MOVE TO CLASS-{k} » impossible à cocher")
        logger.info(f"APPARTEMENT : classe {k} choisie")

    # --- gestes communs ---

    def collect(self, check = None) -> None:
        """Prend tous les papiers de l'entrant présent sur la table, sans rien décider."""
        tas = self.tas
        original = tas.checkDiscrepancies
        def look(doc):
            if check: check(original, doc)
            return False
        tas.checkDiscrepancies = look
        try: tas.getAllDocs(nextCheck = False)
        finally: del tas.checkDiscrepancies
        if tas.documentStack.passport is None: raise TASException("passeport non reconnu")
        if not tas.documentStack.moved:  # seul papier : resté au centre de la table
            tas.moveTo(PAPER_SCAN_POS)
            tas.dragTo(SLOTS[0])
            tas.documentStack.moved = True

    def expectNation(self, nation: Nation) -> None:
        got = self.tas.documentStack.passport.type_.nation
        if got != nation: raise TASException(f"mauvais entrant : {got} au lieu de {nation}")

    def give(self, at) -> bool:
        """Tend un objet et dit si l'entrant l'a pris."""
        self.tas.moveTo(at)
        self.tas.dragToWithGive(PERSON_POS)
        time.sleep(0.5)
        return self.tas.macGiveOK

    def giveAndAdmit(self, find, what: str) -> None:
        """Donne un objet à l'entrant puis l'admet. S'il ne le prend pas tout de suite, tamponne et rend
        d'abord son passeport, et retente avant de rendre les autres papiers (qui le retiennent)."""
        tas = self.tas
        at = find()
        if at is None: raise TASException(f"{what} introuvable")
        given = self.give(at)
        tas.macParked = False
        time.sleep(1.5)
        tas.moveTo(SLOTS[0])
        tas.dragTo(PASSPORT_ALLOW_POS)
        tas.allowAndGive(close = True)
        if not given:
            time.sleep(1)
            at = find()
            if at is None or not self.give(at): raise TASException(f"{what} : l'entrant ne le prend pas")
        logger.info(f"{what} : donné")
        tas.giveAllDocs()

    def waitMiddle(self, base, timeout: float):
        """Attend un objet au milieu du comptoir ; `base` = image du comptoir d'avant s'il n'était pas vide."""
        if base is not None: return self.newOnCounter(base, timeout)
        end = time.time() + timeout
        while time.time() < end:
            if self.tas.macCounterItem() is not None:
                time.sleep(0.7)  # l'objet glisse encore
                at = self.tas.macCounterItem()
                if at is not None: return at
            time.sleep(0.2)
        return None

    def middleBase(self):
        """None si le milieu du comptoir est nu, sinon son image."""
        img = self.counter()
        return None if self.tas.macCounterItem() is None else img

    def counter(self) -> np.ndarray:
        self.tas.moveTo(MAC_NEUTRAL_POS)
        time.sleep(0.2)
        return np.asarray(self.tas.getScreen().crop(GIVE_AREA)).astype(int)

    def newOnCounter(self, before, timeout: float):
        """Attend un nouvel objet sur le comptoir ; renvoie sa position, ou None."""
        end = time.time() + timeout
        while time.time() < end:
            now = np.asarray(self.tas.getScreen().crop(GIVE_AREA)).astype(int)
            diff = np.abs(now - before).max(axis = -1) > 12
            if diff.sum() >= 300:
                time.sleep(0.7)  # l'objet glisse encore
                now  = np.asarray(self.tas.getScreen().crop(GIVE_AREA)).astype(int)
                diff = np.abs(now - before).max(axis = -1) > 12
                if diff.sum() >= 300:
                    ys, xs = np.where(diff)
                    return (GIVE_AREA[0] + int(np.median(xs)), GIVE_AREA[1] + int(np.median(ys)))
            time.sleep(0.2)
        return None

    def park(self, find, what: str, colors = ()) -> None:
        """Avant l'ouverture : pose un objet sur le bord gauche du comptoir, à l'écart des papiers."""
        at = find(self.tas.getScreen())
        if at is None: raise TASException(f"{what} introuvable sur la table")
        before = self.counter()
        self.tas.moveTo(at)
        self.tas.dragTo(self.tas.MAC_COUNTER_KEEP)
        if self.newOnCounter(before, 3) is None: raise TASException(f"{what} : impossible de le poser au comptoir")
        if colors:  # bien l'objet voulu, pas un papier posé dessus ?
            x, y = self.tas.MAC_COUNTER_KEEP
            if findColor(self.tas.getScreen(), colors[:1], box = (x - 50, y - 45, x + 50, y + 40), minPixels = 150) is None:
                raise TASException(f"{what} : mauvais objet pris en {at} (rien de ses couleurs au comptoir)")
        self.tas.macParked = True
        logger.info(f"{what} : pris en {at}, gardé au bord du comptoir")

    def pickup(self):
        """Où prendre l'objet gardé sur le comptoir, une fois les papiers de l'entrant retirés."""
        self.tas.moveTo(MAC_NEUTRAL_POS)
        time.sleep(0.2)
        screen = self.tas.getScreen()
        if self.tas.macParked:
            x = self.tas.MAC_COUNTER_KEEP[0]
            at = self.tas.macCounterItem(screen, (x - 45, 490, x + 45, 556))
            if at is not None: return at
        return self.tas.macCounterItem(screen) or self.tas.macCounterItem(screen, self.tas.MAC_COUNTER_RIGHT)

    def finish(self) -> None:
        """Admet l'entrant et lui rend tous ses papiers."""
        self.tas.moveTo(SLOTS[0])
        self.tas.endAllow()

    # --- jours 4 et 5 : Impor, Antegria ---

    def day4(self):
        self.play(super().day4, specials = {5: self.imporWoman}, token = "Impor")

    def day5(self):
        self.play(super().day5, specials = {9: self.antegrianWife}, token = "Antegria")

    def imporWoman(self) -> None:
        tas = self.tas
        tas.next()
        found = []
        # avant le jour 18, le moteur refuse sans montrer l'anomalie ; abaisser ce seuil le temps de
        # cette entrante lui fait utiliser les contrôles qui la signalent
        tas.DAY_18 = tas.date
        try: self.collect(lambda check, doc: found.append("permis") if type(doc) is EntryPermit and check(doc) else None)
        finally: del tas.DAY_18
        self.expectNation(Nation.IMPOR)

        passport, permit = tas.documentStack.passport, tas.documentStack.get(EntryPermit)
        if not found and permit is None:
            self.askFor("foreigners-require-entry-permit"); found.append("permis absent")
        elif not found and (permit.name != passport.name or permit.number != passport.number):
            slot = tas.documentStack.getSlot(EntryPermit)
            tas.comparePassportAndDoc(slot)
            if permit.name != passport.name:
                tas.click(onTable(rightSlot(centerOf(permit.getTableBox("name")))))
                tas.click(onTable(textFieldOffset(leftSlot(passport.getTableBox("name")[:2]))))
            else:
                tas.click(onTable(rightSlot(centerOf(permit.getTableBox("number")))))
                tas.click(onTable(leftSlot(passport.getNumberClick())))
            if not tas.interrogateFailsafe():
                time.sleep(INSPECT_INTERROGATE_TIME - INSPECT_TIME)
                tas.interrogate()
                found.append("nom ou numéro")
            tas.macEnsureInspectOff()
            tas.putCompareDocsBack(0, slot)
        if found:
            logger.info(f"Impor : anomalie signalée ({found[0]}), on l'admet")
            time.sleep(3)  # « Please, let me pass. »
            self.finish()
        else:
            # objet ou durée du séjour : le moteur signale l'écart s'il existe, puis admet l'entrante
            logger.info("Impor : papiers cohérents entre eux, contrôle de l'objet et de la durée")
            tas.handlePurposeDurationWithReason(EntryPermit, centerOf)

    def antegrianWife(self) -> None:
        self.tas.next()
        self.collect()
        self.expectNation(Nation.ANTEGRIA)
        self.askFor("foreigners-require-entry-permit")
        time.sleep(5)  # « They would not give me permit. »
        self.finish()

    def askFor(self, rule: str) -> bool:
        """Réclame un papier manquant avec le livre de règles, comme interrogateMissingDoc, mais en
        essayant les lignes voisines : au début du jeu, la page compte moins de règles."""
        tas = self.tas
        rules = tas.getRulebook()["basic-rules"]
        tas.moveTo(RULEBOOK_POS)
        tas.dragTo(PAPER_SCAN_POS)
        tas.click(rules["pos"])
        x, y = rules[rule]
        ok = False
        for dy in (0, -52, 52, -104):
            tas.click(INSPECT_BUTTON)
            tas.click((x, y + dy))
            tas.click(NO_PASSPORT_CLICK_POS)
            if tas.interrogateFailsafe(): continue
            time.sleep(INSPECT_INTERROGATE_TIME - INSPECT_TIME)
            tas.interrogate()
            ok = True
            break
        logger.info(f"papier manquant réclamé : {ok}")
        tas.macEnsureInspectOff()
        tas.putRulebookBack()
        return ok

    # --- jours 12 à 16 : cartes de visite de Messof Anegovych ---

    def day12(self, *, ending3 = False, burn = True):
        # Vonel vient sans klaxon : il ne compte pas. Ici les cartes sont encore au milieu du comptoir.
        self.play(lambda: super(Completionist, self).day12(ending3 = ending3, burn = burn),
                  specials = {7: self.engineer}, protect = CARD_RGB)

    def day13(self, *, safe = False):
        self.play(lambda: super(Completionist, self).day13(safe = safe),
                  specials = {7: self.engineer}, setup = self.parkCard, protect = CARD_RGB)

    def day14(self, *, messenger = False, ezic = False, safe = False):
        self.play(lambda: super(Completionist, self).day14(messenger = messenger, ezic = ezic, safe = safe),
                  specials = {4: self.engineer}, setup = self.parkCard, protect = CARD_RGB)

    def day15(self, *, ending4 = False):
        self.play(lambda: super(Completionist, self).day15(ending4 = ending4),
                  specials = {4: self.engineer}, setup = self.parkCard, protect = CARD_RGB)

    def day16(self):
        self.play(super().day16, token = "Arstotzka")

    def parkCard(self) -> None: self.park(findCard, "carte de visite", CARD_RGB)

    def engineer(self) -> None:
        self.tas.next()
        self.collect()
        workPass = self.tas.documentStack.get(WorkPass)
        if workPass is None or workPass.field != Field.ENGINEERING:
            raise TASException(f"cet entrant n'est pas l'ingénieur attendu ({workPass})")
        self.giveAndAdmit(self.pickup, "carte de visite")

    # --- jours 17 à 20, 24 : inchangés ---

    def day17(self, *, ezic = False): self.play(lambda: super(Completionist, self).day17(ezic = ezic))
    def day18(self): self.play(super().day18)
    def day19(self): self.play(super().day19)
    def day20(self, *, banner = False, poison4 = True):
        self.play(lambda: super(Completionist, self).day20(banner = banner, poison4 = poison4))
    def day24(self): self.play(super().day24)

    # --- jours 21 à 23 : la montre de Danic Lorun ---

    def day21(self): self.play(self.day21Watch, protect = WATCH_RGB)

    def day21Watch(self) -> None:
        tas = self.tas
        tas.daySetup()
        tas.prepareItem((395, 280))

        for _ in range(3): tas.multiDocAction(True)
        tas.multiDocAction(False)
        tas.multiDocAction(True)

        # Danic Lorun : il n'a que son passeport, puis pose sa montre et un billet
        tas.next()
        tas.moveTo(PAPER_POS)
        tas.dragTo(PASSPORT_ALLOW_POS)
        before = self.counter()
        at = self.newOnCounter(before, 30)
        if at is None: raise TASException("la montre n'est pas arrivée")
        tas.moveTo(at)
        tas.dragTo(tas.MAC_COUNTER_KEEP)
        tas.macParked = True
        logger.info(f"montre prise en {at}, gardée au bord du comptoir")
        before = self.counter()
        if self.newOnCounter(before, 8) is None: logger.info("pas de billet après la montre")
        tas.allowAndGive()

        tas.multiDocAction(True)

        # attaque
        tas.next()
        tas.getTranqGun()
        tas.macShootRunners((420, GUARDS_AREA[1], GUARDS_AREA[2], GUARDS_AREA[3]), shots = 3)
        tas.waitForSleepButton()
        tas.dayEnd()

    def day22(self, *, pennantOnWall = True):
        # 9e entrant : il veut acheter la montre ; il suffit de ne pas la lui tendre
        self.tas.macPennantOnWall = True
        self.play(lambda: super(Completionist, self).day22(pennantOnWall = pennantOnWall), protect = WATCH_RGB)

    def day23(self, *, mode = Day23Mode.DEFAULT):
        # 5e entrant : autre acheteur ; 6e : Danic Lorun revient
        self.play(lambda: super(Completionist, self).day23(mode = mode),
                  specials = {6: self.watchOwner}, setup = self.parkWatch, token = "Republia", protect = WATCH_RGB)

    def parkWatch(self) -> None:
        self.tas.prepareItem((395, 255))  # la clé peut couvrir la montre
        self.park(lambda s: findColor(s, WATCH_RGB, minPixels = 1500), "montre", WATCH_RGB)

    def watchOwner(self) -> None:
        self.tas.next()
        self.collect()
        self.expectNation(Nation.REPUBLIA)
        base = self.middleBase()
        at = self.pickup()
        if at is None: raise TASException("montre absente du comptoir")
        if not self.give(at): raise TASException("Danic Lorun n'a pas repris sa montre")
        self.tas.macParked = False
        logger.info("montre rendue")

        money = self.waitMiddle(base, 12)
        if money is None: raise TASException("l'argent de Danic Lorun n'est pas arrivé")
        logger.info(f"argent reçu en {money}")
        time.sleep(5)  # « There is new scratch here! Give money back! »
        for _ in range(3):
            if self.give(money): break
            time.sleep(2)
            money = self.pickup() or money
        else: raise TASException("Danic Lorun n'a pas repris l'argent")
        logger.info("argent rendu")
        time.sleep(6)  # « Wow. You are pretty honest person. »
        self.finish()

    # --- jour 25 : le mot d'amour ---

    def day25(self, *, shae = True, bills = True):
        # 5e entrant : le contrôle normal le refuse et laisse le mot sur la table (vu 4 fois)
        self.play(lambda: super(Completionist, self).day25(shae = shae, bills = bills),
                  specials = {7: self.lonelyKolechian}, token = "Kolechia", protect = NOTE_RGB)

    def lonelyKolechian(self) -> None:
        self.tas.next()
        self.collect()
        self.expectNation(Nation.KOLECHIA)
        def note():
            self.tas.moveTo(MAC_NEUTRAL_POS)
            time.sleep(0.2)
            return findColor(self.tas.getScreen(), NOTE_RGB[:1], minPixels = 1000) or self.pickup()
        self.giveAndAdmit(note, "mot d'amour")

    # --- jours 26 à 31 ---

    def day26(self, *, ending12 = False, bills = True):
        self.play(lambda: super(Completionist, self).day26(ending12 = ending12, bills = bills))
    def day27(self, *, ezic = False, bills = True):
        self.play(lambda: super(Completionist, self).day27(ezic = ezic, bills = bills))
    def day28(self, *, mode = Day28Mode.DEFAULT, bills = True):
        self.play(lambda: super(Completionist, self).day28(mode = mode, bills = bills))
    def day29(self, *, getObri = False):
        # le père laisse la photo de sa fille sur le comptoir : on la garde
        self.play(lambda: super(Completionist, self).day29(getObri = getObri), protect = PHOTO_RGB)

    def day30(self, **_):
        self.play(self.day30Wens, token = "United Federation", protect = PHOTO_RGB)

    def day30Wens(self) -> None:
        tas = self.tas
        tas.daySetup()
        tas.day27Check()

        # Simon Wens : passeport confisqué, bordereau approuvé, sans l'arrêter
        tas.next()
        tas.confiscate = True
        tas.multiDocAction(True, nextCheck = False)

        for _ in range(3): tas.day27Check()

        self.father()

        tas.day27Check()
        tas.day27Check()
        tas.checkDayEnd = True
        while tas.day27Check(): pass
        tas.dayEnd()

    def father(self) -> None:
        tas = self.tas
        tas.nextPartial()
        time.sleep(5)  # « Give his passport to me. »
        base = self.middleBase()
        self.give(tas.macOpenDrawerFor(self.wensPassport))
        if not tas.macGiveOK: raise TASException("le père n'a pas pris le passeport de Wens")
        logger.info("passeport de Wens montré au père")
        back = self.waitMiddle(base, 25)
        tas.macCloseDrawerIfOpen()
        if back is None: raise TASException("le père n'a pas rendu le passeport de Wens")

        self.slipAndPhoto(back)

    def slipAndPhoto(self, back) -> None:
        """Le père rend le passeport de Wens (« Let me through ») : il entre avec. On NE le re-confisque PAS
        (le tiroir le refuse) : on l'approuve et on le lui rend, puis il demande la photo de sa fille.
        Vérifié à la main le 2026-12-22 : jeton United Federation obtenu ainsi."""
        tas = self.tas
        tas.confiscate = False
        tas.moveTo(back)
        tas.dragTo(PASSPORT_ALLOW_POS)
        tas.allowAndGive(close = True)
        if not tas.macGiveOK: raise TASException("le père n'a pas repris le passeport de Wens approuvé")
        logger.info("passeport de Wens approuvé et rendu au père")
        for attempt in range(4):
            time.sleep(3)
            at = findColor(tas.getScreen(), PHOTO_RGB, minPixels = 400) or self.pickup()
            if at is None: break
            if self.give(at):
                logger.info("photo rendue au père")
                return
        raise TASException("le père n'a pas repris la photo")

    # --- enchaînements ---

    def partA(self) -> None:
        """Jours 4 et 5, depuis la sauvegarde du jour 4."""
        self.day4()
        self.day5()

    def partB(self, start: int = 12, stop: int = 30) -> None:
        """Jours 12 à 30 (route sans EZIC, celle de la fin 20), depuis la sauvegarde du jour 12."""
        self.arm()
        self.upgrade = True
        if start > 16: self.tas.macPennantOnWall = True  # accroché le jour 16 par le bot
        for n in range(start, stop + 1):
            logger.info(f"=== JOUR {n} ===")
            getattr(self, f"day{n}")()

    def run(self) -> None:
        raise TASException("à lancer par mac/run_steps.py (voir l'en-tête du fichier)")
