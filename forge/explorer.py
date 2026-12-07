"""Explorateur de projet (3 designs) et barre de contexte au-dessus du code.

Objectif : qu'on comprenne d'un coup d'œil à quoi sert chaque fichier.
"""
import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QStyle,
                               QStyledItemDelegate, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import theme as themes

DESIGNS = {
    "structure": ("Structuré", "Sections claires ; chaque module (.h, avec ou sans .cpp) est regroupé"),
    "cartes": ("Cartes", "Chaque fichier en carte avec son rôle, sa taille et sa date"),
    "arbre": ("Arborescence", "Arbre compact de tous les projets, comme un explorateur classique"),
}
BADGES = {".ino": ("INO", "badge_ino"), ".h": ("H", "badge_h"), ".hpp": ("HPP", "badge_h"),
          ".cpp": ("C++", "badge_cpp"), ".c": ("C", "badge_cpp")}
EXT_H, EXT_SRC = (".h", ".hpp"), (".cpp", ".c")

R_GENRE, R_CHEMIN, R_TITRE, R_SOUS, R_STATS = (Qt.ItemDataRole.UserRole + i for i in range(5))


# --------------------------------------------------------------------------
# Rôle de chaque fichier
# --------------------------------------------------------------------------
def fichier_associe(f: Path) -> Path | None:
    """Capteur.h <-> Capteur.cpp (même dossier)."""
    cibles = EXT_SRC if f.suffix in EXT_H else EXT_H if f.suffix in EXT_SRC else ()
    return next((f.with_suffix(e) for e in cibles if f.with_suffix(e).exists()), None)


def role(projet, f: Path) -> tuple[str, str]:
    """(rôle court, explication) d'un fichier du projet."""
    paire = fichier_associe(f)
    if f == projet.fichier_principal:
        return "Programme principal", "Point d'entrée : setup() une fois, puis loop() en boucle"
    if f.suffix == ".ino":
        return "Onglet du croquis", "Collé au programme principal au moment de compiler"
    if f.suffix in EXT_H:
        if paire:
            return "En-tête", f"Déclarations du module {f.stem} : ce que les autres fichiers peuvent utiliser"
        return ("Module en-tête seul", "Tout le module tient dans ce .h (fonctions inline, classes, constantes) : "
                "un #include suffit")
    return ("Implémentation", f"Code des fonctions déclarées dans {paire.name}"
            if paire else "Code source C/C++")


def stats(f: Path) -> str:
    try:
        lignes = f.read_bytes().count(b"\n") + 1
        m = datetime.datetime.fromtimestamp(f.stat().st_mtime)
    except OSError:
        return ""
    quand = f"aujourd'hui {m:%H:%M}" if m.date() == datetime.date.today() else f"le {m:%d/%m/%Y}"
    return f"{lignes} ligne{'s' if lignes > 1 else ''}  ·  modifié {quand}"


# --------------------------------------------------------------------------
# Badges (INO / H / C++)
# --------------------------------------------------------------------------
def dessiner_badge(p: QPainter, rect: QRectF, ext: str, t: dict):
    texte, cle = BADGES.get(ext, (ext.lstrip(".").upper()[:3], "texte2"))
    c = QColor(t[cle])
    fond = QColor(c)
    fond.setAlphaF(0.18)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fond)
    p.drawRoundedRect(rect, 5, 5)
    f = QFont(p.font())
    f.setPixelSize(max(8, int(rect.height() * 0.5)))
    f.setBold(True)
    p.setFont(f)
    p.setPen(c)
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, texte)
    p.restore()


def icone_badge(ext: str, t: dict) -> QIcon:
    pm = QPixmap(30, 18)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    dessiner_badge(p, QRectF(0, 0, 30, 18), ext, t)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------
