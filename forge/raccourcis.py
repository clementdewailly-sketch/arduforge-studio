"""Panneau « Raccourcis » : chercher, prévisualiser et insérer des morceaux de code."""
import html

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QDialog, QStyle, QStyledItemDelegate, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QTextBrowser, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import snippets
from . import theme as themes
from .surlignage import bloc_html

R_INDEX = Qt.ItemDataRole.UserRole


def _deux_lignes(texte: str, fm: QFontMetrics, largeur: int) -> list[str]:
    """Coupe l'explication en 2 lignes maximum, la 2e terminée par « … » si besoin."""
    mots, lignes, ligne = texte.split(), [], ""
    for i, mot in enumerate(mots):
        essai = f"{ligne} {mot}".strip()
        if fm.horizontalAdvance(essai) <= largeur or not ligne:
            ligne = essai
            continue
        lignes.append(ligne)
        if len(lignes) == 1:
            reste = " ".join(mots[i:])
            lignes.append(fm.elidedText(reste, Qt.TextElideMode.ElideRight, largeur))
            return lignes
        ligne = mot
    return lignes + ([ligne] if ligne else [])


class DelegueRaccourci(QStyledItemDelegate):
    """Titre + déclencheur à droite, et le début de l'explication sur deux lignes."""

    def __init__(self, panneau):
        super().__init__(panneau)
        self.p = panneau

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 30 if index.data(R_INDEX) is None else 62)

    def paint(self, p: QPainter, opt, index):
        t = self.p.theme
        r = QRectF(opt.rect).adjusted(4, 2, -6, -2)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QFont(opt.font)
        i = index.data(R_INDEX)
        if i is None:  # titre de catégorie
            f = QFont(base)
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(t["texte3"]))
            p.drawText(r.adjusted(8, 8, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       index.data(Qt.ItemDataRole.DisplayRole))
            p.restore()
            return
        rac = self.p.liste[i]
        selec = bool(opt.state & QStyle.StateFlag.State_Selected)
        survol = self.p.survol.niveau(index)
        if selec or survol:
            fond = QColor(t["accent"])
            fond.setAlphaF(0.16)
            voile = QColor(t["surface2"])
            voile.setAlphaF(survol)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fond if selec else voile)
            p.drawRoundedRect(r, 8, 8)
            if selec:
                p.setBrush(QColor(t["accent"]))
                p.drawRoundedRect(QRectF(r.left(), r.top() + 10, 3, r.height() - 20), 1.5, 1.5)

        # déclencheur (pastille à droite)
        fd = QFont(self.p.police or "monospace")
        fd.setPixelSize(11)
        fd.setBold(True)
        p.setFont(fd)
        larg = p.fontMetrics().horizontalAdvance(rac["declencheur"]) + 14
        pastille = QRectF(r.right() - larg - 6, r.top() + 7, larg, 18)
        couleur = QColor(t["accent"])
        fond = QColor(couleur)
        fond.setAlphaF(0.16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fond)
        p.drawRoundedRect(pastille, 5, 5)
        p.setPen(couleur)
        p.drawText(pastille, Qt.AlignmentFlag.AlignCenter, rac["declencheur"])

        # titre
        x = r.left() + 12
        ft = QFont(base)
        ft.setBold(True)
        p.setFont(ft)
        p.setPen(QColor(t["texte"]))
        zone = QRectF(x, r.top() + 6, pastille.left() - x - 8, 20)
        p.drawText(zone, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(rac["titre"], Qt.TextElideMode.ElideRight, int(zone.width())))

        # explication (2 lignes)
        fx = QFont(base)
        fx.setPixelSize(11)
        p.setFont(fx)
        p.setPen(QColor(t["texte2"]))
        largeur = int(r.right() - x - 8)
        for n, ligne in enumerate(_deux_lignes(rac["description"] or "—", p.fontMetrics(), largeur)):
            p.drawText(QRectF(x, r.top() + 27 + n * 15, largeur, 15),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, ligne)
        p.restore()


