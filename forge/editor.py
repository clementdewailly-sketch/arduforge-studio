"""Éditeur C++ : numéros de ligne, coloration syntaxique, indentation automatique."""
import difflib
import html
import re
from pathlib import Path

from PySide6.QtCore import QModelIndex, QPointF, QRect, QTimer, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QKeySequence, QTextDocument, QFont, QFontDatabase, QPainter, QSyntaxHighlighter,
                           QPolygonF, QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import QFrame, QLabel, QMessageBox, QPlainTextEdit, QTextEdit, QVBoxLayout, QWidget

from . import mise_en_forme, polices
from .animations import Anim, duree, fondu_entree

from . import theme as themes
from .snippets import developper
from . import completion as compl

MOTS_CLES = (
    "alignas alignof auto bool break case catch char class const constexpr const_cast continue "
    "default delete do double dynamic_cast else enum explicit extern false float for friend goto "
    "if inline int long mutable namespace new noexcept nullptr operator private protected public "
    "register reinterpret_cast return short signed sizeof static static_cast struct switch "
    "template this throw true try typedef typename union unsigned using virtual void volatile "
    "while uint8_t uint16_t uint32_t uint64_t int8_t int16_t int32_t int64_t size_t byte word "
    "boolean String"
).split()

ARDUINO = (
    "setup loop pinMode digitalWrite digitalRead analogRead analogWrite analogReference delay "
    "delayMicroseconds millis micros tone noTone pulseIn shiftOut shiftIn attachInterrupt "
    "detachInterrupt interrupts noInterrupts map constrain min max abs random randomSeed Serial "
    "Serial1 Serial2 Serial3 Wire SPI EEPROM PROGMEM F digitalPinToInterrupt bitRead bitWrite lowByte highByte"
).split()

CONTROLE = "if else for while do switch case default break continue return goto try catch throw".split()
MOTS_TYPE = [m for m in MOTS_CLES if m not in CONTROLE]

CONSTANTES = (
    "HIGH LOW INPUT OUTPUT INPUT_PULLUP LED_BUILTIN A0 A1 A2 A3 A4 A5 A6 A7 RISING FALLING CHANGE "
    "MSBFIRST LSBFIRST DEC HEX BIN OCT PI HALF_PI TWO_PI DEG_TO_RAD RAD_TO_DEG SERIAL_8N1"
).split()

def _fmt(couleur, gras=False, italique=False):
    f = QTextCharFormat()
    f.setForeground(QColor(couleur))
    if gras:
        f.setFontWeight(QFont.Weight.Bold)
    f.setFontItalic(italique)
    return f


class ColorationCpp(QSyntaxHighlighter):
    RE_IDENT = re.compile(r"\b[A-Za-z_]\w*\b")

    def __init__(self, doc, theme):
        super().__init__(doc)
        self.symboles: dict[str, str] = {}  # nom -> clé de couleur (tes variables, fonctions…)
        self.appliquer_theme(theme)

    def definir_symboles(self, symboles: dict):
        if symboles != self.symboles:
            self.symboles = symboles
            self.rehighlight()

    def appliquer_theme(self, t):
        mots = r"\b(" + "|".join(MOTS_TYPE) + r")\b"
        controle = r"\b(" + "|".join(CONTROLE) + r")\b"
        ard = r"\b(" + "|".join(ARDUINO) + r")\b"
        const = r"\b(" + "|".join(CONSTANTES) + r")\b"
        gras = t.get("mots_gras", True)
        self.regles = [
            (QRegularExpression(r"\b(0x[0-9A-Fa-f]+|0b[01]+|\d+\.?\d*[fFuUlL]*)\b"), _fmt(t["nombre"])),
            (QRegularExpression(mots), _fmt(t["mot"], gras=gras)),
            (QRegularExpression(controle), _fmt(t["controle"], gras=gras)),
            (QRegularExpression(ard), _fmt(t["arduino"])),
            (QRegularExpression(const), _fmt(t["constante"])),
        ]
        self.regles_finales = [  # appliquées en dernier : elles l'emportent sur tout le reste
            (QRegularExpression(r"^\s*#\s*\w+.*$"), _fmt(t["prepro"])),
            (QRegularExpression(r"\"(\\.|[^\"\\])*\"|'(\\.|[^'\\])*'"), _fmt(t["chaine"])),
            (QRegularExpression(r"//[^\n]*"), _fmt(t["comment"], italique=True)),
        ]
        self.fmt_symboles = {cle: _fmt(t[cle]) for cle in ("variable", "fonction", "classe", "constante")}
        self.fmt_bloc = _fmt(t["comment"], italique=True)
        self.rehighlight()

    def _appliquer(self, texte, regles):
        for regex, fmt in regles:
            it = regex.globalMatch(texte)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), fmt)

    def highlightBlock(self, texte):
        self._appliquer(texte, self.regles)
        if self.symboles:  # tes symboles et ceux des modules importés
            for m in self.RE_IDENT.finditer(texte):
                cle = self.symboles.get(m.group(0))
                if cle:
                    self.setFormat(m.start(), m.end() - m.start(), self.fmt_symboles[cle])
        self._appliquer(texte, self.regles_finales)
        # commentaires multilignes /* ... */
        self.setCurrentBlockState(0)
        if self.previousBlockState() == 1:
            debut, saut = 0, 0
        else:
            debut, saut = texte.find("/*"), 2
        while debut >= 0:
            fin = texte.find("*/", debut + saut)
            if fin == -1:
                self.setCurrentBlockState(1)
                self.setFormat(debut, len(texte) - debut, self.fmt_bloc)
                break
            self.setFormat(debut, fin + 2 - debut, self.fmt_bloc)
            debut, saut = texte.find("/*", fin + 2), 2


class _ZoneNumeros(QWidget):
    def __init__(self, editeur):
        super().__init__(editeur)
        self.editeur = editeur

    def sizeHint(self):
        return QSize(self.editeur.largeur_numeros(), 0)

    def paintEvent(self, event):
        self.editeur.peindre_numeros(event)