# Dessin des lignes
# --------------------------------------------------------------------------
class Delegue(QStyledItemDelegate):
    HAUTEURS = {
        "structure": {"section": 32, "module": 34, "fichier": 46, "vide": 60},
        "cartes": {"section": 34, "fichier": 82, "vide": 60},
        "arbre": {"projet": 30, "dossier": 26, "fichier": 28, "vide": 60},
    }

    def __init__(self, explorateur):
        super().__init__(explorateur)
        self.ex = explorateur

    def sizeHint(self, option, index):
        h = self.HAUTEURS[self.ex.design].get(index.data(R_GENRE), 28)
        return QSize(option.rect.width(), h)

    def paint(self, p: QPainter, opt, index):
        t, genre = self.ex.theme, index.data(R_GENRE)
        r = QRectF(opt.rect).adjusted(4, 2, -6, -2)
        selec = bool(opt.state & QStyle.StateFlag.State_Selected)
        survol = self.ex.survol.niveau(index) if hasattr(self.ex, "survol") else float(
            bool(opt.state & QStyle.StateFlag.State_MouseOver))
        titre = index.data(R_TITRE) or ""
        sous = index.data(R_SOUS) or ""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QFont(opt.font)

        def ecrire(rect, texte, couleur, taille=None, gras=False, align=Qt.AlignmentFlag.AlignLeft):
            f = QFont(base)
            if taille:
                f.setPixelSize(taille)
            f.setBold(gras)
            p.setFont(f)
            p.setPen(QColor(couleur))
            txt = p.fontMetrics().elidedText(texte, Qt.TextElideMode.ElideRight, int(rect.width()))
            p.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter, txt)
            return p.fontMetrics().horizontalAdvance(txt)

        if genre == "section":
            ecrire(r.adjusted(8, 6, -8, 0), titre.upper(), t["texte3"], 11, True)
            ecrire(r.adjusted(8, 6, -8, 0), sous, t["texte3"], 11, align=Qt.AlignmentFlag.AlignRight)
        elif genre == "vide":
            ecrire(r.adjusted(10, 0, -10, 0), titre, t["texte2"])
        else:
            # fond : carte, sélection ou survol
            if self.ex.design == "cartes":
                p.setBrush(QColor(t["surface"]))
                p.setPen(QColor(t["accent"] if selec else t["bordure"]))
                p.drawRoundedRect(r.adjusted(4, 3, -2, -3), 10, 10)
                if survol and not selec:
                    voile = QColor(t["surface2"])
                    voile.setAlphaF(survol)
                    p.setBrush(voile)
                    p.drawRoundedRect(r.adjusted(4, 3, -2, -3), 10, 10)
            elif selec or survol:
                fond = QColor(t["accent"])
                fond.setAlphaF(0.16)
                voile = QColor(t["surface2"])
                voile.setAlphaF(survol)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fond if selec else voile)
                p.drawRoundedRect(r, 7, 7)
                if selec and genre == "fichier":
                    p.setBrush(QColor(t["accent"]))
                    p.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3, r.height() - 16), 1.5, 1.5)

            chemin = Path(index.data(R_CHEMIN) or ".")
            if genre == "fichier":
                cartes = self.ex.design == "cartes"
                x = r.left() + (18 if cartes else 10)
                haut = r.top() + (14 if cartes else 0)
                hb = 18 if cartes else 16
                ligne1 = QRectF(x, haut, r.width(), 22 if cartes else (r.height() / 2 + 6 if sous else r.height()))
                dessiner_badge(p, QRectF(x, ligne1.center().y() - hb / 2, 32 if cartes else 30, hb),
                               chemin.suffix, t)
                x += (32 if cartes else 30) + 9
                w = ecrire(QRectF(x, ligne1.top(), r.right() - x - 10, ligne1.height()), titre, t["texte"],
                           None, cartes)
                if str(chemin) in self.ex.modifies:  # point = non enregistré
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(t["accent"]))
                    p.drawEllipse(QRectF(x + w + 7, ligne1.center().y() - 3, 6, 6))
                if cartes:
                    ecrire(QRectF(r.left() + 18, haut + 24, r.width() - 34, 18), sous, t["texte2"], 12)
                    ecrire(QRectF(r.left() + 18, haut + 42, r.width() - 34, 16),
                           index.data(R_STATS) or "", t["texte3"], 11)
                elif sous:
                    ecrire(QRectF(x, r.center().y() + 1, r.right() - x - 10, r.height() / 2 - 4),
                           sous, t["texte2"], 11)
            elif genre == "module":
                x = r.left() + 10
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(t["badge_h"]))
                p.drawRoundedRect(QRectF(x, r.center().y() - 5, 10, 10), 3, 3)
                w = ecrire(QRectF(x + 18, r.top(), r.width() - 40, r.height()), titre, t["texte"], None, True)
                ecrire(QRectF(x + 18 + w + 10, r.top(), r.right() - x - w - 30, r.height()),
                       sous, t["texte3"], 11)
            elif genre == "projet":
                courant = index.data(R_SOUS) == "courant"
                ecrire(r.adjusted(6, 0, -6, 0), titre, t["accent"] if courant else t["texte"], None, True)
            elif genre == "dossier":
                ecrire(r.adjusted(6, 0, -6, 0), titre + "/", t["texte2"])
        p.restore()


