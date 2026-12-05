"""Complétion automatique : symboles du projet, API Arduino, mots-clés C++ et raccourcis."""
import re
from dataclasses import dataclass

from PySide6.QtCore import QModelIndex, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter, QStyle, QStyledItemDelegate

R_GENRE, R_DETAIL, R_INSERTION = (Qt.ItemDataRole.UserRole + i for i in range(3))

# genre -> (libellé de la pastille, clé de couleur du thème)
GENRES = {
    "var": ("var", "variable"), "fn": ("fn", "fonction"), "type": ("type", "classe"),
    "const": ("const", "constante"), "arduino": ("ard", "arduino"), "membre": ("·", "arduino"),
    "mot": ("c++", "mot"), "raccourci": ("⇥", "accent"),
}

ARDUINO_API = {
    "pinMode": "pinMode(pin, mode)", "digitalWrite": "digitalWrite(pin, HIGH|LOW)",
    "digitalRead": "digitalRead(pin) → int", "analogRead": "analogRead(pin) → 0-1023",
    "analogWrite": "analogWrite(pin, 0-255)", "analogReference": "analogReference(type)",
    "delay": "delay(ms) — bloquant", "delayMicroseconds": "delayMicroseconds(us)",
    "millis": "millis() → unsigned long", "micros": "micros() → unsigned long",
    "map": "map(value, fromLow, fromHigh, toLow, toHigh)", "constrain": "constrain(x, min, max)",
    "min": "min(a, b)", "max": "max(a, b)", "abs": "abs(x)", "random": "random(min, max)",
    "randomSeed": "randomSeed(seed)", "tone": "tone(pin, frequency, duration)", "noTone": "noTone(pin)",
    "pulseIn": "pulseIn(pin, HIGH|LOW, timeout)", "shiftOut": "shiftOut(dataPin, clockPin, bitOrder, value)",
    "attachInterrupt": "attachInterrupt(digitalPinToInterrupt(pin), isr, mode)",
    "detachInterrupt": "detachInterrupt(digitalPinToInterrupt(pin))",
    "digitalPinToInterrupt": "digitalPinToInterrupt(pin)", "interrupts": "interrupts()",
    "noInterrupts": "noInterrupts()", "bitRead": "bitRead(x, n)", "bitWrite": "bitWrite(x, n, b)",
    "lowByte": "lowByte(x)", "highByte": "highByte(x)", "sizeof": "sizeof(x)",
}
ARDUINO_CONST = ("HIGH LOW INPUT OUTPUT INPUT_PULLUP LED_BUILTIN A0 A1 A2 A3 A4 A5 A6 A7 RISING FALLING "
                 "CHANGE MSBFIRST LSBFIRST DEC HEX BIN OCT PI").split()
MEMBRES = {
    "Serial": {"begin": "begin(speed)", "print": "print(value)", "println": "println(value)",
               "available": "available() → int", "read": "read() → int", "write": "write(byte)",
               "readStringUntil": "readStringUntil(char) → String", "parseInt": "parseInt() → long",
               "parseFloat": "parseFloat() → float", "flush": "flush()", "setTimeout": "setTimeout(ms)",
               "end": "end()"},
    "Wire": {"begin": "begin()", "beginTransmission": "beginTransmission(address)",
             "endTransmission": "endTransmission() → byte", "write": "write(byte)",
             "requestFrom": "requestFrom(address, quantity)", "available": "available() → int",
             "read": "read() → int", "setClock": "setClock(frequency)"},
    "String": {"length": "length() → unsigned int", "toInt": "toInt() → long", "toFloat": "toFloat()",
               "indexOf": "indexOf(val) → int", "substring": "substring(from, to)", "trim": "trim()",
               "toUpperCase": "toUpperCase()", "toLowerCase": "toLowerCase()", "equals": "equals(str)",
               "startsWith": "startsWith(str)", "endsWith": "endsWith(str)", "replace": "replace(a, b)"},
}
for alias in ("Serial1", "Serial2", "Serial3"):
    MEMBRES[alias] = MEMBRES["Serial"]
MOTS = ("if else for while do switch case default break continue return void int long float double bool "
        "char byte unsigned signed short const static volatile struct class enum public private protected "
        "true false nullptr new delete sizeof typedef template typename namespace using virtual override "
        "uint8_t uint16_t uint32_t int8_t int16_t int32_t size_t String auto inline explicit").split()

