"""Rechercher / remplacer dans le fichier ouvert ou dans tout le projet."""
import html
import re
from pathlib import Path

from PySide6.QtCore import QSize, QTimer, Qt, Signal
from PySide6.QtGui import QAbstractTextDocumentLayout, QColor, QPalette, QTextDocument
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

ROLE_POS = Qt.ItemDataRole.UserRole  # (chemin, ligne, colonne, longueur)
MAX_RESULTATS = 2000


def motif(texte: str, casse: bool, mot: bool, regex: bool) -> re.Pattern | None:
    if not texte:
        return None
    source = texte if regex else re.escape(texte)
    if mot:
        source = rf"\b(?:{source})\b"
    try:
        return re.compile(source, 0 if casse else re.IGNORECASE)
    except re.error:
        return None


def chercher(fichiers: dict[str, str], m: re.Pattern) -> dict[str, list[tuple[int, int, int, str]]]:
    """{chemin: [(ligne, colonne, longueur, texte de la ligne)]} ; s'arrête à MAX_RESULTATS."""
    res, total = {}, 0
    for chemin, texte in fichiers.items():
        for n, ligne in enumerate(texte.split("\n"), 1):
            for t in m.finditer(ligne):
                if t.end() == t.start():
                    continue
                res.setdefault(chemin, []).append((n, t.start(), t.end() - t.start(), ligne))
                total += 1
                if total >= MAX_RESULTATS:
                    return res
    return res


def remplacer(texte: str, m: re.Pattern, par: str, regex: bool) -> tuple[str, int]:
    if regex:
        try:
            return m.subn(par, texte)
        except (re.error, IndexError):  # \1 sans groupe, etc.
            return texte, 0
    return m.subn(lambda _: par, texte)


class _DelegueHtml(QStyledItemDelegate):
    """Lignes de résultats en texte riche (correspondance surlignée)."""

    def paint(self, p, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        doc = QTextDocument()
        doc.setDefaultFont(opt.font)
        doc.setDocumentMargin(1)
        doc.setHtml(opt.text)
        opt.text = ""
        opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, p, opt.widget)
        zone = opt.widget.style().subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget)
        p.save()
        p.translate(zone.left(), zone.top() + (zone.height() - doc.size().height()) / 2)
        ctx = QAbstractTextDocumentLayout.PaintContext()
        ctx.palette.setColor(QPalette.ColorRole.Text, opt.palette.color(QPalette.ColorRole.Text))
        doc.documentLayout().draw(p, ctx)
        p.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width(), max(s.height(), option.fontMetrics.height() + 6))