# --------------------------------------------------------------------------
# Explorateur
# --------------------------------------------------------------------------
class Explorateur(QWidget):
    ouvrir = Signal(Path)
    changer_projet = Signal(Path)
    action = Signal(str, object)  # nouveau_projet | nouveau_module | nouveau_fichier | dossier | supprimer

    def __init__(self, parent=None):
        super().__init__(parent)
        self.design = "structure"
        self.theme = themes.get(themes.DEFAUT)
        self.modifies: set[str] = set()
        self.projets, self.projet = [], None

        # --- carte du projet ---------------------------------------------
        carte = QFrame(objectName="carteProjet")
        cv = QVBoxLayout(carte)
        cv.setContentsMargins(14, 10, 10, 10)
        cv.setSpacing(4)
        cv.addWidget(QLabel("PROJET", objectName="section"))
        self.cb_projet = QComboBox(objectName="selecteurProjet")
        self.cb_projet.activated.connect(self._projet_choisi)
        cv.addWidget(self.cb_projet)
        self.lbl_desc = QLabel(objectName="discret", wordWrap=True)
        cv.addWidget(self.lbl_desc)
        self.lbl_carte = QLabel(objectName="puce")
        self.lbl_carte.hide()
        h = QHBoxLayout()
        h.addWidget(self.lbl_carte)
        h.addStretch()
        cv.addLayout(h)
        boutons = QHBoxLayout()
        boutons.setSpacing(2)
        for texte, cle, aide in (("＋ Module", "nouveau_module", "Ajoute une paire .h (déclarations) + .cpp (code)"),
                                 ("＋ Fichier", "nouveau_fichier", "Ajoute un fichier seul (.h, .cpp, .ino…)"),
                                 ("Dossier", "dossier", "Ouvre le dossier du projet dans l'Explorateur")):
            b = QToolButton(text=texte, objectName="lien", toolTip=aide)
            b.clicked.connect(lambda _=False, c=cle: self.action.emit(c, None))
            boutons.addWidget(b)
        importer = QToolButton(text="Importer ▾", objectName="lien", toolTip="Ajouter un module venu d'ailleurs",
                               popupMode=QToolButton.ToolButtonPopupMode.InstantPopup)
        menu_imp = QMenu(importer)
        menu_imp.addAction("Depuis ma bibliothèque de modules…", lambda: self.action.emit("importer_biblio", None))
        menu_imp.addAction("Depuis des fichiers du PC (.h / .cpp)…",
                           lambda: self.action.emit("importer_fichiers", None))
        importer.setMenu(menu_imp)
        boutons.insertWidget(1, importer)
        boutons.addStretch()
        cv.addLayout(boutons)

        # --- liste des fichiers ------------------------------------------
        self.arbre = QTreeWidget(objectName="explorateur", headerHidden=True)
        self.arbre.setMouseTracking(True)
        self.arbre.setItemDelegate(Delegue(self))
        from .animations import SurvolListe
        self.survol = SurvolListe(self.arbre)
        self.arbre.setUniformRowHeights(False)
        self.arbre.itemClicked.connect(self._clic)
        self.arbre.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arbre.customContextMenuRequested.connect(self._menu)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 6, 6)
        v.setSpacing(8)
        v.addWidget(carte)
        v.addWidget(self.arbre, 1)

    # --- API ---------------------------------------------------------------
    def definir(self, projets, projet):
        self.projets, self.projet = projets, projet
        self.cb_projet.blockSignals(True)
        self.cb_projet.clear()
        for p in projets:
            self.cb_projet.addItem(p.nom, str(p.chemin))
        if projet and all(p.chemin != projet.chemin for p in projets):  # projet hors bibliothèque (session)
            self.cb_projet.insertItem(0, f"{projet.nom}  ·  session", str(projet.chemin))
        self.cb_projet.addItem("＋ Nouveau projet…", None)
        if projet:
            self.cb_projet.setCurrentIndex(self.cb_projet.findData(str(projet.chemin)))
        else:
            self.cb_projet.setCurrentIndex(-1)
            self.cb_projet.setPlaceholderText("Aucun projet")
        self.cb_projet.blockSignals(False)
        self.lbl_desc.setText(projet.meta.get("description", "") if projet else "")
        self.lbl_desc.setVisible(bool(self.lbl_desc.text()))
        self.rafraichir()

    def definir_design(self, design):
        self.design = design if design in DESIGNS else "structure"
        self.rafraichir()

    def definir_theme(self, t):
        self.theme = t
        self.arbre.viewport().update()

    def definir_modifies(self, chemins: set[str]):
        self.modifies = chemins
        self.arbre.viewport().update()

    def definir_carte(self, texte):
        self.lbl_carte.setText(texte)
        self.lbl_carte.setVisible(bool(texte))

    def selectionner(self, chemin: Path | None):
        cible = str(chemin) if chemin else None
        self.arbre.clearSelection()
        it = self._trouver(self.arbre.invisibleRootItem(), cible) if cible else None
        if it:
            it.setSelected(True)
            self.arbre.scrollToItem(it)

    def _trouver(self, racine, cible):
        for i in range(racine.childCount()):
            it = racine.child(i)
            if it.data(0, R_GENRE) == "fichier" and it.data(0, R_CHEMIN) == cible:
                return it
            trouve = self._trouver(it, cible)
            if trouve:
                return trouve
        return None

    # --- remplissage -------------------------------------------------------
    def _item(self, parent, genre, titre, sous="", chemin=None, stats_=""):
        it = QTreeWidgetItem(parent)
        for role_, val in ((R_GENRE, genre), (R_TITRE, titre), (R_SOUS, sous),
                           (R_CHEMIN, str(chemin) if chemin else None), (R_STATS, stats_)):
            it.setData(0, role_, val)
        if genre in ("section", "vide"):
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
        return it

    def _fichier(self, parent, f, avec_stats=False, titre=None):
        court, long_ = role(self.projet, f)
        rel = f.relative_to(self.projet.chemin).as_posix()
        if self.design == "cartes":
            sous = long_
        elif self.design == "structure":
            sous = court + ("  ·  src/" if rel.startswith("src/") else "")
        else:
            sous = ""  # arborescence : une ligne, le rôle est dans l'infobulle
        it = self._item(parent, "fichier", titre or f.name, sous, f, stats(f) if avec_stats else "")
        it.setToolTip(0, f"{rel}\n{court} — {long_}")
        return it

    def rafraichir(self):
        sel = next((i.data(0, R_CHEMIN) for i in self.arbre.selectedItems()), None)
        self.arbre.clear()
        racine = self.arbre.invisibleRootItem()
        arbre = self.design == "arbre"
        self.arbre.setRootIsDecorated(arbre)
        self.arbre.setIndentation(16 if arbre else 14)
        if arbre:
            self._remplir_arbre(racine)
        elif not self.projet:
            self._item(racine, "vide", "Choisis un projet ci-dessus, ou crée-en un.")
        else:
            fichiers = self.projet.fichiers()
            (self._remplir_cartes if self.design == "cartes" else self._remplir_structure)(racine, fichiers)
        self.arbre.expandAll() if not arbre else None
        if sel:
            self.selectionner(Path(sel))

    def _remplir_structure(self, racine, fichiers):
        inos = [f for f in fichiers if f.suffix == ".ino"]
        self._item(racine, "section", "Programme", str(len(inos)))
        for f in inos:
            self._fichier(racine, f)
        # un module = un .h, avec ou sans le .cpp du même nom
        modules, seuls = {}, []
        for f in fichiers:
            if f.suffix == ".ino":
                continue
            if f.suffix in EXT_H or fichier_associe(f):
                modules.setdefault(f.with_suffix(""), []).append(f)
            else:
                seuls.append(f)
        if modules:
            self._item(racine, "section", "Modules", str(len(modules)))
            for base, fs in modules.items():
                rel = base.relative_to(self.projet.chemin).as_posix()
                genre = "module" if len(fs) > 1 else "module .h seul"
                m = self._item(racine, "module", base.name,
                               f"{genre}  ·  src/" if rel.startswith("src/") else genre)
                m.setData(0, R_CHEMIN, str(next(f for f in fs if f.suffix in EXT_H)))
                for f in sorted(fs, key=lambda f: f.suffix not in EXT_H):
                    self._fichier(m, f)
        if seuls:
            self._item(racine, "section", "Autres fichiers", str(len(seuls)))
            for f in seuls:
                self._fichier(racine, f)

    def _remplir_cartes(self, racine, fichiers):
        groupes = [("Programme", [f for f in fichiers if f.suffix == ".ino"]),
                   ("En-têtes  .h", [f for f in fichiers if f.suffix in EXT_H]),
                   ("Sources  .cpp", [f for f in fichiers if f.suffix in EXT_SRC])]
        for titre, fs in groupes:
            if fs:
                self._item(racine, "section", titre, str(len(fs)))
                for f in fs:
                    self._fichier(racine, f, avec_stats=True)

    def _remplir_arbre(self, racine):
        if not self.projets:
            self._item(racine, "vide", "Aucun projet pour l'instant.")
        for p in self.projets:
            courant = self.projet is not None and p.chemin == self.projet.chemin
            it = self._item(racine, "projet", p.nom, "courant" if courant else "", p.chemin)
            dossiers = {}
            for f in p.fichiers() if courant else []:
                parent = it
                rel = f.relative_to(p.chemin)
                for i, part in enumerate(rel.parts[:-1]):
                    cle = rel.parts[: i + 1]
                    if cle not in dossiers:
                        dossiers[cle] = self._item(parent, "dossier", part)
                    parent = dossiers[cle]
                self._fichier(parent, f)
            it.setExpanded(courant)
            for d in dossiers.values():
                d.setExpanded(True)

    # --- interactions ------------------------------------------------------
    def _projet_choisi(self, i):
        chemin = self.cb_projet.itemData(i)
        if chemin is None:
            self.definir(self.projets, self.projet)  # remet la sélection
            self.action.emit("nouveau_projet", None)
        else:
            self.changer_projet.emit(Path(chemin))

    def _clic(self, item, _col):
        genre, chemin = item.data(0, R_GENRE), item.data(0, R_CHEMIN)
        if genre in ("fichier", "module") and chemin:
            self.ouvrir.emit(Path(chemin))
        elif genre == "projet":
            self.changer_projet.emit(Path(chemin))

    def _menu(self, pos: QPoint):
        item = self.arbre.itemAt(pos)
        menu = QMenu(self)
        if item and item.data(0, R_GENRE) == "fichier":
            f = Path(item.data(0, R_CHEMIN))
            menu.addAction("Ouvrir", lambda: self.ouvrir.emit(f))
            paire = fichier_associe(f)
            if paire:
                menu.addAction(f"Ouvrir {paire.name}", lambda: self.ouvrir.emit(paire))
            menu.addAction("Copier dans ma bibliothèque de modules…", lambda: self.action.emit("vers_biblio", f))
            menu.addSeparator()
            menu.addAction("Déplacer vers la corbeille du projet", lambda: self.action.emit("supprimer", f))
        else:
            menu.addAction("＋ Nouveau module (.h + .cpp)", lambda: self.action.emit("nouveau_module", None))
            menu.addAction("＋ Nouveau fichier", lambda: self.action.emit("nouveau_fichier", None))
            menu.addAction("Importer depuis ma bibliothèque…", lambda: self.action.emit("importer_biblio", None))
            menu.addAction("Importer des fichiers du PC…", lambda: self.action.emit("importer_fichiers", None))
            menu.addSeparator()
            menu.addAction("＋ Nouveau projet", lambda: self.action.emit("nouveau_projet", None))
        menu.exec(self.arbre.viewport().mapToGlobal(pos))