_NON_TYPES = {"return", "else", "case", "delete", "new", "throw", "goto", "using", "namespace", "typedef",
              "sizeof", "if", "while", "for", "switch", "do", "public", "private", "protected", "template"}
RE_DEFINE = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)(?:\s+(.*))?$", re.M)
RE_TYPE = re.compile(r"\b(class|struct|enum(?:\s+class)?)\s+([A-Za-z_]\w*)")
RE_FONCTION = re.compile(
    r"^[ \t]*((?:(?:static|inline|virtual|explicit|const|unsigned|signed)\s+)*[A-Za-z_][\w:<>]*[\s*&]+)"
    r"([A-Za-z_]\w*)\s*\(([^;{}()]*)\)\s*(?:const\s*)?(?:override\s*)?([{;])", re.M)
RE_VARIABLE = re.compile(
    r"\b((?:(?:const|static|volatile|unsigned|signed|constexpr)\s+)*[A-Za-z_][\w:]*(?:<[^<>;]*>)?)[\s*&]+"
    r"([A-Za-z_]\w*)\s*(?=[=;\[,)]|\{)")
RE_COMMENTAIRES = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"", re.S)


@dataclass
class Suggestion:
    nom: str
    genre: str
    detail: str = ""
    insertion: str = ""  # texte inséré (par défaut le nom)


def analyser(code: str) -> list[Suggestion]:
    """Symboles déclarés dans un fichier (sans les commentaires ni les chaînes)."""
    propre = RE_COMMENTAIRES.sub(lambda m: " " * len(m.group(0)), code)
    res: dict[str, Suggestion] = {}
    for m in RE_DEFINE.finditer(code):
        res[m.group(1)] = Suggestion(m.group(1), "const", f"#define {m.group(1)} {(m.group(2) or '').strip()}"[:60])
    for m in RE_TYPE.finditer(propre):
        res.setdefault(m.group(2), Suggestion(m.group(2), "type", m.group(1)))
    for m in RE_FONCTION.finditer(propre):
        type_, nom = " ".join(m.group(1).split()), m.group(2)
        if type_.split()[-1].strip("*&") in _NON_TYPES or nom in _NON_TYPES:
            continue
        if res.get(nom) and res[nom].genre == "type":
            continue  # constructeur : le nom reste celui de la classe
        params = " ".join(m.group(3).split())
        args = [x.strip() for x in params.split(",") if x.strip()]
        if m.group(4) == ";" and args and all(len(a.split()) < 2 for a in args):
            res[nom] = Suggestion(nom, "var", type_)  # objet construit : Capteur capteur(2);
            continue
        res[nom] = Suggestion(nom, "fn", f"{type_} {nom}({params})", f"{nom}()")
    for m in RE_VARIABLE.finditer(propre):
        type_, nom = " ".join(m.group(1).split()), m.group(2)
        if type_.split()[-1] in _NON_TYPES or nom in res or nom in MOTS or type_ in MOTS[:9]:
            continue
        res[nom] = Suggestion(nom, "var", type_)
    return list(res.values())


def suggestions(codes: list[str], raccourcis: dict[str, str]) -> list[Suggestion]:
    """Toutes les suggestions : projet d'abord, puis Arduino, raccourcis et mots-clés."""
    vus, res = set(), []
    for code in codes:
        for s in analyser(code):
            if s.nom not in vus:
                vus.add(s.nom)
                res.append(s)
    for nom, sig in ARDUINO_API.items():
        if nom not in vus:
            vus.add(nom)
            res.append(Suggestion(nom, "arduino", sig, f"{nom}()"))
    for nom in ARDUINO_CONST:
        if nom not in vus:
            vus.add(nom)
            res.append(Suggestion(nom, "const", "constante Arduino"))
    for nom in MEMBRES:
        if nom not in vus:
            vus.add(nom)
            res.append(Suggestion(nom, "arduino", "objet Arduino"))
    for decl in raccourcis:
        res.append(Suggestion(decl, "raccourci", "raccourci de code"))
    for mot in MOTS:
        if mot not in vus:
            res.append(Suggestion(mot, "mot", "mot-clé C++"))
    return res