class PanneauRecherche(QWidget):
    aller = Signal(str, int, int, int)          # chemin, ligne, colonne, longueur
    remplacer_fichiers = Signal(dict)           # {chemin: nouveau texte}

    def __init__(self, fichiers_fn, courant_fn, theme_fn, racine_fn, parent=None):
        super().__init__(parent)
        self.fichiers_fn, self.courant_fn, self.theme_fn, self.racine_fn = fichiers_fn, courant_fn, theme_fn, racine_fn
        self.texte = QLineEdit(placeholderText="Rechercher…", clearButtonEnabled=True)
        self.par = QLineEdit(placeholderText="Remplacer par…")
        self.options = {}
        for cle, lib, aide in (("casse", "Aa", "Respecter les majuscules"), ("mot", "ab", "Mot entier"),
                               ("regex", ".*", "Expression régulière")):
            b = QToolButton(text=lib, checkable=True, toolTip=aide)
            b.toggled.connect(lambda _: self.lancer())
            self.options[cle] = b
        self.portee = QComboBox()
        self.portee.addItems(["Tout le projet", "Fichier ouvert"])
        self.portee.currentIndexChanged.connect(lambda _: self.lancer())
        self.b_remplacer = QPushButton("Remplacer tout")
        self.b_remplacer.clicked.connect(self._remplacer_tout)
        self.bilan = QLabel()
        self.bilan.setObjectName("discret")
        self.arbre = QTreeWidget(headerHidden=True, uniformRowHeights=True)
        self.arbre.setItemDelegate(_DelegueHtml(self.arbre))
        self.arbre.itemActivated.connect(self._activer)
        self.arbre.itemClicked.connect(self._activer)

        self.minuteur = QTimer(self, singleShot=True, interval=220, timeout=self.lancer)
        self.texte.textChanged.connect(lambda _: self.minuteur.start())
        self.texte.returnPressed.connect(self._suivant)

        h1 = QHBoxLayout()
        h1.addWidget(self.texte, 1)
        for b in self.options.values():
            h1.addWidget(b)
        h1.addWidget(self.portee)
        h2 = QHBoxLayout()
        h2.addWidget(self.par, 1)
        h2.addWidget(self.b_remplacer)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 6, 6, 6)
        v.addLayout(h1)
        v.addLayout(h2)
        v.addWidget(self.bilan)
        v.addWidget(self.arbre, 1)
        self.resultats: dict = {}

    # ------------------------------------------------------------------
    def preparer(self, texte: str = "", fichier_seul: bool = False):
        self.portee.blockSignals(True)
        self.portee.setCurrentIndex(1 if fichier_seul else 0)
        self.portee.blockSignals(False)
        if texte and "\n" not in texte and " " not in texte:
            self.texte.setText(texte)
        self.texte.setFocus()
        self.texte.selectAll()
        self.lancer()

    def _motif(self):
        o = {k: b.isChecked() for k, b in self.options.items()}
        return motif(self.texte.text(), o["casse"], o["mot"], o["regex"])

    def _fichiers(self) -> dict[str, str]:
        tout = self.fichiers_fn()
        if self.portee.currentIndex() == 1:
            courant = self.courant_fn()
            return {k: v for k, v in tout.items() if courant and Path(k) == Path(courant)}
        return tout

    def lancer(self):
        self.arbre.clear()
        m = self._motif()
        self.resultats = chercher(self._fichiers(), m) if m else {}
        if not self.texte.text():
            self.bilan.setText("")
            return
        if m is None:
            self.bilan.setText("Expression régulière invalide.")
            return
        t = self.theme_fn()
        a, b = QColor(t["accent"]), QColor(t["surface"])
        fond = QColor(*(round(x * 0.35 + y * 0.65) for x, y in ((a.red(), b.red()), (a.green(), b.green()),
                                                                (a.blue(), b.blue()))))
        total = sum(len(v) for v in self.resultats.values())
        racine = self._racine()
        for chemin, lignes in self.resultats.items():
            nom = str(Path(chemin).relative_to(racine)) if racine and Path(chemin).is_relative_to(racine) else Path(chemin).name
            haut = QTreeWidgetItem([f"<b>{html.escape(nom)}</b>&nbsp;&nbsp;<span style='color:{t['texte3']}'>"
                                    f"{len(lignes)}</span>"])
            self.arbre.addTopLevelItem(haut)
            for n, col, lg, ligne in lignes:
                debut = max(0, col - 40)  # un peu de contexte avant la correspondance
                avant = html.escape(ligne[debut:col].lstrip())
                coeur = html.escape(ligne[col:col + lg])
                apres = html.escape(ligne[col + lg:col + lg + 80])
                it = QTreeWidgetItem([
                    f"<span style='color:{t['texte3']}'>{n}</span>&nbsp;&nbsp;{'…' if debut else ''}{avant}"
                    f"<span style='background-color:{fond.name()}; font-weight:700'>"
                    f"{coeur}</span>{apres}"])
                it.setData(0, ROLE_POS, (chemin, n, col, lg))
                haut.addChild(it)
            haut.setExpanded(True)
        plus = " (affichage limité)" if total >= MAX_RESULTATS else ""
        self.bilan.setText(f"{total} résultat(s) dans {len(self.resultats)} fichier(s){plus}" if total
                           else "Aucun résultat.")

    def _racine(self):
        return self.racine_fn()

    def _activer(self, it, _col=0):
        pos = it.data(0, ROLE_POS)
        if pos:
            self.aller.emit(*pos)

    def _suivant(self):
        """Entrée : va au résultat suivant."""
        self.minuteur.stop()
        if not self.resultats:
            self.lancer()
        items = []
        for i in range(self.arbre.topLevelItemCount()):
            h = self.arbre.topLevelItem(i)
            items += [h.child(j) for j in range(h.childCount())]
        if not items:
            return
        cour = self.arbre.currentItem()
        i = (items.index(cour) + 1) % len(items) if cour in items else 0
        self.arbre.setCurrentItem(items[i])
        self._activer(items[i])
        self.texte.setFocus()

    def _remplacer_tout(self):
        m = self._motif()
        if not m or not self.resultats:
            return
        regex = self.options["regex"].isChecked()
        fichiers = self._fichiers()
        nouveaux, total = {}, 0
        for chemin in self.resultats:
            texte, n = remplacer(fichiers[chemin], m, self.par.text(), regex)
            if n:
                nouveaux[chemin] = texte
                total += n
        if not nouveaux:
            return
        r = QMessageBox.question(self, "Remplacer tout",
                                 f"Remplacer {total} occurrence(s) dans {len(nouveaux)} fichier(s) ?\n\n"
                                 "Les fichiers sont ouverts et modifiés sans être enregistrés : Ctrl+Z dans chacun "
                                 "annule le remplacement.")
        if r == QMessageBox.StandardButton.Yes:
            self.remplacer_fichiers.emit(nouveaux)
            self.lancer()