# --------------------------------------------------------------------------
# Barre de contexte au-dessus du code
# --------------------------------------------------------------------------
class BarreContexte(QFrame):
    ouvrir = Signal(Path)

    def __init__(self, parent=None):
        super().__init__(parent, objectName="barreContexte")
        self.badge = QLabel()
        self.chemin = QLabel()
        self.role = QLabel(objectName="discret")
        self.paire = QToolButton(objectName="lien")
        self.paire.clicked.connect(lambda: self._cible and self.ouvrir.emit(self._cible))
        self._cible = None
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 7, 10, 7)
        h.setSpacing(10)
        for w in (self.badge, self.chemin, self.role):
            h.addWidget(w)
        h.addStretch()
        h.addWidget(self.paire)

    def definir(self, projet, f: Path | None, t: dict):
        if not f:
            self.hide()
            return
        self.show()
        self.badge.setPixmap(icone_badge(f.suffix, t).pixmap(30, 18))
        if projet is None or projet.chemin not in f.parents:  # fichier de la bibliothèque (hors projet)
            dans_biblio = "_Modules" in f.parts
            parts = (["Bibliothèque", f.parent.name, f.name] if dans_biblio else [f.parent.name, f.name])
            sep = f'<span style="color:{t["texte3"]}">&nbsp;›&nbsp;</span>'
            self.chemin.setText(sep.join(f'<span style="color:{t["texte2"]}">{p}</span>' for p in parts[:-1])
                                + sep + f'<b style="color:{t["texte"]}">{parts[-1]}</b>')
            self.role.setText("Module de ta bibliothèque — les projets qui l'ont ajouté gardent leur propre copie"
                              if dans_biblio else "Fichier hors projet")
            self._cible = fichier_associe(f)
            self.paire.setVisible(self._cible is not None)
            if self._cible:
                self.paire.setText(f"⇄  {self._cible.name}")
            return
        parts = [projet.nom, *f.relative_to(projet.chemin).parts]
        sep = f'<span style="color:{t["texte3"]}">&nbsp;›&nbsp;</span>'
        self.chemin.setText(sep.join(f'<span style="color:{t["texte2"]}">{p}</span>' for p in parts[:-1])
                            + sep + f'<b style="color:{t["texte"]}">{parts[-1]}</b>')
        court, long_ = role(projet, f)
        self.role.setText(f"{court} — {long_}")
        self._cible = fichier_associe(f)
        self.paire.setVisible(self._cible is not None)
        if self._cible:
            self.paire.setText(f"⇄  {self._cible.name}")
            self.paire.setToolTip("Basculer entre déclarations (.h) et code (.cpp)  —  Alt+O")