RE_MAJUSCULES = re.compile(r"^[A-Z][A-Z0-9_]*$")


def couleurs_symboles(codes: list[str]) -> dict[str, str]:
    """{nom: clé de couleur} pour la coloration : constante, variable, fonction ou classe."""
    res, types = {}, set()
    for code in codes:
        for s in analyser(code):
            if s.genre == "type":
                types.add(s.nom)
            if s.genre == "const" or (s.genre == "var" and RE_MAJUSCULES.match(s.nom) and "const" in s.detail):
                res[s.nom] = "constante"
            else:
                res[s.nom] = {"var": "variable", "fn": "fonction", "type": "classe"}[s.genre]
    res.update({nom: "classe" for nom in types})  # une classe garde sa couleur même vue comme constructeur
    return res


def membres(objet: str) -> list[Suggestion]:
    return [Suggestion(nom, "membre", f"{objet}.{sig}", f"{nom}()") for nom, sig in MEMBRES.get(objet, {}).items()]


# --------------------------------------------------------------------------
# Liste déroulante
# --------------------------------------------------------------------------
class DelegueCompletion(QStyledItemDelegate):
    def __init__(self, theme_fn, parent=None):
        super().__init__(parent)
        self.theme_fn = theme_fn

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 26)

    def paint(self, p: QPainter, opt, index: QModelIndex):
        t = self.theme_fn()
        r = QRectF(opt.rect).adjusted(3, 1, -3, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if opt.state & QStyle.StateFlag.State_Selected:
            fond = QColor(t["accent"])
            fond.setAlphaF(0.22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fond)
            p.drawRoundedRect(r, 5, 5)
        libelle, cle = GENRES.get(index.data(R_GENRE), ("?", "texte2"))
        couleur = QColor(t.get(cle, t["texte2"]))
        pastille = QRectF(r.left() + 4, r.center().y() - 8, 34, 16)
        fond = QColor(couleur)
        fond.setAlphaF(0.18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fond)
        p.drawRoundedRect(pastille, 4, 4)
        f = QFont(opt.font)
        f.setPixelSize(10)
        f.setBold(True)
        p.setFont(f)
        p.setPen(couleur)
        p.drawText(pastille, Qt.AlignmentFlag.AlignCenter, libelle)
        f = QFont(opt.font)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(t["texte"]))
        nom = index.data(Qt.ItemDataRole.DisplayRole)
        x = pastille.right() + 8
        p.drawText(QRectF(x, r.top(), r.width(), r.height()), Qt.AlignmentFlag.AlignVCenter, nom)
        x += p.fontMetrics().horizontalAdvance(nom) + 12
        f.setBold(False)
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(t["texte3"]))
        detail = p.fontMetrics().elidedText(index.data(R_DETAIL) or "", Qt.TextElideMode.ElideRight,
                                            int(r.right() - x - 6))
        p.drawText(QRectF(x, r.top(), r.right() - x, r.height()), Qt.AlignmentFlag.AlignVCenter, detail)
        p.restore()


def creer_completer(parent, theme_fn) -> QCompleter:
    modele = QStandardItemModel(parent)
    c = QCompleter(modele, parent)
    c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    c.setFilterMode(Qt.MatchFlag.MatchStartsWith)
    c.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
    c.setMaxVisibleItems(10)
    c.setWrapAround(False)
    c.popup().setItemDelegate(DelegueCompletion(theme_fn, c.popup()))
    c.popup().setObjectName("completion")
    return c


def remplir(completer: QCompleter, liste: list[Suggestion]):
    modele: QStandardItemModel = completer.model()
    modele.clear()
    for s in liste:
        it = QStandardItem(s.nom)
        it.setData(s.genre, R_GENRE)
        it.setData(s.detail, R_DETAIL)
        it.setData(s.insertion or s.nom, R_INSERTION)
        modele.appendRow(it)