class DialogueRaccourci(QDialog):
    def __init__(self, r: dict | None, parent=None):
        super().__init__(parent)
        r = r or {}
        self.setWindowTitle("Modifier le raccourci" if r.get("perso") else "Nouveau raccourci")
        self.resultat = None
        self.titre = QLineEdit(r.get("titre", ""))
        self.decl = QLineEdit(r.get("declencheur", ""), placeholderText="ex : moteur")
        self.cat = QLineEdit(r.get("categorie", "Mes raccourcis"))
        self.desc = QLineEdit(r.get("description", ""))
        self.code = QPlainTextEdit(r.get("code", ""))
        self.code.setMinimumSize(520, 220)
        aide = QLabel("<b>${1:nom}</b> = champ à remplir (Tab passe au suivant) · le même numéro répété est "
                      "recopié partout · <b>$0</b> = position finale du curseur", objectName="discret",
                      wordWrap=True)
        self.erreur = QLabel(styleSheet="color:#ef4444")
        f = QFormLayout(self)
        f.addRow("Nom :", self.titre)
        f.addRow("Déclencheur :", self.decl)
        f.addRow("Catégorie :", self.cat)
        f.addRow("Description :", self.desc)
        f.addRow("Code :", self.code)
        f.addRow("", aide)
        f.addRow(self.erreur)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.accepted.connect(self._ok)
        b.rejected.connect(self.reject)
        f.addRow(b)

    def _ok(self):
        try:
            self.resultat = snippets.valider({"titre": self.titre.text(), "declencheur": self.decl.text(),
                                              "categorie": self.cat.text(), "description": self.desc.text(),
                                              "code": self.code.toPlainText()})
        except ValueError as e:
            self.erreur.setText(str(e))
            return
        self.accept()


