"""Éditeur C++ : numéros de ligne, coloration syntaxique, indentation automatique."""
import re
from pathlib import Path

from PySide6.QtCore import QModelIndex, QRect, QTimer, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QPainter, QSyntaxHighlighter,
                           QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import QMessageBox, QPlainTextEdit, QTextEdit, QWidget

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


class EditeurCode(QPlainTextEdit):
    modifie = Signal(bool)
    demande = Signal(str, str)  # consigne, extrait de code -> assistant

    def __init__(self, chemin: Path, theme="minuit", taille=11, famille="", parent=None):
        super().__init__(parent)
        self.chemin = Path(chemin)
        self.theme = themes.get(theme)
        self.zone = _ZoneNumeros(self)
        police = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        if not famille and "Consolas" in QFontDatabase.families():
            famille = "Consolas"  # police de code de Windows (celle de VS Code)
        if famille:
            police.setFamily(famille)
        police.setPointSize(taille)
        self.setFont(police)
        self.document().setDocumentMargin(8)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 2)
        self.coloration = ColorationCpp(self.document(), self.theme)
        self.raccourcis_fn = lambda: {}  # {déclencheur: code}, fourni par la fenêtre
        self.sources_fn = lambda: []  # textes des autres fichiers du projet, fourni par la fenêtre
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
        self.minuteur_symboles = QTimer(self, singleShot=True, interval=700, timeout=self.maj_symboles)
        self.textChanged.connect(self.minuteur_symboles.start)
        self.minuteur_symboles.start()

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

    def enregistrer(self) -> bool:
        try:
            tmp = self.chemin.with_name(self.chemin.name + ".tmp")
            tmp.write_text(self.toPlainText(), encoding="utf-8", newline="\n")
            tmp.replace(self.chemin)  # écriture atomique : pas de fichier à moitié écrit
        except OSError as e:
            QMessageBox.critical(self, "Erreur", f"Impossible d'enregistrer {self.chemin.name} :\n{e}")
            return False
        self.document().setModified(False)
        return True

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

    def changer_police(self, taille, famille=""):
        f = self.font()
        if famille:
            f.setFamily(famille)
        f.setPointSize(taille)
        self.setFont(f)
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
        while bloc.isValid() and haut <= event.rect().bottom():
            if bloc.isVisible() and bas >= event.rect().top():
                p.setPen(QColor(self.theme["texte"] if num == courant else self.theme["num"]))
                p.drawText(0, haut, self.zone.width() - 14, self.fontMetrics().height(),
                           Qt.AlignmentFlag.AlignRight, str(num + 1))
            bloc = bloc.next()
            haut = bas
            bas = haut + round(self.blockBoundingRect(bloc).height())
            num += 1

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
        self.setExtraSelections(selections)

    # --- saisie -----------------------------------------------------------
    def keyPressEvent(self, e):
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
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            ligne = c.block().text()[: c.positionInBlock()]
            indent = re.match(r"\s*", ligne).group(0)
            if ligne.rstrip().endswith("{"):
                indent += "  "
            super().keyPressEvent(e)
            self.textCursor().insertText(indent)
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

    def maj_symboles(self):
        self.coloration.definir_symboles(compl.couleurs_symboles([*self.sources_fn(), self.toPlainText()]))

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

    def aller_ligne(self, n: int):
        bloc = self.document().findBlockByNumber(max(0, n - 1))
        c = QTextCursor(bloc)
        self.setTextCursor(c)
        self.centerCursor()
        self.setFocus()