# --------------------------------------------------------------------------
# Documentation en français (fiche au survol, aide aux paramètres)
# --------------------------------------------------------------------------
ARDUINO_DOC = {
    "pinMode": ("Configure une broche en entrée ou en sortie (dans setup()).",
                {"pin": "numéro de broche : 2, 13, A0…", "mode": "INPUT, OUTPUT ou INPUT_PULLUP"}),
    "digitalWrite": ("Met une broche de sortie à l'état haut ou bas.",
                     {"pin": "broche configurée en OUTPUT", "HIGH|LOW": "HIGH = tension de la carte, LOW = 0 V"}),
    "digitalRead": ("Lit l'état d'une broche d'entrée : HIGH ou LOW.", {"pin": "broche en INPUT ou INPUT_PULLUP"}),
    "analogRead": ("Lit une tension sur une entrée analogique : 0 (0 V) à 1023 (tension de référence).",
                   {"pin": "A0 à A5 sur Uno"}),
    "analogWrite": ("Sortie PWM (variation d'intensité ou de vitesse). Uno : broches 3, 5, 6, 9, 10, 11.",
                    {"pin": "broche PWM", "0-255": "rapport cyclique : 0 = éteint, 255 = plein"}),
    "delay": ("Met le programme en pause. Rien d'autre ne s'exécute pendant ce temps.", {"ms": "durée en millisecondes"}),
    "delayMicroseconds": ("Pause très courte.", {"us": "durée en microsecondes"}),
    "millis": ("Millisecondes écoulées depuis le démarrage (repasse à 0 après ~50 jours).", {}),
    "micros": ("Microsecondes écoulées depuis le démarrage.", {}),
    "map": ("Convertit une valeur d'une plage vers une autre (calcul entier).",
            {"value": "valeur à convertir", "fromLow": "début de la plage d'origine", "fromHigh": "fin de la plage d'origine",
             "toLow": "début de la plage cible", "toHigh": "fin de la plage cible"}),
    "constrain": ("Limite une valeur entre un minimum et un maximum.",
                  {"x": "valeur", "min": "minimum", "max": "maximum"}),
    "random": ("Nombre aléatoire entre min (inclus) et max (exclu).", {"min": "minimum", "max": "maximum (exclu)"}),
    "tone": ("Joue une note sur un buzzer passif.",
             {"pin": "broche du buzzer", "frequency": "fréquence en hertz", "duration": "durée en ms (facultatif)"}),
    "noTone": ("Arrête la note jouée par tone().", {"pin": "broche du buzzer"}),
    "pulseIn": ("Mesure la durée d'une impulsion (ex. écho d'un capteur ultrason).",
                {"pin": "broche à mesurer", "HIGH|LOW": "niveau de l'impulsion", "timeout": "délai max en µs"}),
    "attachInterrupt": ("Appelle une fonction instantanément sur un changement de broche. Uno : broches 2 et 3.",
                        {"digitalPinToInterrupt(pin)": "broche d'interruption", "isr": "fonction courte, sans delay()",
                         "mode": "RISING, FALLING ou CHANGE"}),
    "shiftOut": ("Envoie un octet bit par bit (registre à décalage 74HC595).",
                 {"dataPin": "broche de données", "clockPin": "broche d'horloge", "bitOrder": "MSBFIRST ou LSBFIRST",
                  "value": "octet à envoyer"}),
}
MEMBRES_DOC = {
    "begin": "Démarre la liaison (Serial : vitesse en bauds, ex. 9600 ou 115200).",
    "print": "Écrit une valeur sans retour à la ligne.",
    "println": "Écrit une valeur puis passe à la ligne.",
    "available": "Nombre d'octets reçus en attente de lecture.",
    "read": "Lit un octet reçu (-1 s'il n'y en a pas).",
}
CONST_DOC = {
    "HIGH": "Niveau haut : 5 V (Uno, Nano, Mega) ou 3,3 V (ESP32).",
    "LOW": "Niveau bas : 0 V.",
    "INPUT": "Broche en entrée (sans résistance de tirage : l'état « flotte » si rien n'est branché).",
    "OUTPUT": "Broche en sortie : 20 mA conseillés, 40 mA maximum absolu par broche sur AVR.",
    "INPUT_PULLUP": "Entrée avec résistance interne vers le +. Bouton vers GND : appuyé = LOW.",
    "LED_BUILTIN": "LED intégrée à la carte (broche 13 sur Uno et Nano).",
    "RISING": "Interruption au passage de LOW à HIGH.", "FALLING": "Interruption au passage de HIGH à LOW.",
    "CHANGE": "Interruption à chaque changement d'état.",
}
for _i in range(8):
    CONST_DOC[f"A{_i}"] = f"Entrée analogique {_i} (utilisable aussi comme broche numérique)."