class PanneauRaccourcis(QWidget):
    inserer = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme = themes.get(themes.DEFAUT)
        self.police = ""
        self.perso = snippets.charger_perso()
        self.liste: list[dict] = []

        self.recherche = QLineEdit(placeholderText="Rechercher : boucle, bouton, if, millis…", clearButtonEnabled=True)
        self.recherche.textChanged.connect(self.remplir)
        self.recherche.returnPressed.connect(self._inserer_selection)
        self.arbre = QTreeWidget(headerHidden=True, columnCount=1, rootIsDecorated=False, indentation=0,
                                 objectName="explorateur")
        self.arbre.setItemDelegate(DelegueRaccourci(self))
        from .animations import SurvolListe
        self.survol = SurvolListe(self.arbre)
        self.arbre.currentItemChanged.connect(lambda *_: self._apercu())
        self.arbre.itemDoubleClicked.connect(lambda *_: self._inserer_selection())
        self.vue = QTextBrowser()
        self.vue.setMinimumHeight(150)

        self.b_inserer = QPushButton("Insérer")
        self.b_inserer.setDefault(True)
        self.b_inserer.clicked.connect(self._inserer_selection)
        b_nouveau = QPushButton("＋")
        b_nouveau.setToolTip("Nouveau raccourci")
        b_nouveau.clicked.connect(lambda: self._editer(None))
        self.b_modifier = QPushButton("Modifier")
        self.b_modifier.clicked.connect(lambda: self._editer(self._courant()))
        self.b_suppr = QPushButton("Supprimer")
        self.b_suppr.clicked.connect(self._supprimer)
        boutons = QHBoxLayout()
        for b in (self.b_inserer, b_nouveau, self.b_modifier, self.b_suppr):
            boutons.addWidget(b)
        astuce = QLabel("Astuce : tape un déclencheur dans le code (ex : <b>for</b>, <b>if</b>) puis <b>Tab</b>. "
                        "Tab passe au champ suivant, Échap termine.", objectName="discret", wordWrap=True)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 8)
        v.addWidget(self.recherche)
        v.addWidget(self.arbre, 3)
        v.addWidget(self.vue, 2)
        v.addLayout(boutons)
        v.addWidget(astuce)
        self.remplir()

    # --- données -----------------------------------------------------------
    def par_declencheur(self) -> dict:
        return {r["declencheur"]: r["code"] for r in reversed(snippets.tous(self.perso))}

    def remplir(self):
        filtre = self.recherche.text().strip().lower()
        self.liste = snippets.tous(self.perso)
        self.arbre.clear()
        groupes: dict[str, QTreeWidgetItem] = {}
        premier = None
        for i, r in enumerate(self.liste):
            texte = f"{r['titre']} {r['declencheur']} {r['categorie']} {r['description']}".lower()
            if filtre and not all(mot in texte for mot in filtre.split()):
                continue
            g = groupes.get(r["categorie"])
            if g is None:
                g = groupes[r["categorie"]] = QTreeWidgetItem(self.arbre, [r["categorie"].upper()])
                g.setFlags(Qt.ItemFlag.ItemIsEnabled)
                g.setExpanded(True)
            it = QTreeWidgetItem(g, [r["titre"]])
            it.setData(0, R_INDEX, i)
            it.setToolTip(0, r["description"])
            premier = premier or it
        if premier:
            self.arbre.setCurrentItem(premier)
        self._apercu()

    def _courant(self) -> dict | None:
        it = self.arbre.currentItem()
        i = it.data(0, R_INDEX) if it else None
        return self.liste[i] if i is not None else None

    # --- affichage ---------------------------------------------------------
    def definir_theme(self, t, police=""):
        self.theme = t
        self.police = police or self.police
        self.vue.setStyleSheet(f"QTextBrowser {{ background:{t['editeur']}; border:1px solid {t['bordure']};"
                               f" border-radius:8px; }}")
        self.remplir()

    def _apercu(self):
        r, t = self._courant(), self.theme
        self.b_inserer.setEnabled(r is not None)
        self.b_modifier.setEnabled(r is not None)
        self.b_suppr.setEnabled(bool(r and r.get("perso")))
        if not r:
            self.vue.setHtml(f"<p style='color:{t['texte2']}'>Aucun raccourci trouvé.</p>")
            return
        police = self.police or "monospace"
        self.vue.setHtml(
            f"<div style='color:{t['texte']}'><b>{html.escape(r['titre'])}</b>"
            f"&nbsp;&nbsp;<span style='color:{t['accent']}'>{html.escape(r['declencheur'])} ⇥</span>"
            f"<p style='color:{t['texte2']};margin-top:4px'>{html.escape(r['description']).replace(chr(10), '<br>')}</p>"
            f"<span style=\"font-family:'{police}';font-size:12px\">{bloc_html(snippets.apercu(r['code']), t)}</span></div>")

    # --- actions -----------------------------------------------------------
    def _inserer_selection(self):
        r = self._courant()
        if r:
            self.inserer.emit(r["code"])

    def focus_recherche(self):
        self.recherche.setFocus()
        self.recherche.selectAll()

    def _editer(self, r):
        d = DialogueRaccourci(r, self)
        if not d.exec():
            return
        nouveau = d.resultat
        # remplace l'ancien perso (même déclencheur d'origine) ou ajoute
        ancien = r["declencheur"] if r and r.get("perso") else None
        self.perso = [p for p in self.perso if p["declencheur"] not in (ancien, nouveau["declencheur"])]
        self.perso.insert(0, nouveau)
        snippets.sauver_perso(self.perso)
        self.recherche.clear()
        self.remplir()
        self._selectionner(nouveau["declencheur"])

    def _supprimer(self):
        r = self._courant()
        if not r or not r.get("perso"):
            return
        if QMessageBox.question(self, "Supprimer", f"Supprimer le raccourci « {r['titre']} » ?") \
                == QMessageBox.StandardButton.Yes:
            self.perso = [p for p in self.perso if p["declencheur"] != r["declencheur"]]
            snippets.sauver_perso(self.perso)
            self.remplir()

    def _selectionner(self, declencheur):
        for i in range(self.arbre.topLevelItemCount()):
            g = self.arbre.topLevelItem(i)
            for j in range(g.childCount()):
                if self.liste[g.child(j).data(0, R_INDEX)]["declencheur"] == declencheur:
                    self.arbre.setCurrentItem(g.child(j))
                    return