# --------------------------------------------------------------------------
# Zone d'édition : onglets, puis barre de contexte, puis le code
# --------------------------------------------------------------------------
class ZoneOnglets(QWidget):
    """Même interface que QTabWidget (méthodes utilisées), avec la barre de contexte sous les onglets."""
    tabCloseRequested = Signal(int)
    currentChanged = Signal(int)

    def __init__(self, contexte: QWidget, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QStackedWidget, QTabBar
        self.barre = QTabBar(tabsClosable=True, movable=True, documentMode=True, expanding=False)
        self.barre.setIconSize(QSize(28, 16))
        self.pile = QStackedWidget()
        self.barre.tabCloseRequested.connect(self.tabCloseRequested)
        self.barre.currentChanged.connect(self._changer)
        self.barre.tabMoved.connect(self._deplacer)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self.barre)
        v.addWidget(contexte)
        v.addWidget(self.pile, 1)

    def _changer(self, i):
        self.pile.setCurrentIndex(i)
        self.currentChanged.emit(i)

    def _deplacer(self, de, vers):
        w = self.pile.widget(de)
        self.pile.removeWidget(w)
        self.pile.insertWidget(vers, w)
        self.pile.setCurrentIndex(self.barre.currentIndex())

    def addTab(self, w, texte):
        self.pile.addWidget(w)
        return self.barre.addTab(texte)

    def removeTab(self, i):
        w = self.pile.widget(i)
        self.pile.removeWidget(w)
        self.barre.removeTab(i)

    def count(self):
        return self.barre.count()

    def widget(self, i):
        return self.pile.widget(i)

    def indexOf(self, w):
        return self.pile.indexOf(w)

    def currentWidget(self):
        return self.pile.currentWidget() if self.count() else None

    def currentIndex(self):
        return self.barre.currentIndex()

    def setCurrentIndex(self, i):
        self.barre.setCurrentIndex(i)

    def tabText(self, i):
        return self.barre.tabText(i)

    def setTabText(self, i, t):
        self.barre.setTabText(i, t)

    def setTabToolTip(self, i, t):
        self.barre.setTabToolTip(i, t)

    def setTabIcon(self, i, icone):
        self.barre.setTabIcon(i, icone)