@dataclass
class InfoSymbole:
    nom: str
    genre: str  # var | fn | type | const
    detail: str
    chemin: str = ""
    ligne: int = 0
    doc: str = ""


def _doc_autour(lignes: list[str], i: int) -> str:
    """Commentaire au-dessus de la ligne i (// … ou /** … */), ou en fin de ligne."""
    fin = lignes[i].split("//", 1)[1].strip() if "//" in lignes[i] else ""
    bloc, j = [], i - 1
    while j >= 0 and lignes[j].strip().startswith("//"):
        bloc.insert(0, lignes[j].strip().lstrip("/").strip())
        j -= 1
    if not bloc and j >= 0 and lignes[j].strip().endswith("*/"):
        while j >= 0:
            bloc.insert(0, lignes[j].strip().strip("/*").strip())
            if lignes[j].strip().startswith("/*"):
                break
            j -= 1
    return " ".join(x for x in bloc if x and not x.startswith("@")) or fin


def indexer(fichiers: dict[str, str]) -> dict[str, InfoSymbole]:
    """Symboles de tous les fichiers, avec fichier, ligne et commentaire de documentation."""
    res: dict[str, InfoSymbole] = {}
    for chemin, code in fichiers.items():
        lignes = code.split("\n")
        propre = RE_COMMENTAIRES.sub(lambda m: " " * len(m.group(0)), code)

        def ligne_de(pos):
            return code.count("\n", 0, pos)

        def ajouter(nom, genre, detail, pos):
            i = ligne_de(pos)
            info = InfoSymbole(nom, genre, detail, chemin, i + 1, _doc_autour(lignes, i))
            ancien = res.get(nom)
            if ancien is None or (not ancien.doc and info.doc) or (ancien.genre != "type" and genre == "type"):
                res[nom] = info

        for m in RE_DEFINE.finditer(code):
            ajouter(m.group(1), "const", f"#define {m.group(1)} {(m.group(2) or '').strip()}"[:80], m.start())
        for m in RE_TYPE.finditer(propre):
            ajouter(m.group(2), "type", f"{m.group(1)} {m.group(2)}", m.start(2))
        for s in analyser(code):  # fonctions et variables : on retrouve leur position
            if s.genre in ("fn", "var") and s.nom not in res or (s.nom in res and res[s.nom].chemin == chemin
                                                                  and res[s.nom].genre not in ("type", "const")):
                m = re.search(rf"\b{re.escape(s.nom)}\b\s*(\(|=|;|\[|,|\))", propre)
                if m:
                    genre = s.genre
                    if genre == "var" and RE_MAJUSCULES.match(s.nom) and "const" in s.detail:
                        genre = "const"
                    detail = s.detail if s.genre == "fn" else f"{s.detail} {s.nom}"
                    if genre == "const":  # on montre la valeur : const uint8_t PIN_LED = 13
                        detail = lignes[ligne_de(m.start())].split(";")[0].split("//")[0].strip()[:80]
                    ajouter(s.nom, genre, detail, m.start())
    return res


def signature(nom: str, objet: str, index: dict) -> tuple[str, list[str], str] | None:
    """(libellé, paramètres, description) de la fonction appelée, ou None."""
    if objet and objet in MEMBRES and nom in MEMBRES[objet]:
        sig = f"{objet}.{MEMBRES[objet][nom]}"
        return sig, _params(sig), MEMBRES_DOC.get(nom, "")
    info = index.get(nom)
    if info and info.genre == "fn":
        return info.detail, _params(info.detail), info.doc
    if nom in ARDUINO_API:
        sig = ARDUINO_API[nom]
        return sig, _params(sig), ARDUINO_DOC.get(nom, ("", {}))[0]
    return None


def _params(sig: str) -> list[str]:
    m = re.search(r"\((.*)\)", sig)
    if not m or not m.group(1).strip():
        return []
    morceaux, prof, cour = [], 0, ""
    for c in m.group(1):
        if c in "(<":
            prof += 1
        elif c in ")>":
            prof -= 1
        if c == "," and prof == 0:
            morceaux.append(cour.strip())
            cour = ""
        else:
            cour += c
    return morceaux + [cour.strip()]
