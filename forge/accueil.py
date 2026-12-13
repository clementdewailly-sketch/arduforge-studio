"""Page Accueil : gestion des projets et de la bibliothèque de modules."""
import datetime

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTabBar, QVBoxLayout, QWidget)

from . import NOM, __version__
from . import circuit as C
from . import theme as themes
from .broches import nom_carte
from .explorer import dessiner_badge
from . import animations

R_CHEMIN, R_TITRE, R_SOUS, R_META, R_BADGES, R_PUCE, R_CIRCUIT, R_APERCU = (Qt.ItemDataRole.UserRole + i
                                                                         for i in range(8))
ORANGE = "#f59e0b"
APERCU = (112, 62)  # taille de la miniature du circuit sur une carte de projet


def _quand(ts: float) -> str:
    d = datetime.datetime.fromtimestamp(ts)
    return f"aujourd'hui {d:%H:%M}" if d.date() == datetime.date.today() else f"le {d:%d/%m/%Y}"


class DelegueCarte(QStyledItemDelegate):
    def __init__(self, accueil):
        super().__init__(accueil)
        self.a = accueil

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 86)

    def paint(self, p: QPainter, opt, index):
        t = self.a.theme
        r = QRectF(opt.rect).adjusted(2, 4, -10, -4)
        selec = bool(opt.state & QStyle.StateFlag.State_Selected)
        vue = opt.widget
        survol = vue.survol.niveau(index) if vue is not None and hasattr(vue, "survol") else 0.0
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fond = QColor(t["surface"])
        if survol and not selec:  # fondu vers la couleur de survol
            s2 = QColor(t["surface2"])
            fond = QColor(round(fond.red() + (s2.red() - fond.red()) * survol),
                          round(fond.green() + (s2.green() - fond.green()) * survol),
                          round(fond.blue() + (s2.blue() - fond.blue()) * survol))
        p.setBrush(fond)
        p.setPen(QColor(t["accent"] if selec else t["bordure"]))
        p.drawRoundedRect(r, 12, 12)
        x, largeur = r.left() + 18, r.width() - 36
        base = QFont(opt.font)
        apercu = index.data(R_APERCU)
        if apercu is not None:  # projet : miniature du circuit (ou emplacement vide) à gauche
            zone = QRectF(r.left() + 10, r.center().y() - APERCU[1] / 2, *APERCU)
            chemin = QPainterPath()
            chemin.addRoundedRect(zone, 8, 8)
            pm = self.a.apercu(apercu, p.device().devicePixelRatioF()) if apercu else None
            if pm:
                p.save()
                p.setClipPath(chemin)
                p.setOpacity(1.0 if selec else 0.72 + 0.28 * survol)
                p.drawPixmap(zone.topLeft(), pm)
                p.restore()
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QColor(t["accent"] if selec or survol > 0.5 else t["bordure"]))
                p.drawPath(chemin)
            else:
                stylo = QPen(QColor(t["bordure"]), 1, Qt.PenStyle.DashLine)
                p.setPen(stylo)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(chemin)
                f = QFont(base)
                f.setPixelSize(10)
                p.setFont(f)
                p.setPen(QColor(t["texte3"]))
                p.drawText(zone, Qt.AlignmentFlag.AlignCenter, "◫\npas de circuit")
            x = zone.right() + 16
            largeur = r.right() - 18 - x

        def ecrire(y, h, texte, couleur, taille=None, gras=False, align=Qt.AlignmentFlag.AlignLeft, xx=None, w=None):
            f = QFont(base)
            if taille:
                f.setPixelSize(taille)
            f.setBold(gras)
            p.setFont(f)
            p.setPen(QColor(couleur))
            zone = QRectF(xx if xx is not None else x, y, w if w is not None else largeur, h)
            p.drawText(zone, align | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(texte, Qt.TextElideMode.ElideRight, int(zone.width())))
            return p.fontMetrics().horizontalAdvance(texte)

        w = ecrire(r.top() + 10, 24, index.data(R_TITRE) or "", t["texte"], 15, True)
        # badges (fichiers) ou puce (carte) à droite du titre
        bx = x + w + 12
        for ext in index.data(R_BADGES) or []:
            dessiner_badge(p, QRectF(bx, r.top() + 14, 32, 17), ext, t)
            bx += 37
        puce = index.data(R_PUCE)
        if puce:
            f = QFont(base)
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            lp = p.fontMetrics().horizontalAdvance(puce) + 18
            zone = QRectF(r.right() - lp - 16, r.top() + 13, lp, 20)
            fond = QColor(t["accent"])
            fond.setAlphaF(0.16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fond)
            p.drawRoundedRect(zone, 10, 10)
            p.setPen(QColor(t["accent"]))
            p.drawText(zone, Qt.AlignmentFlag.AlignCenter, puce)
        ecrire(r.top() + 35, 20, index.data(R_SOUS) or "—", t["texte2"], 13)
        # pastille Circuit en bas à droite : nombre de composants, point coloré selon le pire contrôle
        lc = 0
        circuit = index.data(R_CIRCUIT)
        if circuit:
            nb, niveau = circuit
            texte = f"◫ {nb} composant{'s' if nb > 1 else ''}"
            f = QFont(base)
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            lc = p.fontMetrics().horizontalAdvance(texte) + 34
            zone = QRectF(r.right() - lc - 16, r.top() + 55, lc, 20)
            point = QColor({"grave": t["erreur"], "attention": ORANGE}.get(niveau, t["succes"]))
            fond = QColor(point)
            fond.setAlphaF(0.13)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fond)
            p.drawRoundedRect(zone, 10, 10)
            p.setBrush(point)
            p.drawEllipse(QRectF(zone.left() + 10, zone.center().y() - 3.5, 7, 7))
            p.setPen(QColor(t["texte2"]))
            p.drawText(zone.adjusted(22, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, texte)
            lc += 12
        ecrire(r.top() + 55, 18, index.data(R_META) or "", t["texte3"], 11, w=largeur - lc)
        p.restore()


class _Liste(QWidget):
    """Barre (recherche + boutons) + liste de cartes + barre d'actions sur la sélection."""
    selection_changee = Signal()

    def __init__(self, accueil, aide_recherche, boutons_haut, boutons_bas):
        super().__init__()
        self.recherche = QLineEdit(placeholderText=aide_recherche, clearButtonEnabled=True)
        self.recherche.textChanged.connect(self.filtrer)
        haut = QHBoxLayout()
        haut.addWidget(self.recherche, 1)
        for b in boutons_haut:
            haut.addWidget(b)
        self.liste = QListWidget(objectName="explorateur")
        self.liste.setItemDelegate(DelegueCarte(accueil))
        from .animations import SurvolListe
        self.liste.survol = SurvolListe(self.liste)
        self.liste.setSpacing(2)
        self.liste.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.currentItemChanged.connect(lambda *_: self.selection_changee.emit())
        self.vide = QLabel(objectName="discret", alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        bas = QHBoxLayout()
        bas.addStretch()
        for b in boutons_bas:
            bas.addWidget(b)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addLayout(haut)
        v.addWidget(self.liste, 1)
        v.addWidget(self.vide)
        v.addLayout(bas)

    def courant(self):
        it = self.liste.currentItem()
        return it.data(R_CHEMIN) if it and not it.isHidden() else None

    def filtrer(self):
        mots = self.recherche.text().lower().split()
        visibles = 0
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            texte = f"{it.data(R_TITRE)} {it.data(R_SOUS)} {it.data(R_PUCE)}".lower()
            it.setHidden(not all(m in texte for m in mots))
            visibles += not it.isHidden()
        self.vide.setVisible(visibles == 0)
        self.selection_changee.emit()


class Accueil(QWidget):
    """Émet `action(nom, chemin)` ; la fenêtre principale fait le travail."""
    action = Signal(str, object)

    def __init__(self, icone: QIcon, parent=None):
        super().__init__(parent)
        self.theme = themes.get(themes.DEFAUT)
        self.projet_courant = None
        self.objets: dict[str, object] = {}
        self._circuits: dict[str, tuple] = {}  # chemin -> (signature des fichiers, pastille, montage)
        self._apercus: dict[str, tuple] = {}   # chemin -> (clé de rendu, QPixmap)

        # --- en-tête -------------------------------------------------------
        logo = QLabel()
        logo.setPixmap(icone.pixmap(48, 48))
        titre = QLabel(NOM, objectName="grandTitre")
        version = QLabel(f"Version {__version__}", objectName="discret")
        bloc = QVBoxLayout()
        bloc.setSpacing(0)
        bloc.addWidget(titre)
        bloc.addWidget(version)
        self.retour = QPushButton("← Retour à l'éditeur")
        self.retour.clicked.connect(lambda: self.action.emit("editeur", None))
        entete = QHBoxLayout()
        entete.addWidget(logo)
        entete.addSpacing(10)
        entete.addLayout(bloc)
        entete.addStretch()
        entete.addWidget(self.retour)

        self.onglets = QTabBar(documentMode=True, expanding=False)
        self.onglets.addTab("Projets")
        self.onglets.addTab("Modules")
        self.pages = QStackedWidget()
        self.onglets.currentChanged.connect(
            lambda i: i != self.pages.currentIndex() and animations.transition(
                self.pages, lambda: self.pages.setCurrentIndex(i), 1 if i > self.pages.currentIndex() else -1))

        # --- page Projets ----------------------------------------------------
        def bouton(texte, action, defaut=False, aide=""):
            b = QPushButton(texte, toolTip=aide)
            b.setDefault(defaut)
            b.clicked.connect(lambda: self._agir(action))
            return b

        self.boutons_projet = [bouton("Ouvrir", "ouvrir_projet", True), bouton("Renommer…", "renommer_projet"),
                               bouton("Dupliquer…", "dupliquer_projet"), bouton("Dossier", "dossier_projet"),
                               bouton("Supprimer…", "supprimer_projet")]
        self.projets = _Liste(self, "Rechercher un projet…",
                              [bouton("＋ Nouveau projet", "nouveau_projet"),
                               bouton("Importer un projet…", "importer_projet",
                                      aide="Copier ici un dossier de sketch Arduino existant")],
                              self.boutons_projet)
        self.projets.liste.itemDoubleClicked.connect(lambda _: self._agir("ouvrir_projet"))
        self.projets.selection_changee.connect(self._maj_boutons)

        # --- page Modules ----------------------------------------------------
        self.b_ajouter = bouton("Ajouter au projet", "ajouter_module", True)
        self.boutons_module = [self.b_ajouter, bouton("Modifier", "modifier_module"),
                               bouton("Dossier", "dossier_module"), bouton("Supprimer…", "supprimer_module")]
        explication = QLabel("Ta bibliothèque personnelle : des modules .h / .cpp réutilisables dans tous tes "
                             "projets. « Ajouter au projet » en copie les fichiers dans le projet ouvert.",
                             objectName="discret", wordWrap=True)
        self.modules = _Liste(self, "Rechercher un module…",
                              [bouton("＋ Nouveau module", "nouveau_module_biblio"),
                               bouton("Importer des fichiers…", "importer_fichiers_biblio",
                                      aide="Ajouter à la bibliothèque des .h / .cpp de ton PC")],
                              self.boutons_module)
        self.modules.layout().insertWidget(0, explication)
        self.modules.liste.itemDoubleClicked.connect(lambda _: self._agir("ajouter_module"))
        self.modules.selection_changee.connect(self._maj_boutons)

        self.pages.addWidget(self.projets)
        self.pages.addWidget(self.modules)

        contenu = QWidget()
        contenu.setMaximumWidth(1000)
        v = QVBoxLayout(contenu)
        v.setContentsMargins(36, 30, 36, 20)
        v.setSpacing(14)
        v.addLayout(entete)
        v.addWidget(self.onglets)
        v.addWidget(self.pages, 1)
        centre = QHBoxLayout(self)
        centre.setContentsMargins(0, 0, 0, 0)
        centre.addStretch()
        centre.addWidget(contenu, 10)
        centre.addStretch()

    # --- données -------------------------------------------------------------
    def _circuit(self, p):
        """(nombre de composants, pire niveau) du circuit du projet, recalculé seulement s'il a changé."""
        try:
            fichiers = [*p.fichiers(), p.chemin / C.FICHIER]
            signature = (p.meta.get("fqbn", ""), tuple(f.stat().st_mtime for f in fichiers if f.exists()))
            cle = str(p.chemin)
            if self._circuits.get(cle, (None,))[0] != signature:
                a = C.analyser_projet(p)
                montage = C.vers_montage(a["circuit"], a["lecture"], a["cc"], compact=True) if a else None
                self._circuits[cle] = (signature, (a["nb"], a["niveau"]) if a else None, montage)
            return self._circuits[cle][1]
        except Exception:  # la pastille ne doit jamais empêcher l'Accueil de s'afficher
            return None

    def apercu(self, cle: str, ratio: float = 1.0):
        """Miniature du schéma du circuit d'un projet, aux couleurs du thème (rendue une fois, puis gardée)."""
        entree = self._circuits.get(cle)
        if not entree or not entree[2]:
            return None
        rendu = (entree[0], self.theme.get("surface"), self.theme.get("accent"), self.theme.get("texte"), ratio)
        deja = self._apercus.get(cle)
        if deja and deja[0] == rendu:
            return deja[1]
        try:
            from .montage import Schema
            s = Schema()
            s.definir(entree[2], self.theme)
            larg, haut = int(s._calcul["largeur"]), int(s._calcul["hauteur"])
            s.setFixedSize(larg, haut)
            img = QImage(larg, haut, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(QColor(self.theme["surface"]))
            s.render(img)
            s.deleteLater()
            w, h = round(APERCU[0] * ratio), round(APERCU[1] * ratio)
            # on garde le haut du schéma (la carte et les premiers composants), centré en largeur
            img = img.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
            img = img.copy((img.width() - w) // 2, 0, w, h)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(ratio)
        except Exception:  # la miniature ne doit jamais empêcher l'Accueil de s'afficher
            pm = None
        self._apercus[cle] = (rendu, pm)
        return pm

    def definir(self, projets, projet_courant, modules, noms_cartes=None):
        self.projet_courant = projet_courant
        self.retour.setVisible(projet_courant is not None)
        self.objets = {}
        sel_p, sel_m = self.projets.courant(), self.modules.courant()

        lp = self.projets.liste
        lp.clear()
        for p in projets:
            fichiers = p.fichiers()
            try:
                modif = max(f.stat().st_mtime for f in fichiers)
            except (ValueError, OSError):
                modif = 0
            n = len(fichiers)
            meta = f"{n} fichier{'s' if n > 1 else ''}" + (f"  ·  modifié {_quand(modif)}" if modif else "")
            dc = p.meta.get("dernier_televersement")
            if dc:
                meta += f"  ·  téléversé {dc.get('date', '')[:10]}"
            if projet_courant and p.chemin == projet_courant.chemin:
                meta = "● ouvert  ·  " + meta
            fqbn = p.meta.get("fqbn", "")
            circuit = self._circuit(p)
            self._ajouter(lp, p, p.nom, p.meta.get("description", ""), meta,
                          puce=nom_carte(fqbn, noms_cartes) if fqbn else "carte ?", circuit=circuit,
                          apercu=str(p.chemin) if circuit else "")
        self.projets.vide.setText("Aucun projet pour l'instant : clique sur « ＋ Nouveau projet ».")

        lm = self.modules.liste
        lm.clear()
        for m in modules:
            fs = m.fichiers()
            noms = ", ".join(f.name for f in fs)
            self._ajouter(lm, m, m.nom, m.meta.get("description", ""), noms, badges=[f.suffix for f in fs])
        self.modules.vide.setText("Ta bibliothèque est vide : crée un module, importe des fichiers, ou "
                                  "fais un clic droit sur un module d'un projet → « Copier dans ma bibliothèque ».")
        for liste, sel in ((self.projets, sel_p), (self.modules, sel_m)):
            for i in range(liste.liste.count()):
                if liste.liste.item(i).data(R_CHEMIN) == sel:
                    liste.liste.setCurrentRow(i)
            if liste.liste.currentRow() < 0 and liste.liste.count():
                liste.liste.setCurrentRow(0)
            liste.filtrer()
        self.b_ajouter.setText(f"Ajouter à {projet_courant.nom}" if projet_courant else "Ajouter au projet")
        self._maj_boutons()

    def _ajouter(self, liste, objet, titre, sous, meta, badges=None, puce="", circuit=None, apercu=None):
        it = QListWidgetItem(liste)
        cle = str(objet.chemin)
        self.objets[cle] = objet
        for role, val in ((R_CHEMIN, cle), (R_TITRE, titre), (R_SOUS, sous), (R_META, meta),
                          (R_BADGES, badges or []), (R_PUCE, puce), (R_CIRCUIT, circuit), (R_APERCU, apercu)):
            it.setData(role, val)

    def _maj_boutons(self):
        for b in self.boutons_projet:
            b.setEnabled(self.projets.courant() is not None)
        for b in self.boutons_module:
            b.setEnabled(self.modules.courant() is not None)
        self.b_ajouter.setEnabled(self.modules.courant() is not None and self.projet_courant is not None)
        self.b_ajouter.setToolTip("" if self.projet_courant else "Ouvre d'abord un projet")

    def _agir(self, nom):
        liste = self.projets if nom.endswith("_projet") else self.modules
        cle = liste.courant()
        self.action.emit(nom, self.objets.get(cle) if cle else None)

    def montrer(self, page="projets"):
        self.onglets.setCurrentIndex(0 if page == "projets" else 1)

    def definir_theme(self, t):
        self.theme = t
        self.projets.liste.viewport().update()
        self.modules.liste.viewport().update()