PAIRES = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
FERMANTS = {")", "]", "}"}
PAIRES_AUTO = True  # réglage Apparence > Éditeur
GUIDES = True  # guides d'indentation et accolade correspondante (Apparence > Éditeur)
OUVRANTS = {"(": ")", "[": "]", "{": "}"}
_MASQUE = re.compile(r'//[^\n]*|/\*.*?(?:\*/|$)|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)


def masque_code(texte: str) -> str:
    """Le texte avec commentaires et chaînes remplacés par des espaces (même longueur)."""
    return _MASQUE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), texte)


def paire_appariee(masque: str, pos: int):
    """Parenthèse, crochet ou accolade touchant le curseur (juste après, sinon juste avant) et sa correspondante.
    Renvoie (position, position correspondante ou None) ou None si le curseur ne touche aucun de ces caractères."""
    for i in (pos, pos - 1):
        if not 0 <= i < len(masque):
            continue
        ch = masque[i]
        if ch in OUVRANTS:
            ferme, pas, fin = OUVRANTS[ch], 1, len(masque)
        elif ch in FERMANTS:
            ferme, pas, fin = next(o for o, f in OUVRANTS.items() if f == ch), -1, -1
        else:
            continue
        prof = 0
        for j in range(i, fin, pas):
            if masque[j] == ch:
                prof += 1
            elif masque[j] == ferme:
                prof -= 1
                if prof == 0:
                    return i, j
        return i, None
    return None


LARGEUR_BULLE = 520
GENRES = {"fn": ("fonction", "fonction"), "var": ("variable", "variable"), "type": ("type", "classe"),
          "const": ("constante", "constante")}


def _melange(a: str, b: str, t: float) -> str:
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


class Bulle:
    """Met en forme les bulles d'aide : étiquette colorée, bloc de code coloré comme l'éditeur, texte aéré."""

    def __init__(self, t: dict, police: str, taille: float, symboles: dict):
        self.t, self.police, self.taille, self.symboles = t, police, taille, symboles

    def code(self, texte: str, actif: tuple[int, int] | None = None) -> str:
        """Code coloré ; `actif` = (début, fin) du passage à mettre en évidence (paramètre en cours)."""
        from .surlignage import lignes_html
        t = self.t
        if actif:
            a, b = actif
            fond = _melange(t["editeur"], t["accent"], 0.30)
            milieu = "".join(lignes_html(texte[a:b], t, self.symboles))
            corps = ("".join(lignes_html(texte[:a], t, self.symboles))
                     + f"<span style='background-color:{fond}; font-weight:700; text-decoration:underline'>{milieu}</span>"
                     + "".join(lignes_html(texte[b:], t, self.symboles)))
        else:
            corps = "<br>".join(lignes_html(texte, t, self.symboles))
        return f"<span style=\"font-family:'{self.police}'; font-size:{self.taille:.1f}pt; color:{t['texte']}\">{corps}</span>"

    def bloc(self, texte: str, couleur: str, actif=None) -> str:
        """Bloc de code sur le fond de l'éditeur, avec un liseré de couleur à gauche."""
        return (f"<table cellspacing='0' cellpadding='0' style='margin-top:5px; margin-bottom:2px'><tr>"
                f"<td width='3' bgcolor='{couleur}'></td>"
                f"<td bgcolor='{self.t['editeur']}' style='padding:6px 10px; white-space:pre-wrap'>{self.code(texte, actif)}</td>"
                f"</tr></table>")

    def etiquette(self, genre: str, couleur: str, lieu: str = "") -> str:
        h = f"<span style='color:{couleur}; font-weight:700; font-size:8pt'>{html.escape(genre.upper())}</span>"
        if lieu:
            h += f"<span style='color:{self.t['texte3']}; font-size:8pt'>&nbsp;&nbsp;·&nbsp;&nbsp;{html.escape(lieu)}</span>"
        return h

    def texte(self, s: str, cle: str = "texte") -> str:
        """Texte lisible : `code` et constantes (HIGH, OUTPUT…) colorés, **gras**, retours à la ligne gardés."""
        morceaux = re.split(r"(`[^`]+`|\*\*[^*]+\*\*|\b[A-Z][A-Z0-9_]{2,}\b)", s)
        h = ""
        for m in morceaux:
            if not m:
                continue
            if m.startswith("`") and m.endswith("`"):
                h += self.code(m[1:-1])
            elif m.startswith("**"):
                h += f"<b>{html.escape(m[2:-2])}</b>"
            elif re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", m) and (m in CONSTANTES or m in compl.CONST_DOC):
                h += self.code(m)
            else:
                h += html.escape(m).replace("\n", "<br>")
        return f"<span style='color:{self.t[cle]}'>{h}</span>"

    def parametre(self, nom: str, aide: str, actif: bool = False) -> str:
        t = self.t
        puce = f"<span style='color:{t['accent'] if actif else t['texte3']}'>{'▸' if actif else '•'}</span>"
        poids = "font-weight:700;" if actif else ""
        return (f"<tr><td style='padding:1px 6px 1px 0'>{puce}</td>"
                f"<td style='padding:1px 10px 1px 0; white-space:pre; {poids}'>{self.code(nom)}</td>"
                f"<td style='padding:1px 0'>{self.texte(aide, 'texte' if actif else 'texte2')}</td></tr>")

    def parametres(self, lignes: list[str]) -> str:
        return f"<table cellspacing='0' cellpadding='0' style='margin-top:4px'>{''.join(lignes)}</table>" if lignes else ""

    def pied(self, s: str) -> str:
        return f"<div style='margin-top:6px; color:{self.t['texte3']}; font-size:8pt'>{html.escape(s)}</div>"


class Infobulle(QFrame):
    """Petite fiche flottante dans l'éditeur (aide aux paramètres, survol)."""

    def __init__(self, parent):
        super().__init__(parent, objectName="infobulle")
        self.texte = QLabel(textFormat=Qt.TextFormat.RichText, wordWrap=True)
        self.texte.setMaximumWidth(LARGEUR_BULLE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.addWidget(self.texte)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def montrer(self, html_, x, y, au_dessus=False):
        nouveau = not self.isVisible() or html_ != self.texte.text()
        mesure = QTextDocument()
        mesure.setDefaultFont(self.texte.font())
        mesure.setHtml(html_)
        self.texte.setFixedWidth(int(min(LARGEUR_BULLE, mesure.idealWidth() + 6)))  # largeur naturelle, retour à la ligne au-delà
        self.texte.setText(html_)
        self.adjustSize()
        p = self.parentWidget()
        x = max(4, min(x, p.width() - self.width() - 4))
        y = y - self.height() - 6 if au_dessus else y + 6
        if y < 2:
            y = 2
        self.move(x, y)
        self.raise_()
        if not self.isVisible():
            self.show()
            fondu_entree(self, 130)
        elif nouveau:
            self.update()


def lignes_modifiees(avant: list[str], apres: list[str]) -> tuple[dict[int, str], set[int]]:
    """Différences par ligne : ({n° de ligne actuelle: "ajout" | "modif"}, {n° de ligne suivie d'une suppression})."""
    marques, suppressions = {}, set()
    sm = difflib.SequenceMatcher(None, avant, apres, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "insert":
            marques.update({j: "ajout" for j in range(j1, j2)})
        elif op == "replace":  # n lignes remplacées par m : n modifiées, le reste ajouté (ou supprimé)
            marques.update({j: "modif" if j - j1 < i2 - i1 else "ajout" for j in range(j1, j2)})
            if i2 - i1 > j2 - j1:
                suppressions.add(j2 - 1)
        elif op == "delete":
            suppressions.add(max(0, j1 - 1) if j1 else -1)
    return marques, suppressions


class EditeurCode(QPlainTextEdit):
    modifie = Signal(bool)
    demande = Signal(str, str)  # consigne, extrait de code -> assistant
    aller_definition = Signal(str, int)  # fichier, ligne (Ctrl+clic)

    def __init__(self, chemin: Path, theme="minuit", taille=11, famille="", parent=None):
        super().__init__(parent)
        self.chemin = Path(chemin)
        self.theme = themes.get(theme)
        self.zone = _ZoneNumeros(self)
        police = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        police.setFamily(polices.code(famille))  # vide = Consolas (celle de VS Code)
        police.setPointSize(taille)
        self.setFont(polices.regler(police))
        self.document().setDocumentMargin(8)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 2)
        self.coloration = ColorationCpp(self.document(), self.theme)
        self.raccourcis_fn = lambda: {}  # {déclencheur: code}, fourni par la fenêtre
        self.fichiers_fn = lambda: {}  # {chemin: texte} des fichiers du projet, fourni par la fenêtre
        self._index: dict = {}  # symboles du projet (fiche au survol, aide aux paramètres)
        self.infobulle = Infobulle(self.viewport())
        self.survol = Infobulle(self.viewport())
        self._pos_souris = None
        self.minuteur_survol = QTimer(self, singleShot=True, interval=420, timeout=self._fiche_survol)
        self.setMouseTracking(True)
        self.cursorPositionChanged.connect(self._aide_parametres)
        self.completer = compl.creer_completer(self, lambda: self.theme)
        self.completer.setWidget(self)
        self.completer.activated[QModelIndex].connect(self._completion_choisie)
        self._champs: list[list] = []  # session de raccourci : [[num, début, fin], …] ordonnés
        self._champ = -1
        self._rang = 0
        self._en_recopie = False
        self._mode = ""
        self.textChanged.connect(self._recopie_directe)
        # coloration de tes symboles, recalculée peu après chaque modification
        self.minuteur_symboles = QTimer(self, singleShot=True, interval=400, timeout=self.maj_symboles)
        self.textChanged.connect(self.minuteur_symboles.start)
        self.minuteur_symboles.start()

        self._masque, self._masque_rev = "", -1  # texte sans commentaires ni chaînes (accolade correspondante)
        self._unite = (-1, 2)  # (révision, largeur d'un niveau d'indentation)
        self._guide_actif = None  # (ligne de {, ligne de }, colonne) du bloc où se trouve le curseur
        # marques de modification dans la marge : comparées au texte du dernier enregistrement
        self._reference: list[str] = []
        self._marques: dict[int, str] = {}
        self._suppressions: set[int] = set()
        self._opacite_marques = 1.0
        self._fondu_marques = None
        self.minuteur_marques = QTimer(self, singleShot=True, interval=250, timeout=self._maj_marques)
        self.textChanged.connect(self.minuteur_marques.start)
        self.blockCountChanged.connect(lambda _: self._maj_marge())
        self.updateRequest.connect(self._maj_zone)
        self.cursorPositionChanged.connect(self._surligner_ligne)
        self.document().modificationChanged.connect(self.modifie.emit)
        self._maj_marge()
        self.appliquer_theme(theme)
        self.charger()

    # --- fichier ----------------------------------------------------------
    def charger(self):
        try:
            texte = self.chemin.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            texte = self.chemin.read_text(encoding="latin-1")
        self.setPlainText(texte)
        self.document().setModified(False)
        self._reference = texte.split("\n")
        self.minuteur_marques.stop()
        self._marques, self._suppressions = {}, set()
        self.zone.update()

    def enregistrer(self) -> bool:
        try:
            tmp = self.chemin.with_name(self.chemin.name + ".tmp")
            tmp.write_text(self.toPlainText(), encoding="utf-8", newline="\n")
            tmp.replace(self.chemin)  # écriture atomique : pas de fichier à moitié écrit
        except OSError as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer {self.chemin.name} :\n{e}")
            return False
        self.document().setModified(False)
        self._reference = self.toPlainText().split("\n")
        self.minuteur_marques.stop()
        self._effacer_marques()
        return True

    # --- marques de modification ------------------------------------------
    def _maj_marques(self):
        if self._fondu_marques is not None:
            self._fondu_marques.stop()
            self._fondu_marques = None
        self._opacite_marques = 1.0
        self._marques, self._suppressions = lignes_modifiees(self._reference, self.toPlainText().split("\n"))
        self.zone.update()

    def _effacer_marques(self):
        """Après l'enregistrement : les marques s'effacent en fondu."""
        if not self._marques and not self._suppressions:
            return

        def pas(v):
            self._opacite_marques = v
            self.zone.update()

        def fin():
            self._fondu_marques = None
            self._marques, self._suppressions = {}, set()
            self._opacite_marques = 1.0
            self.zone.update()

        if self._fondu_marques is not None:
            self._fondu_marques.stop()
        self._fondu_marques = Anim(self, duree(450), pas, fin, depart=1.0, arrivee=0.0).start()

    @property
    def est_modifie(self) -> bool:
        return self.document().isModified()

    # --- apparence --------------------------------------------------------
    def appliquer_theme(self, nom):
        self.theme = themes.get(nom)
        t = self.theme
        self.setStyleSheet(f"QPlainTextEdit {{ background:{t['editeur']}; color:{t['texte']}; border:none;"
                           f" selection-background-color:{t['selection']}; selection-color:{t['texte']}; }}")
        self.coloration.appliquer_theme(self.theme)
        self._surligner_ligne()
        self.zone.update()
        self.viewport().update()

    def changer_police(self, taille, famille=""):
        f = self.font()
        f.setFamily(polices.code(famille))
        f.setPointSize(taille)
        self.setFont(polices.regler(f))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 2)
        self._maj_marge()

    def largeur_numeros(self):
        chiffres = max(3, len(str(self.blockCount())))
        return 24 + self.fontMetrics().horizontalAdvance("9") * chiffres

    def _maj_marge(self):
        self.setViewportMargins(self.largeur_numeros(), 0, 0, 0)

    def _maj_zone(self, rect, dy):
        if dy:
            self.zone.scroll(0, dy)
        else:
            self.zone.update(0, rect.y(), self.zone.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.zone.setGeometry(QRect(cr.left(), cr.top(), self.largeur_numeros(), cr.height()))

    def peindre_numeros(self, event):
        p = QPainter(self.zone)
        p.fillRect(event.rect(), QColor(self.theme["num_fond"]))
        bloc = self.firstVisibleBlock()
        num = bloc.blockNumber()
        haut = round(self.blockBoundingGeometry(bloc).translated(self.contentOffset()).top())
        bas = haut + round(self.blockBoundingRect(bloc).height())
        courant = self.textCursor().blockNumber()
        x_marque = self.zone.width() - 7
        couleurs = {"ajout": QColor(self.theme["succes"]), "modif": QColor(self.theme["accent"])}
        for c in couleurs.values():
            c.setAlphaF(0.85 * self._opacite_marques)
        rouge = QColor(self.theme["erreur"])
        rouge.setAlphaF(0.9 * self._opacite_marques)
        if -1 in self._suppressions and num == 0:  # lignes supprimées tout en haut
            self._triangle(p, x_marque, haut, rouge)
        while bloc.isValid() and haut <= event.rect().bottom():
            if bloc.isVisible() and bas >= event.rect().top():
                p.setPen(QColor(self.theme["texte"] if num == courant else self.theme["num"]))
                p.drawText(0, haut, self.zone.width() - 14, self.fontMetrics().height(),
                           Qt.AlignmentFlag.AlignRight, str(num + 1))
                genre = self._marques.get(num)
                if genre:
                    p.fillRect(QRect(x_marque, haut + 1, 3, bas - haut - 1), couleurs[genre])
                if num in self._suppressions:
                    self._triangle(p, x_marque, bas, rouge)
            bloc = bloc.next()
            haut = bas
            bas = haut + round(self.blockBoundingRect(bloc).height())
            num += 1

    @staticmethod
    def _triangle(p: QPainter, x: int, y: int, couleur: QColor):
        """Petit triangle rouge entre deux lignes : des lignes ont été supprimées ici."""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(couleur)
        p.drawPolygon(QPolygonF([QPointF(x - 1, y - 4), QPointF(x + 5, y), QPointF(x - 1, y + 4)]))
        p.restore()

    def _surligner_ligne(self):
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(self.theme["ligne"]))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        selections = [sel]
        for i, (num, debut, fin) in enumerate(self._champs):
            if num == 0:
                continue
            ch = QTextEdit.ExtraSelection()
            couleur = QColor(self.theme["accent"])
            couleur.setAlphaF(0.28 if i == self._champ else 0.12)
            ch.format.setBackground(couleur)
            ch.cursor = self._plage(debut, fin)
            selections.append(ch)
        self._guide_actif = None
        paire = self._paire_curseur() if GUIDES else None
        if paire:
            i, j = paire
            couleur = QColor(self.theme["accent" if j is not None else "erreur"])
            couleur.setAlphaF(0.26)
            for k in (i, j):
                if k is None:
                    continue
                sel_b = QTextEdit.ExtraSelection()
                sel_b.format.setBackground(couleur)
                sel_b.format.setFontWeight(QFont.Weight.Bold)
                cur = QTextCursor(self.document())
                cur.setPosition(k)
                cur.setPosition(k + 1, QTextCursor.MoveMode.KeepAnchor)
                sel_b.cursor = cur
                selections.append(sel_b)
            if j is not None and self._masque[i] in "{}":
                doc = self.document()
                a, b = sorted((i, j))
                bloc_a, bloc_b = doc.findBlock(a), doc.findBlock(b)
                if bloc_b.blockNumber() - bloc_a.blockNumber() > 1:
                    texte_a = bloc_a.text()
                    self._guide_actif = (bloc_a.blockNumber(), bloc_b.blockNumber(),
                                         len(texte_a) - len(texte_a.lstrip(" \t")))
        avant = getattr(self, "_guide_dessine", None)
        self.setExtraSelections(selections)
        if self._guide_actif != avant:
            self._guide_dessine = self._guide_actif
            self.viewport().update()

    def _paire_curseur(self):
        """Accolade, parenthèse ou crochet sous le curseur et sa correspondante (hors commentaires et chaînes)."""
        doc = self.document()
        if self._masque_rev != doc.revision():
            texte = self.toPlainText()
            # caractères hors du plan de base (émojis) : positions Qt décalées, on ne surligne rien
            self._masque = masque_code(texte) if len(texte) == doc.characterCount() - 1 else ""
            self._masque_rev = doc.revision()
        if not self._masque or self.textCursor().hasSelection():
            return None
        return paire_appariee(self._masque, self.textCursor().position())

    def _unite_indent(self) -> int:
        """Largeur d'un niveau d'indentation du fichier (2 ou 4 espaces le plus souvent)."""
        doc = self.document()
        if self._unite[0] != doc.revision():
            retraits = []
            bloc = doc.begin()
            while bloc.isValid() and len(retraits) < 400:
                t = bloc.text().expandtabs(2)
                if t.strip() and not t.lstrip().startswith(("*", "#")):
                    r = len(t) - len(t.lstrip(" "))
                    if r:
                        retraits.append(r)
                bloc = bloc.next()
            self._unite = (doc.revision(), max(2, min(8, min(retraits))) if retraits else 2)
        return self._unite[1]

    def _peindre_guides(self):
        """Fins traits verticaux à chaque niveau d'indentation ; celui du bloc { } du curseur en couleur d'accent."""
        p = QPainter(self.viewport())
        unite = self._unite_indent()
        espace = self.fontMetrics().horizontalAdvance(" ")
        gauche = self.contentOffset().x() + self.document().documentMargin()
        normal = QColor(self.theme["num"])
        normal.setAlphaF(0.45)
        actif = QColor(self.theme["accent"])
        actif.setAlphaF(0.75)
        bloc = self.firstVisibleBlock()
        bas_vue = self.viewport().rect().bottom()
        while bloc.isValid():
            geo = self.blockBoundingGeometry(bloc).translated(self.contentOffset())
            if geo.top() > bas_vue:
                break
            if bloc.isVisible():
                t = bloc.text().expandtabs(2)
                if not t.strip():  # ligne vide : les guides de la ligne suivante la traversent
                    suivant, n = bloc.next(), 0
                    while suivant.isValid() and not suivant.text().strip() and n < 50:
                        suivant, n = suivant.next(), n + 1
                    t = suivant.text().expandtabs(2) if suivant.isValid() else ""
                    retrait = min(len(t) - len(t.lstrip(" ")), 200)
                else:
                    retrait = len(t) - len(t.lstrip(" "))
                num = bloc.blockNumber()
                for col in range(0, retrait, unite):
                    g = self._guide_actif
                    est_actif = g and g[0] < num < g[1] and col == g[2] - g[2] % unite
                    p.setPen(actif if est_actif else normal)
                    x = round(gauche + col * espace) + 1
                    p.drawLine(x, round(geo.top()), x, round(geo.bottom()) - 1)
            bloc = bloc.next()
        p.end()

    # --- saisie -----------------------------------------------------------
    liaison = None  # session à plusieurs : document partagé (voir session.LiaisonEditeur)
    curseurs_distants: dict = {}

    def paintEvent(self, e):
        super().paintEvent(e)
        if GUIDES:
            self._peindre_guides()
        if self.curseurs_distants:
            from .session import dessiner_curseurs
            dessiner_curseurs(self)

    def keyPressEvent(self, e):
        if self.liaison is not None and (e.matches(QKeySequence.StandardKey.Undo)
                                         or e.matches(QKeySequence.StandardKey.Redo)):
            self.liaison.annuler(refaire=e.matches(QKeySequence.StandardKey.Redo))  # seulement mes modifications
            return
        popup = self.completer.popup()
        if popup.isVisible():  # touches de la liste déroulante (si elle ne les a pas déjà prises)
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                index = popup.currentIndex()
                popup.hide()
                if index.isValid():
                    self._completion_choisie(index)
                return
            if e.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Backtab):
                popup.hide()
                return
            if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                modele, ligne = popup.model(), popup.currentIndex().row()
                pas = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1, Qt.Key.Key_PageUp: -8, Qt.Key.Key_PageDown: 8}[e.key()]
                popup.setCurrentIndex(modele.index(max(0, min(modele.rowCount() - 1, ligne + pas)), 0))
                return
        if e.key() == Qt.Key.Key_Space and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._completer(force=True)
            return
        self._touche(e)
        texte = e.text()
        if texte and (texte.isalnum() or texte in "_."):
            self._completer()
        elif popup.isVisible() and e.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self._completer(force=True)
        elif popup.isVisible() and texte:
            popup.hide()

    def _paires(self, e) -> bool:
        """Parenthèses, crochets, accolades et guillemets fermés automatiquement. True si la touche est traitée."""
        if not PAIRES_AUTO or e.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            return False
        c = self.textCursor()
        doc = self.document()
        avant_c = doc.characterAt(c.position() - 1)
        apres_c = doc.characterAt(c.position())
        ligne = c.block().text()[: c.positionInBlock()]
        if e.key() == Qt.Key.Key_Backspace and not c.hasSelection():
            if avant_c in PAIRES and PAIRES[avant_c] == apres_c:  # ( | )  ->  rien
                c.beginEditBlock()
                c.deletePreviousChar()
                c.deleteChar()
                c.endEditBlock()
                return True
            return False
        t = e.text()
        if len(t) != 1:
            return False
        if c.hasSelection() and t in PAIRES:  # entoure la sélection
            debut, fin = c.selectionStart(), c.selectionEnd()
            c.beginEditBlock()
            c.setPosition(fin)
            c.insertText(PAIRES[t])
            c.setPosition(debut)
            c.insertText(t)
            c.endEditBlock()
            c.setPosition(debut + 1)
            c.setPosition(fin + 1, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(c)
            return True
        if (t in FERMANTS or t in "\"'") and apres_c == t and not c.hasSelection():
            if t in "\"'" and ligne.count(t) % 2 == 0:
                pass  # on ouvre une nouvelle chaîne
            else:
                c.movePosition(QTextCursor.MoveOperation.Right)  # on passe par-dessus le fermant
                self.setTextCursor(c)
                return True
        if t not in PAIRES or c.hasSelection():
            return False
        sans_chaines = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "", ligne)
        if "//" in sans_chaines or sans_chaines.count('"') % 2 or sans_chaines.count("'") % 2:
            return False  # dans un commentaire ou une chaîne : on n'ajoute rien
        if apres_c and not (apres_c.isspace() or apres_c in ")]};,\u2029"):
            return False  # juste avant un mot : on laisse tel quel
        if t in "\"'" and avant_c and (avant_c.isalnum() or avant_c in "\\_"):
            return False  # apostrophe dans un mot, caractère échappé
        if t == "'" and ligne.rstrip().startswith("#"):
            return False
        c.beginEditBlock()
        c.insertText(t + PAIRES[t])
        c.endEditBlock()
        c.movePosition(QTextCursor.MoveOperation.Left)
        self.setTextCursor(c)
        return True

    def _touche(self, e):
        c = self.textCursor()
        if self._champs:
            if e.key() == Qt.Key.Key_Escape:
                self._fin_session()
                return
            if e.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                if self._dans_session():
                    self._aller_champ(self._rang + (-1 if e.key() == Qt.Key.Key_Backtab else 1))
                    return
                self._fin_session()
        if e.key() == Qt.Key.Key_Tab and not c.hasSelection():
            if self._developper_declencheur():
                return
            c.insertText("  ")
            return
        if self._paires(e):
            return
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            ligne = c.block().text()[: c.positionInBlock()]
            base = indent = re.match(r"\s*", ligne).group(0)
            if ligne.rstrip().endswith("{"):
                indent += "  "
            reste = c.block().text()[c.positionInBlock():]
            c.beginEditBlock()
            c.insertText("\n" + indent)
            if ligne.rstrip().endswith("{") and reste.lstrip().startswith("}"):
                pos = c.position()  # {|}  ->  bloc ouvert avec l'accolade sur sa propre ligne
                c.insertText("\n" + base)
                c.setPosition(pos)
            c.endEditBlock()
            self.setTextCursor(c)
            return
        if e.key() == Qt.Key.Key_BraceRight:
            ligne = c.block().text()
            if not ligne.strip() and len(ligne) >= 2 and c.positionInBlock() == len(ligne):
                c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, 2)
                c.removeSelectedText()
        super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        menu = self.createStandardContextMenu()
        extrait = self.textCursor().selectedText().replace("\u2029", "\n")
        menu.addSeparator()
        sous = menu.addMenu("✦ Demander à Claude")
        cible = "ce code" if extrait else f"le fichier {self.chemin.name}"
        for texte, consigne in (("Expliquer", f"Explique {cible}."),
                                ("Corriger", f"Trouve et corrige les problèmes dans {cible}."),
                                ("Améliorer", f"Propose une version plus claire et plus sûre de {cible}.")):
            sous.addAction(texte, lambda c=consigne: self.demande.emit(c, extrait))
        if not self.isReadOnly():
            menu.addAction("Mettre en forme le code (Ctrl+T)", self.mettre_en_forme)
        menu.exec(e.globalPos())

    # --- raccourcis de code -------------------------------------------------
    def inserer_raccourci(self, code: str):
        """Insère un raccourci ; Tab passe d'un champ à l'autre, Échap termine."""
        self._fin_session()
        c = self.textCursor()
        ligne = c.block().text()
        indent = re.match(r"\s*", ligne).group(0)
        texte, champs = developper(code, indent)
        c.beginEditBlock()
        if c.hasSelection():
            c.removeSelectedText()
        elif ligne.strip() and c.positionInBlock() == len(ligne):
            c.insertText("\n" + indent)  # ligne déjà remplie : on insère en dessous
        debut = c.position()
        c.insertText(texte)
        c.endEditBlock()
        # un curseur de début qui ne bouge pas quand on tape au début du champ + un curseur de fin qui suit
        ordre = sorted({n for n, _, _ in champs if n}) + [0]
        for num in ordre:
            for n, a, b in champs:
                if n != num:
                    continue
                d = QTextCursor(self.document())
                d.setPosition(debut + a)
                d.setKeepPositionOnInsert(True)
                f = QTextCursor(self.document())
                f.setPosition(debut + b)
                self._champs.append([n, d, f])
        self._aller_champ(0)

    def _developper_declencheur(self) -> bool:
        c = self.textCursor()
        avant = c.block().text()[: c.positionInBlock()]
        m = re.search(r"[A-Za-z_]\w*$", avant)
        code = self.raccourcis_fn().get(m.group(0)) if m else None
        if not code:
            return False
        c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(m.group(0)))
        self.setTextCursor(c)
        self.inserer_raccourci(code)
        return True

    def _premiers(self):
        """Index de la première occurrence de chaque numéro (les autres sont des copies)."""
        vus, res = set(), []
        for i, (n, _, _) in enumerate(self._champs):
            if n not in vus:
                vus.add(n)
                res.append(i)
        return res

    def _dans_session(self):
        if not (0 <= self._champ < len(self._champs)):
            return False
        _, d, f = self._champs[self._champ]
        return d.position() <= self.textCursor().position() <= f.position()

    def _plage(self, d, f) -> QTextCursor:
        """Curseur neuf sélectionnant [d, f] (sans hériter des réglages des marqueurs)."""
        c = QTextCursor(self.document())
        c.setPosition(d.position())
        c.setPosition(f.position(), QTextCursor.MoveMode.KeepAnchor)
        return c

    def _recopier(self, i):
        """Recopie le texte du champ i dans les autres occurrences du même numéro."""
        num, d, f = self._champs[i]
        c = self._plage(d, f)
        texte = c.selectedText()
        self._en_recopie = True
        c.joinPreviousEditBlock()  # même étape d'annulation que la frappe
        for n, d2, f2 in self._champs:
            if n == num and d2 is not d:
                autre = self._plage(d2, f2)
                if autre.selectedText() != texte:
                    autre.insertText(texte)
        c.endEditBlock()
        self._en_recopie = False

    def _recopie_directe(self):
        if self._champs and not self._en_recopie and self._dans_session():
            self._recopier(self._champ)

    def _aller_champ(self, rang):
        """rang = position dans la liste des champs à remplir (0 = premier)."""
        premiers = self._premiers()
        if 0 <= self._champ < len(self._champs):
            self._recopier(self._champ)
        if rang >= len(premiers):
            self._fin_session()
            return
        self._rang = max(0, rang)
        self._champ = premiers[self._rang]
        num, d, f = self._champs[self._champ]
        self.setTextCursor(self._plage(d, f))
        if num == 0:  # position finale atteinte
            self._fin_session()
        self._surligner_ligne()

    def _fin_session(self):
        if 0 <= self._champ < len(self._champs):
            self._recopier(self._champ)
        self._champs, self._champ = [], -1
        self._surligner_ligne()

    def _fichiers(self) -> dict:
        """Tous les fichiers du projet, ce fichier-ci avec son texte en cours d'édition."""
        f = {k: v for k, v in self.fichiers_fn().items() if k != str(self.chemin)}
        f[str(self.chemin)] = self.toPlainText()
        return f

    def sources_fn(self) -> list[str]:
        return [v for k, v in self.fichiers_fn().items() if k != str(self.chemin)]

    def maj_symboles(self):
        fichiers = self._fichiers()
        self._index = compl.indexer(fichiers)
        self.coloration.definir_symboles(compl.couleurs_symboles(list(fichiers.values())))

    # --- aide aux paramètres (dans les parenthèses d'un appel) ---------------
    def _appel_en_cours(self):
        """(objet, fonction, n° du paramètre) de l'appel où se trouve le curseur, ou None."""
        c = self.textCursor()
        bloc = c.block()
        texte = bloc.text()[: c.positionInBlock()]
        for _ in range(6):  # appel écrit sur plusieurs lignes
            bloc = bloc.previous()
            if not bloc.isValid():
                break
            texte = bloc.text() + "\n" + texte
        texte = re.sub(r'"(?:\\.|[^"\\])*"', '""', texte)  # les chaînes ne comptent pas
        prof, virgules = 0, 0
        for i in range(len(texte) - 1, -1, -1):
            ch = texte[i]
            if ch in ")]}":
                prof += 1
            elif ch in "[{":
                if prof == 0:
                    return None
                prof -= 1
            elif ch == "(":
                if prof == 0:
                    m = re.search(r"(?:(\w+)\s*\.\s*)?(\w+)\s*$", texte[:i])
                    if not m or m.group(2) in ("if", "while", "for", "switch", "return", "sizeof"):
                        return None
                    return m.group(1) or "", m.group(2), virgules
                prof -= 1
            elif ch == "," and prof == 0:
                virgules += 1
            elif ch == ";" and prof == 0:
                return None
        return None

    def _bulle(self, params: list[str] = ()) -> Bulle:
        symboles = {nom: GENRES.get(i.genre, ("", None))[1] for nom, i in self._index.items()}
        for p in params:  # noms des paramètres colorés comme des variables
            m = re.search(r"([A-Za-z_]\w*)\s*(?:=.*)?$", p)
            if m and m.group(1) not in symboles:
                symboles[m.group(1)] = "variable"
        f = self.font()
        return Bulle(self.theme, f.family(), max(8.5, f.pointSizeF() - 0.5), symboles)

    @staticmethod
    def _positions(libelle: str, params: list[str]) -> list[tuple[int, int]]:
        pos, i = [], libelle.find("(") + 1
        for p in params:
            d = libelle.find(p, i)
            if d < 0:
                return []
            pos.append((d, d + len(p)))
            i = d + len(p)
        return pos

    def _aide_parametres(self):
        appel = self._appel_en_cours()
        sig = compl.signature(appel[1], appel[0], self._index) if appel else None
        if not sig:
            self.infobulle.hide()
            return
        libelle, params, doc = sig
        n = appel[2]
        t = self.theme
        b = self._bulle(params)
        positions = self._positions(libelle, params)
        actif = positions[n] if 0 <= n < len(positions) else None
        info = self._index.get(appel[1]) if not appel[0] else None
        genre = "méthode" if appel[0] else "fonction" if info else "fonction Arduino"
        lieu = f"paramètre {n + 1} / {len(params)}" if 0 <= n < len(params) else ""
        html_ = b.etiquette(genre, t["fonction"] if info else t["arduino"], lieu) + b.bloc(libelle, t["accent"], actif)
        aides = compl.ARDUINO_DOC.get(appel[1], ("", {}))[1]
        lignes = []
        for i, p in enumerate(params):
            nom_p = p.split()[-1] if p.split() else p
            aide = aides.get(p) or aides.get(nom_p)
            if aide or i == n:
                lignes.append(b.parametre(p if p in aides else nom_p, aide or "", i == n))
        html_ += b.parametres(lignes)
        if params and n >= len(params):
            html_ += (f"<div style='margin-top:4px; color:{t['erreur']}; font-weight:600'>"
                      f"Trop de paramètres : {len(params)} attendu(s)</div>")
        elif not params and n > 0:
            html_ += f"<div style='margin-top:4px; color:{t['erreur']}; font-weight:600'>Aucun paramètre attendu</div>"
        if doc:
            html_ += f"<div style='margin-top:5px'>{b.texte(doc, 'texte2')}</div>"
        r = self.cursorRect()
        self.infobulle.montrer(html_, r.left(), r.top(), au_dessus=True)

    # --- fiche au survol, Ctrl+clic ----------------------------------------
    def _mot_a(self, pos):
        c = self.cursorForPosition(pos)
        c.select(QTextCursor.SelectionType.WordUnderCursor)
        mot = c.selectedText()
        if not re.fullmatch(r"[A-Za-z_]\w*", mot or ""):
            return None, ""
        avant = c.block().text()[: c.selectionStart() - c.block().position()]
        m = re.search(r"(\w+)\s*\.\s*$", avant)
        return mot, (m.group(1) if m else "")

    def _fiche(self, mot, objet) -> str | None:
        t = self.theme
        info = self._index.get(mot) if not objet else None
        if info:
            genre, cle = GENRES.get(info.genre, ("symbole", "texte"))
            fichier = info.chemin.replace("\\", "/").rsplit("/", 1)[-1]
            b = self._bulle(compl._params(info.detail) if info.genre == "fn" else ())
            html_ = b.etiquette(genre, t[cle], f"{fichier}, ligne {info.ligne}") + b.bloc(info.detail, t[cle])
            if info.doc:
                html_ += f"<div style='margin-top:5px'>{b.texte(info.doc)}</div>"
            return html_ + b.pied("Ctrl+clic : aller à la définition")
        if objet in compl.MEMBRES and mot in compl.MEMBRES[objet]:
            sig = f"{objet}.{compl.MEMBRES[objet][mot]}"
            b = self._bulle(compl._params(sig))
            html_ = b.etiquette("méthode", t["fonction"], objet) + b.bloc(sig, t["fonction"])
            if mot in compl.MEMBRES_DOC:
                html_ += f"<div style='margin-top:5px'>{b.texte(compl.MEMBRES_DOC[mot])}</div>"
            return html_
        if mot in compl.ARDUINO_API:
            desc, params = compl.ARDUINO_DOC.get(mot, ("", {}))
            b = self._bulle(compl._params(compl.ARDUINO_API[mot]))
            html_ = b.etiquette("fonction Arduino", t["arduino"]) + b.bloc(compl.ARDUINO_API[mot], t["arduino"])
            if desc:
                html_ += f"<div style='margin-top:5px'>{b.texte(desc)}</div>"
            html_ += b.parametres([b.parametre(p, d) for p, d in params.items()])
            return html_
        if mot in compl.CONST_DOC:
            b = self._bulle()
            return (b.etiquette("constante Arduino", t["constante"]) + b.bloc(mot, t["constante"])
                    + f"<div style='margin-top:5px'>{b.texte(compl.CONST_DOC[mot])}</div>")
        return None

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self._pos_souris = e.position().toPoint()
        if self.survol.isVisible():
            mot, _ = self._mot_a(self._pos_souris)
            if mot != getattr(self, "_mot_survol", None):
                self.survol.hide()
        self.minuteur_survol.start()

    def _fiche_survol(self):
        if self._pos_souris is None or not self.viewport().underMouse():
            return
        mot, objet = self._mot_a(self._pos_souris)
        fiche = self._fiche(mot, objet) if mot else None
        if not fiche:
            self.survol.hide()
            return
        self._mot_survol = mot
        self.survol.montrer(fiche, self._pos_souris.x() + 8, self._pos_souris.y() + 14)

    def leaveEvent(self, e):
        self.minuteur_survol.stop()
        self.survol.hide()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        self.survol.hide()
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier and e.button() == Qt.MouseButton.LeftButton:
            mot, objet = self._mot_a(e.position().toPoint())
            info = self._index.get(mot) if mot and not objet else None
            if info:
                if info.chemin == str(self.chemin):
                    self.aller_ligne(info.ligne)
                else:
                    self.aller_definition.emit(info.chemin, info.ligne)
                return
        super().mousePressEvent(e)

    def wheelEvent(self, e):
        self.survol.hide()
        self.infobulle.hide()
        super().wheelEvent(e)

    # --- complétion ---------------------------------------------------------
    def _completer(self, force=False):
        c = self.textCursor()
        avant = c.block().text()[: c.positionInBlock()]
        popup = self.completer.popup()
        if not force and (self._champs or self._dans_commentaire_ou_chaine(avant)):
            popup.hide()
            return
        m_membre = re.search(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)?$", avant)
        if m_membre and m_membre.group(1) in compl.MEMBRES:
            if not popup.isVisible() or self._mode != m_membre.group(1):
                compl.remplir(self.completer, compl.membres(m_membre.group(1)))
                self._mode = m_membre.group(1)
            prefixe = m_membre.group(2) or ""
        else:
            m = re.search(r"[A-Za-z_]\w*$", avant)
            prefixe = m.group(0) if m else ""
            if len(prefixe) < (1 if force else 2) and not force:
                popup.hide()
                return
            if not popup.isVisible() or self._mode != "general":
                compl.remplir(self.completer, compl.suggestions([self.toPlainText(), *self.sources_fn()],
                                                                self.raccourcis_fn()))
                self._mode = "general"
        self.completer.setCompletionPrefix(prefixe)
        modele = self.completer.completionModel()
        if modele.rowCount() == 0 or (modele.rowCount() == 1 and modele.index(0, 0).data() == prefixe and not force):
            popup.hide()
            return
        popup.setCurrentIndex(modele.index(0, 0))
        rect = self.cursorRect()
        rect.translate(self.viewportMargins().left(), 4)
        rect.setWidth(min(520, max(360, self.viewport().width() // 2)))
        self.completer.complete(rect)

    @staticmethod
    def _dans_commentaire_ou_chaine(avant: str) -> bool:
        sans_chaines = re.sub(r'"(?:\\.|[^"\\])*"', "", avant)
        return "//" in sans_chaines or sans_chaines.count('"') % 2 == 1

    def _completion_choisie(self, index):
        genre = index.data(compl.R_GENRE)
        nom = index.data(Qt.ItemDataRole.DisplayRole)
        insertion = index.data(compl.R_INSERTION) or nom
        c = self.textCursor()
        c.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor,
                       len(self.completer.completionPrefix()))
        if genre == "raccourci":
            self.setTextCursor(c)
            code = self.raccourcis_fn().get(nom)
            if code:
                self.inserer_raccourci(code)
            return
        suivant = self.document().characterAt(c.position())
        if insertion.endswith("()") and suivant == "(":
            insertion = insertion[:-2]  # les parenthèses sont déjà là
        c.insertText(insertion)
        detail = index.data(compl.R_DETAIL) or ""
        params = re.search(r"\(([^)]*)\)", detail)
        if insertion.endswith("()") and params and params.group(1).strip():
            c.movePosition(QTextCursor.MoveOperation.Left)  # curseur entre les parenthèses
        self.setTextCursor(c)

    def remplacer_tout(self, texte: str):
        """Remplace le contenu en une seule étape annulable (Ctrl+Z)."""
        c = self.textCursor()
        c.beginEditBlock()
        c.select(QTextCursor.SelectionType.Document)
        c.insertText(texte)
        c.endEditBlock()

    def mettre_en_forme(self) -> int:
        """Réindente le fichier en une seule étape annulable (Ctrl+Z). Renvoie le nombre de lignes changées."""
        if self.isReadOnly():
            return 0
        doc = self.document()
        changees = 0
        c = QTextCursor(doc)
        c.beginEditBlock()
        for i, ind in enumerate(mise_en_forme.indentations(doc.toPlainText())):
            bloc = doc.findBlockByNumber(i)
            if ind is None or not bloc.isValid():
                continue
            texte = bloc.text()
            avant = len(texte) - len(texte.lstrip()) if texte.strip() else len(texte)
            if texte[:avant] == ind:
                continue
            c.setPosition(bloc.position())
            c.setPosition(bloc.position() + avant, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(ind)  # seulement les espaces du début de ligne
            changees += 1
        c.endEditBlock()
        return changees

    def aller_ligne(self, n: int):
        bloc = self.document().findBlockByNumber(max(0, n - 1))
        c = QTextCursor(bloc)
        self.setTextCursor(c)
        self.centerCursor()
        self.setFocus()
