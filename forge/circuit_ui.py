"""Panneau « Circuit » : les composants du projet, leurs liaisons avec la carte et le schéma, en direct."""
import html
import json
import re
from pathlib import Path

from PySide6.QtCore import QLocale, QPointF, QRectF, QSize, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDialog, QDoubleSpinBox, QFileDialog, QFrame,
                               QBoxLayout, QGraphicsOpacityEffect, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
                               QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from . import animations
from . import circuit as C
from . import composants as K
from . import theme as themes
from .montage import Schema

ORANGE = "#f59e0b"
SUGGESTIONS = ["led", "bouton", "pot", "sg90", "hcsr04", "dht22", "oled", "relais"]


# couleur de chaque catégorie : une couleur de la coloration du code, pour suivre le thème choisi
COULEURS_CATEGORIES = {"Sorties": "nombre", "Entrées": "chaine", "Capteurs": "arduino",
                       "Écrans et affichage": "classe", "Moteurs et puissance": "constante",
                       "Communication": "mot", "Stockage et horloge": "prepro",
                       "Alimentation": "succes"}


def couleur_categorie(categorie: str, t: dict) -> QColor:
    return QColor(t.get(COULEURS_CATEGORIES.get(categorie, "accent"), t["accent"]))


def icone_categorie(categorie: str, couleur: QColor, taille: int = 30) -> QPixmap:
    """Petite icône dessinée (nette à toutes les échelles d'écran) : ampoule, bouton, thermomètre…"""
    echelle = 2.0
    pm = QPixmap(round(taille * echelle), round(taille * echelle))
    pm.setDevicePixelRatio(echelle)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    fond = QColor(couleur)
    fond.setAlphaF(0.16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(fond)
    p.drawRoundedRect(QRectF(0, 0, taille, taille), 8, 8)
    s = taille / 30  # dessins prévus sur 30 × 30
    p.scale(s, s)
    p.setPen(QPen(couleur, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if categorie == "Sorties":  # ampoule
        p.drawEllipse(QPointF(15, 12.5), 5.5, 5.5)
        p.drawLine(QPointF(12.5, 19.5), QPointF(17.5, 19.5))
        p.drawLine(QPointF(13, 22.5), QPointF(17, 22.5))
    elif categorie == "Entrées":  # bouton-poussoir
        p.drawRoundedRect(QRectF(8, 8, 14, 14), 3, 3)
        p.setBrush(couleur)
        p.drawEllipse(QPointF(15, 15), 3.2, 3.2)
    elif categorie == "Capteurs":  # thermomètre
        p.drawLine(QPointF(15, 8), QPointF(15, 17))
        p.drawEllipse(QPointF(15, 20.5), 3.5, 3.5)
        p.drawLine(QPointF(18.5, 10), QPointF(20.5, 10))
        p.drawLine(QPointF(18.5, 13.5), QPointF(20.5, 13.5))
    elif categorie == "Écrans et affichage":  # écran
        p.drawRoundedRect(QRectF(7, 8.5, 16, 11), 2, 2)
        p.drawLine(QPointF(12, 22.5), QPointF(18, 22.5))
        p.drawLine(QPointF(10, 12.5), QPointF(16, 12.5))
        p.drawLine(QPointF(10, 15.5), QPointF(19, 15.5))
    elif categorie == "Moteurs et puissance":  # rotor
        p.drawEllipse(QPointF(15, 15), 7.5, 7.5)
        p.setBrush(couleur)
        p.drawEllipse(QPointF(15, 15), 1.8, 1.8)
        for x, y in ((15, 9.5), (19.8, 17.8), (10.2, 17.8)):
            p.drawLine(QPointF(15, 15), QPointF(x, y))
    elif categorie == "Communication":  # antenne
        p.drawLine(QPointF(15, 13), QPointF(15, 23))
        p.setBrush(couleur)
        p.drawEllipse(QPointF(15, 12), 1.8, 1.8)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for r in (4.5, 8):
            p.drawArc(QRectF(15 - r, 12 - r, 2 * r, 2 * r), 35 * 16, 110 * 16)
    elif categorie == "Alimentation":  # pile
        p.drawRoundedRect(QRectF(7.5, 10, 14, 10), 2, 2)
        p.setBrush(couleur)
        p.drawRoundedRect(QRectF(21.5, 13, 2, 4), 0.8, 0.8)
        p.drawRect(QRectF(9.5, 12, 4.5, 6))
    else:  # horloge (stockage et horloge, ou catégorie inconnue)
        p.drawEllipse(QPointF(15, 15), 7.5, 7.5)
        p.drawLine(QPointF(15, 15), QPointF(15, 10.5))
        p.drawLine(QPointF(15, 15), QPointF(18.5, 16.5))
    p.end()
    return pm


class _Liste(QComboBox):
    """Liste déroulante qui ne change pas de valeur à la molette (on fait défiler le panneau sans risque).

    Dans un panneau étroit, son texte est abrégé avec « … » ; le texte complet reste en infobulle.
    """

    def __init__(self, parent=None, infobulle=True):
        super().__init__(parent)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)
        if infobulle:
            self.currentTextChanged.connect(self.setToolTip)

    def wheelEvent(self, e):
        e.ignore()


class _LigneSouple(QWidget):
    """Ligne de réglages qui passe en colonne quand le panneau est trop étroit pour la tenir sur une ligne."""

    def __init__(self, parent=None, espacement=8):
        super().__init__(parent)
        self.boite = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.boite.setContentsMargins(0, 0, 0, 0)
        self.boite.setSpacing(espacement)

    def addWidget(self, w, etirement=0):
        self.boite.addWidget(w, etirement)

    def addStretch(self):
        self.boite.addStretch()

    def _visibles(self):
        items = (self.boite.itemAt(i) for i in range(self.boite.count()))
        return [it.widget() for it in items if it.widget() is not None and not it.widget().isHidden()]

    def _largeur_ligne(self) -> int:
        ws = self._visibles()
        return sum(w.sizeHint().width() for w in ws) + self.boite.spacing() * max(0, len(ws) - 1)

    def minimumSizeHint(self):
        largeur = max((w.minimumSizeHint().width() for w in self._visibles()), default=0)
        return QSize(largeur, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        sens = QBoxLayout.Direction.LeftToRight if e.size().width() >= self._largeur_ligne() \
            else QBoxLayout.Direction.TopToBottom
        if self.boite.direction() != sens:
            self.boite.setDirection(sens)
            self.updateGeometry()  # la hauteur change : le panneau refait sa mise en page
        super().resizeEvent(e)


class _Tension(QDoubleSpinBox):
    """Tension saisie au clavier ou aux flèches, jamais changée par la molette en faisant défiler le panneau."""

    def wheelEvent(self, e):
        e.ignore()


class CarteComposant(QFrame):
    change = Signal()
    retirer = Signal(str)
    bibliotheque = Signal(str)

    def __init__(self, comp: dict, t: dict, parent=None):
        super().__init__(parent)
        self.comp, self.t = comp, t
        self.fiche = C.fiche_de(comp)
        self.listes: dict[str, QComboBox] = {}
        self.setObjectName("carteComposant")
        v = QVBoxLayout(self)
        v.setContentsMargins(9, 10, 12, 10)  # 9 + liseré de 4 px = 12 + bordure de 1 px
        v.setSpacing(6)

        haut = QHBoxLayout()
        cat = self.fiche.get("categorie", "")
        coul = couleur_categorie(cat, t)
        icone = QLabel()
        icone.setPixmap(icone_categorie(cat, coul))
        icone.setToolTip(cat)
        haut.addWidget(icone)
        self.titre = QLineEdit(comp["nom"], frame=False)
        self.titre.setObjectName("titreComposant")
        self.titre.setToolTip("Nom dans ce projet (clique pour le changer)")
        self.titre.editingFinished.connect(self._renommer)
        self.titre.setCursorPosition(0)  # nom long : on en voit le début
        haut.addWidget(self.titre, 1)
        b_x = QToolButton(text="✕", toolTip="Retirer du circuit")
        b_x.clicked.connect(lambda: self.retirer.emit(comp["uid"]))
        haut.addWidget(b_x)
        v.addLayout(haut)
        sous = QHBoxLayout()
        sous.setSpacing(8)
        pastille = QLabel(cat)
        pastille.setStyleSheet(f"color:{coul.name()}; background:rgba({coul.red()},{coul.green()},{coul.blue()},40);"
                               " border-radius:8px; padding:1px 8px; font-size:8pt; font-weight:600")
        sous.addWidget(pastille, 0, Qt.AlignmentFlag.AlignTop)
        if self.fiche["nom"] != comp["nom"]:
            nom_fiche = QLabel(self.fiche["nom"], wordWrap=True)
            nom_fiche.setStyleSheet(f"color:{t['texte3']}")
            sous.addWidget(nom_fiche, 1)
        else:
            sous.addStretch()
        v.addLayout(sous)

        self.bandeau = None
        if self.fiche.get("source") == "claude" and not comp.get("verifie"):
            self.bandeau = bandeau = QFrame()
            bandeau.setStyleSheet(f"background:{ORANGE}; border-radius:6px")
            h = QHBoxLayout(bandeau)
            h.setContentsMargins(8, 6, 8, 6)
            lb = QLabel("Fiche proposée par Claude : compare broches et tensions avec la fiche technique "
                        "(datasheet) avant de brancher.", wordWrap=True)
            lb.setStyleSheet("color:#1c1917")
            h.addWidget(lb, 1)
            ok = QPushButton("J'ai vérifié")
            ok.setStyleSheet("color:#1c1917; background:#fde68a; border:none; padding:4px 10px; border-radius:4px")
            ok.clicked.connect(self._verifie)
            h.addWidget(ok)
            v.addWidget(bandeau)

        if self.fiche["description"]:
            d = QLabel(self.fiche["description"], wordWrap=True)
            d.setStyleSheet(f"color:{t['texte2']}")
            v.addWidget(d)
        infos = []
        if self.fiche.get("alim"):
            a, b = self.fiche["alim"]
            infos.append(f"Alimentation {C._v(a)} à {C._v(b)}")
        if self.fiche.get("sortie_v"):
            a, b = self.fiche["sortie_v"]
            infos.append(f"Fournit {C._v(a)} à {C._v(b)}")
        elif self.fiche.get("reglable"):
            infos.append("Sortie réglable")
        if self.fiche.get("courant"):
            infos.append(f"≈ {self.fiche['courant']} mA")
        if self.fiche.get("i2c"):
            infos.append("I2C " + " ou ".join(f"0x{x:02X}" for x in self.fiche["i2c"]))
        if infos:
            i = QLabel("  ·  ".join(infos))
            i.setStyleSheet(f"color:{t['texte3']}; font-size:8.5pt")
            v.addWidget(i)

        grille = QGridLayout()
        grille.setHorizontalSpacing(10)
        grille.setVerticalSpacing(4)
        for r, b in enumerate(self.fiche["broches"]):
            nom = QLabel(f"<b>{html.escape(b['nom'])}</b>")
            nom.setToolTip(b["description"])
            role = QLabel(K.ROLES[b["role"]] + (" (facultative)" if b.get("option") else ""))
            role.setStyleSheet(f"color:{t['texte3']}; font-size:8.5pt")
            role.setWordWrap(True)
            liste = _Liste()
            liste.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.listes[b["nom"]] = liste
            liste.currentIndexChanged.connect(lambda _, nb=b["nom"], li=liste: self._choisi(nb, li))
            grille.addWidget(nom, r, 0)
            grille.addWidget(role, r, 1)
            grille.addWidget(liste, r, 2)
        grille.setColumnStretch(2, 1)
        v.addLayout(grille)

        self.liste_charge = self.c_diode = None
        if self.fiche.get("commande_charge"):
            lc = _LigneSouple(espacement=8)
            lb = QLabel("<b>Charge</b>")
            lb.setToolTip("Ce que ce transistor allume : une bobine (moteur, pompe, relais, électrovanne) demande "
                          "une diode de roue libre.")
            self.liste_charge = _Liste()
            self.liste_charge.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.liste_charge.currentIndexChanged.connect(self._charge_choisie)
            self.c_diode = QCheckBox("Diode posée")
            self.c_diode.setToolTip("Diode 1N4007 en parallèle sur la charge, bande vers le +")
            self.c_diode.setChecked(bool(comp.get("diode")))
            self.c_diode.toggled.connect(self._diode_cochee)
            lc.addWidget(lb)
            lc.addWidget(self.liste_charge, 1)
            lc.addWidget(self.c_diode)
            v.addWidget(lc)
        if self.fiche.get("reglable"):  # convertisseur : sortie à régler au multimètre avant de brancher
            self.c_regle = QCheckBox("Sortie réglée et mesurée au multimètre")
            self.c_regle.setToolTip("Coche une fois la tension de sortie vérifiée, carte débranchée")
            self.c_regle.setChecked(bool(comp.get("regle")))
            self.c_regle.toggled.connect(self._regle_coche)
            v.addWidget(self.c_regle)

        if self.fiche["dangers"]:
            dg = QLabel("<br>".join(f"⚠ {html.escape(x, quote=False)}" for x in self.fiche["dangers"]), wordWrap=True)
            dg.setStyleSheet(f"color:{t['erreur']}")
            v.addWidget(dg)
        if self.fiche["conseils"] or self.fiche.get("bibliotheque"):
            self.b_conseils = QToolButton(text="Conseils de branchement ▸", checkable=True)
            self.b_conseils.setStyleSheet("border:none; text-align:left")
            self.conseils = QLabel("<br>".join(f"• {html.escape(x, quote=False)}" for x in self.fiche["conseils"]), wordWrap=True)
            self.conseils.setStyleSheet(f"color:{t['texte2']}")
            self.conseils.hide()
            self.b_conseils.toggled.connect(self._basculer_conseils)
            ligne = _LigneSouple(espacement=6)
            ligne.addWidget(self.b_conseils)
            ligne.addStretch()
            if self.fiche.get("bibliotheque"):
                bl = QPushButton(f"Bibliothèque « {self.fiche['bibliotheque']} »")
                bl.setToolTip("Ouvrir le gestionnaire de bibliothèques sur ce nom")
                bl.clicked.connect(lambda: self.bibliotheque.emit(self.fiche["bibliotheque"]))
                ligne.addWidget(bl)
            v.addWidget(ligne)
            v.addWidget(self.conseils)

    def definir_niveau(self, niveau):
        """Liseré à gauche : rouge (risque pour le matériel), orange (à regarder), vert (rien à signaler)."""
        if getattr(self, "_niveau", "?") == niveau:
            return
        self._niveau = niveau
        t = self.t
        lisere = {"grave": t["erreur"], "attention": ORANGE, "info": t["bordure"]}.get(niveau, t["succes"])
        self.setStyleSheet(f"#carteComposant {{ background:{t['surface']}; border:1px solid {t['bordure']}; "
                           f"border-left:4px solid {lisere}; border-radius:10px; }} "
                           f"#titreComposant {{ font-weight:700; font-size:11pt; background:transparent; "
                           f"color:{t['texte']}; border:none; padding:0; }}"
                           f"#titreComposant:focus {{ border-bottom:1px solid {t['accent']}; }}")

    def clignoter(self):
        """Cadre aux couleurs de l'accent qui s'efface doucement : « c'est ce composant-là »."""
        d = animations.duree(900)
        cadre = QFrame(self)
        cadre.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        cadre.setStyleSheet(f"border:2px solid {self.t['accent']}; border-radius:10px; background:transparent")
        cadre.setGeometry(self.rect())
        cadre.show()
        if d <= 0:
            QTimer.singleShot(600, cadre.deleteLater)
            return
        effet = QGraphicsOpacityEffect(cadre)
        cadre.setGraphicsEffect(effet)
        animations.Anim(cadre, d, effet.setOpacity, cadre.deleteLater, depart=1.0, arrivee=0.0).start()

    def _basculer_conseils(self, ouvert):
        self.conseils.setVisible(ouvert)
        self.b_conseils.setText("Conseils de branchement " + ("▾" if ouvert else "▸"))

    def _renommer(self):
        nom = self.titre.text().strip()[:60]
        if nom and nom != self.comp["nom"]:
            self.comp["nom"] = nom
            self.change.emit()

    def _charge_choisie(self, _):
        v = self.liste_charge.currentData()
        if v == "auto":
            self.comp.pop("charge", None)
        else:
            self.comp["charge"] = v
        self.change.emit()

    def _regle_coche(self, oui):
        self.comp["regle"] = oui
        self.change.emit()

    def _diode_cochee(self, oui):
        self.comp["diode"] = oui
        self.change.emit()

    def _verifie(self):
        self.comp["verifie"] = True
        if self.bandeau:
            self.bandeau.hide()
        self.change.emit()

    def maj(self, lecture, cc):
        """Remplit les listes (valeur choisie, ou « Auto » avec ce que le code indique)."""
        effectives = C.liaisons(self.comp, lecture, cc)
        auto_comp = dict(self.comp, liaisons={})
        auto = C.liaisons(auto_comp, lecture, cc)
        for b in self.fiche["broches"]:
            liste = self.listes[b["nom"]]
            liste.blockSignals(True)
            liste.clear()
            a = auto.get(b["nom"])
            if b["role"] in K.SIGNAUX:
                txt = f"Auto · {C.libelle(a, cc)} (code)" if a is not None else "Auto · pas trouvée dans le code"
            else:
                txt = f"Auto · {C.libelle(a, cc)}" if a is not None else "Auto · non reliée"
            liste.addItem(txt, "auto")
            for cible, lib in self._choix(b, cc):
                liste.addItem(lib, cible)
            if b["nom"] in self.comp["liaisons"]:
                v = self.comp["liaisons"][b["nom"]]
                i = liste.findData(v if v is not None else "")
                liste.setCurrentIndex(max(0, i))
            else:
                liste.setCurrentIndex(0)
            cible = effectives.get(b["nom"])
            liste.setToolTip(f"{b['nom']} → {C.libelle(cible, cc) if cible is not None else 'non reliée'}")
            liste.blockSignals(False)
        if self.liste_charge:
            sans_choix = dict(self.comp)
            sans_choix.pop("charge", None)
            devinee = C.charge_de(sans_choix, lecture, cc)
            lc = self.liste_charge
            lc.blockSignals(True)
            lc.clear()
            lc.addItem({"bobine": "Auto · bobine (d'après les noms)", "autre": "Auto · sans bobine"}.get(
                devinee, "Auto · à préciser"), "auto")
            lc.addItem("Bobine : moteur, pompe, relais, électrovanne", "bobine")
            lc.addItem("Sans bobine : LED, ruban, résistance chauffante", "autre")
            lc.setCurrentIndex(max(0, lc.findData(self.comp.get("charge", "auto"))))
            lc.blockSignals(False)
            self.c_diode.setVisible(C.charge_de(self.comp, lecture, cc) == "bobine")

    @staticmethod
    def _choix(b, cc):
        if b["role"] in ("alim", "alim_ext", "source"):
            return [("5V", "5V"), ("3V3", "3,3 V"), ("EXT+", "Alimentation externe +"), ("", "Non reliée")]
        if b["role"] == "masse":
            return [("GND", "GND"), ("EXT-", "Alimentation externe −"), ("", "Non reliée")]
        res = [("", "Non reliée")]
        c = cc["c"]
        for n in cc["pins"]:
            tags = []
            if c and n in (c.get("flash") or ()):
                tags.append("⚠ flash")
            elif c and n in (c.get("usb") or {}):
                tags.append("⚠ USB")
            if C.peut_analogique(n, cc) and c:
                tags.append("analogique")
            if c and c.get("pwm") and n in c["pwm"]:
                tags.append("PWM ~")
            res.append((n, C.libelle(n, cc) + (f"   {' · '.join(tags)}" if tags else "")))
        return res

    def _choisi(self, nom_b, liste):
        v = liste.currentData()
        if v == "auto":
            self.comp["liaisons"].pop(nom_b, None)
        else:
            self.comp["liaisons"][nom_b] = v
        self.change.emit()


class DialogueSchema(QDialog):
    """Schéma du circuit en grand (fenêtre redimensionnable)."""
    clic_composant = Signal(str)

    def __init__(self, montage, t, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Circuit du projet")
        self.resize(980, 760)
        self.montage, self.t = montage, t
        zone = QScrollArea(widgetResizable=True)
        self.schema = Schema()
        self.schema.activer_survol()
        self.schema.clic_composant.connect(self.clic_composant)
        self.schema.definir(montage, t)
        zone.setWidget(self.schema)
        self.c_blanc = QCheckBox("Fond clair (pour imprimer)")
        self.c_blanc.setToolTip("L'image est enregistrée en thème clair, quel que soit le thème de l'appli.")
        b_image = QPushButton("Enregistrer l'image…")
        b_image.setToolTip("Enregistre le schéma en PNG haute définition, pour le partager ou l'imprimer.")
        b_image.clicked.connect(self._enregistrer_image)
        bas = QHBoxLayout()
        bas.addStretch()
        bas.addWidget(self.c_blanc)
        bas.addWidget(b_image)
        v = QVBoxLayout(self)
        v.addWidget(zone)
        v.addLayout(bas)

    def maj(self, montage, t):
        self.montage, self.t = montage, t
        self.schema.definir(montage, t)

    def image(self, blanc: bool = False) -> QImage:
        """Le schéma entier, à l'échelle 1 et en double résolution (net à l'impression et sur un écran HD)."""
        s = Schema()
        s.definir(self.montage, themes.get("papier") if blanc else self.t)
        c = s._calcul
        larg, haut = int(c["largeur"]), int(c["hauteur"])
        s.setFixedSize(larg, haut)
        img = QImage(larg * 2, haut * 2, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(2)
        img.fill(Qt.GlobalColor.white)
        s.render(img)
        s.deleteLater()
        return img

    def _enregistrer_image(self):
        chemin, _ = QFileDialog.getSaveFileName(self, "Enregistrer le schéma du circuit",
                                                str(Path.home() / "schema_circuit.png"), "Image PNG (*.png)")
        if not chemin:
            return
        if not chemin.lower().endswith(".png"):
            chemin += ".png"
        if not self.image(self.c_blanc.isChecked()).save(chemin, "PNG"):
            QMessageBox.warning(self, "Schéma", "Échec de l'enregistrement de l'image.")


class DialogueMateriel(QDialog):
    """Liste du matériel du circuit : à copier, ou à enregistrer en texte ou en tableau pour Excel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Matériel du circuit")
        self.resize(720, 420)
        self.lignes: list = []
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Qté", "Article", "Détail"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        note = QLabel("Les résistances sont calculées pour la carte choisie. Vérifie les références sur les "
                      "fiches techniques avant de commander.", wordWrap=True)
        note.setObjectName("discret")
        b_copier = QPushButton("Copier")
        b_copier.clicked.connect(self._copier)
        b_enr = QPushButton("Enregistrer…")
        b_enr.clicked.connect(self._enregistrer)
        b_fermer = QPushButton("Fermer")
        b_fermer.clicked.connect(self.close)
        bas = QHBoxLayout()
        bas.addWidget(note, 1)
        bas.addWidget(b_copier)
        bas.addWidget(b_enr)
        bas.addWidget(b_fermer)
        v = QVBoxLayout(self)
        v.addWidget(self.table, 1)
        v.addLayout(bas)

    def maj(self, lignes: list):
        if lignes == self.lignes:
            return
        self.lignes = lignes
        self.table.setRowCount(len(lignes))
        for r, (q, a, d) in enumerate(lignes):
            for col, x in enumerate((str(q), a, d)):
                item = QTableWidgetItem(x)
                if col == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(r, col, item)
        self.table.resizeColumnToContents(0)
        self.table.resizeColumnToContents(1)
        self.table.resizeRowsToContents()

    def _copier(self):
        QGuiApplication.clipboard().setText(C.materiel_texte(self.lignes))

    def _enregistrer(self):
        chemin, filtre = QFileDialog.getSaveFileName(self, "Enregistrer la liste du matériel",
                                                     str(Path.home() / "materiel_circuit"),
                                                     "Texte (*.txt);;Tableau pour Excel (*.csv)")
        if not chemin:
            return
        if chemin.lower().endswith(".csv") or (filtre.startswith("Tableau") and not chemin.lower().endswith(".txt")):
            chemin = chemin if chemin.lower().endswith(".csv") else chemin + ".csv"
            contenu = C.materiel_csv(self.lignes)
        else:
            chemin = chemin if chemin.lower().endswith(".txt") else chemin + ".txt"
            contenu = "Matériel du circuit\n\n" + C.materiel_texte(self.lignes) + "\n"
        try:
            Path(chemin).write_text(contenu, encoding="utf-8-sig")  # -sig : accents lisibles dans Excel
        except OSError as e:
            QMessageBox.warning(self, "Matériel", f"Échec de l'enregistrement : {e}")


class PanneauCircuit(QWidget):
    changement = Signal()
    bibliotheque = Signal(str)

    def __init__(self, fichiers_fn, theme_fn, fqbn_fn, reglages, parent=None):
        super().__init__(parent)
        self.fichiers_fn, self.theme_fn, self.fqbn_fn, self.reglages = fichiers_fn, theme_fn, fqbn_fn, reglages
        self.dossier = None
        self.circuit = {"version": 1, "composants": []}
        self.fqbn = ""
        self.cc = C.carte_circuit("")
        self.lecture = C.Lecture({}, {}, "")
        self.remarques: list = []
        self._empreinte = None
        self._requete = None
        self.grand: DialogueSchema | None = None
        self.materiel: DialogueMateriel | None = None
        self.cartes: list[CarteComposant] = []

        self.saisie = QLineEdit(placeholderText="Ajouter un composant : HC-SR04, servo, écran OLED, DHT22…",
                                clearButtonEnabled=True)
        noms = sorted({f["court"] for f in K.CATALOGUE} | {f["nom"] for f in K.CATALOGUE})
        self.completeur = QCompleter(QStringListModel(noms), self)
        self.completeur.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completeur.setFilterMode(Qt.MatchFlag.MatchContains)
        self.saisie.setCompleter(self.completeur)
        self.saisie.returnPressed.connect(self._ajouter_saisie)
        self.completeur.activated.connect(lambda _: QTimer.singleShot(0, self._ajouter_saisie))
        b_aj = QPushButton("Ajouter")
        b_aj.clicked.connect(self._ajouter_saisie)
        ligne = QHBoxLayout()
        ligne.addWidget(self.saisie, 1)
        ligne.addWidget(b_aj)

        self.propositions = QWidget()
        self.l_prop = QHBoxLayout(self.propositions)
        self.l_prop.setContentsMargins(0, 0, 0, 0)
        self.propositions.hide()

        self.etat = QLabel(wordWrap=True)
        self.etat.setObjectName("discret")
        self.etat.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.alertes = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.alertes.setObjectName("alertesCircuit")
        self.alertes.hide()

        self.ligne_ext = he = _LigneSouple()
        self.tension_ext = _Tension(minimum=0.0, maximum=C.TENSION_EXT[1], singleStep=0.5, decimals=1, suffix=" V")
        self.tension_ext.setLocale(QLocale(QLocale.Language.French, QLocale.Country.France))  # « 12,0 V »
        self.tension_ext.setSpecialValueText("à indiquer")
        self.tension_ext.setToolTip("Tension de l'alimentation externe (+ et −) : chaque composant branché dessus "
                                    "est contrôlé avec elle.\nExemples : 4 piles AA = 6 V, pile 9 V, bloc secteur "
                                    "12 V. Lis l'étiquette de ton alimentation.")
        self.tension_ext.valueChanged.connect(self._tension_changee)
        aide_ext = QLabel("4 piles AA = 6 V · pile 9 V · bloc 12 V", wordWrap=True)
        aide_ext.setObjectName("discret")
        he.addWidget(QLabel("Alim externe :"))
        he.addWidget(self.tension_ext)
        he.addWidget(aide_ext, 1)
        self.ligne_ext.hide()

        # alimentation de la carte elle-même (USB, jack/Vin, broche 5V, ou l'alim externe du circuit)
        self.ligne_alim = ha = _LigneSouple()
        self.mode_alim = _Liste(infobulle=False)
        self.mode_alim.setMinimumContentsLength(12)
        self.mode_alim.setToolTip("Par où la carte reçoit son alimentation : sa tension est contrôlée selon la carte.")
        self.mode_alim.currentIndexChanged.connect(self._mode_alim_change)
        self.tension_carte = _Tension(minimum=0.0, maximum=C.TENSION_EXT[1], singleStep=0.5, decimals=1, suffix=" V")
        self.tension_carte.setLocale(QLocale(QLocale.Language.French, QLocale.Country.France))
        self.tension_carte.setSpecialValueText("à indiquer")
        self.tension_carte.setToolTip("Tension branchée sur la carte : lis l'étiquette du bloc secteur ou compte "
                                      "les piles (pile 9 V, 6 piles AA = 9 V…).")
        self.tension_carte.valueChanged.connect(self._tension_carte_changee)
        self.aide_alim = QLabel(wordWrap=True)
        self.aide_alim.setObjectName("discret")
        ha.addWidget(QLabel("Carte alimentée par :"))
        ha.addWidget(self.mode_alim)
        ha.addWidget(self.tension_carte)
        ha.addWidget(self.aide_alim, 1)
        self.ligne_alim.hide()
        self._modes_carte = None

        self.schema = Schema()
        self.schema.activer_survol()
        self.schema.clic_composant.connect(self.montrer_composant)
        self.b_grand = QPushButton("⤢ Grand format")
        self.b_grand.clicked.connect(self._grand_format)
        self.b_materiel = QPushButton("☰ Matériel")
        self.b_materiel.setToolTip("Liste de ce qu'il faut pour câbler ce circuit (à copier ou enregistrer)")
        self.b_materiel.clicked.connect(self._materiel)
        barre = QHBoxLayout()
        self.resume = QLabel(wordWrap=True)
        self.resume.setObjectName("discret")
        barre.addWidget(self.resume, 1)
        barre.addWidget(self.b_materiel)
        barre.addWidget(self.b_grand)

        self.vide = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.vide.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.chips = QWidget()
        hc = QHBoxLayout(self.chips)
        hc.setContentsMargins(0, 0, 0, 0)
        for i in SUGGESTIONS[:5]:
            b = QPushButton(K.PAR_ID[i]["court"])
            b.clicked.connect(lambda _, i=i: self.ajouter(K.PAR_ID[i]))
            hc.addWidget(b)
        hc.addStretch()

        self.liste = QVBoxLayout()
        self.liste.setSpacing(10)
        contenu = QWidget()
        vc = QVBoxLayout(contenu)
        vc.setContentsMargins(0, 0, 4, 0)
        vc.addWidget(self.vide)
        vc.addWidget(self.chips)
        vc.addWidget(self.alertes)
        vc.addWidget(self.ligne_alim)
        vc.addWidget(self.ligne_ext)
        vc.addLayout(barre)
        vc.addWidget(self.schema)
        vc.addLayout(self.liste)
        vc.addStretch()
        self.zone = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        self.zone.setWidget(contenu)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        v.addLayout(ligne)
        v.addWidget(self.propositions)
        v.addWidget(self.etat)
        v.addWidget(self.zone, 1)

        self.minuteur = QTimer(self, interval=700, timeout=self.rafraichir)
        self.minuteur.start()
        self._reconstruire()

    # ------------------------------------------------------------------ projet et carte
    def definir_projet(self, dossier):
        self.dossier = dossier
        self.circuit = C.charger(dossier) if dossier else {"version": 1, "composants": []}
        self._empreinte = None
        self._reconstruire()

    def definir_theme(self, t):
        self._empreinte = None
        self._reconstruire()

    # ------------------------------------------------------------------ ajout
    def ajouter(self, fiche: dict):
        if not self.dossier:
            QMessageBox.information(self, "Circuit", "Ouvre d'abord un projet.")
            return
        C.ajouter(self.circuit, fiche)
        self.saisie.clear()
        self.propositions.hide()
        self.etat.clear()
        self._enregistrer()
        self._reconstruire()
        QTimer.singleShot(50, lambda: self.zone.verticalScrollBar().setValue(self.zone.verticalScrollBar().maximum()))

    def _ajouter_saisie(self):
        texte = self.saisie.text().strip()
        if not texte:
            return
        fiche = K.trouver(texte)
        if fiche:
            self.ajouter(fiche)
            return
        self._proposer(texte)

    def _proposer(self, texte):
        while self.l_prop.count():
            w = self.l_prop.takeAt(0).widget()
            if w:
                w.deleteLater()
        res = K.chercher(texte, 4)
        if res:
            self.l_prop.addWidget(QLabel("Tu voulais dire :"))
            for _, f in res:
                b = QPushButton(f["court"], toolTip=f["nom"])
                b.clicked.connect(lambda _, f=f: self.ajouter(f))
                self.l_prop.addWidget(b)
        b = QPushButton(f"✦ Demander à Claude la fiche de « {texte[:30]} »")
        b.setToolTip("Claude propose les broches et les recommandations ; la fiche reste marquée « à vérifier ».")
        b.clicked.connect(lambda: self._demander_claude(texte))
        self.l_prop.addWidget(b)
        self.l_prop.addStretch()
        self.propositions.show()

    # ------------------------------------------------------------------ fiche par Claude
    def _demander_claude(self, nom):
        from .assistant import MODELE_DEFAUT, Requete, lire_cle
        cle = lire_cle()
        if not cle:
            QMessageBox.information(self, "Fiche par Claude",
                                    "Il faut une clé API Anthropic : Outils > Paramètres. Les composants du "
                                    "catalogue, eux, fonctionnent sans clé.")
            return
        if self._requete and self._requete.isRunning():
            return
        self._tampon = ""
        self.etat.setText(f"Claude rédige la fiche de « {nom} »…")
        self.propositions.hide()
        modele = self.reglages.value("modele", MODELE_DEFAUT) if self.reglages else MODELE_DEFAUT
        self._requete = Requete(cle, modele, K.SYSTEME_FICHE,
                                [{"role": "user", "content": f"Composant : {nom[:120]}"}], self)
        self._requete.morceau.connect(lambda m: setattr(self, "_tampon", self._tampon + m))
        self._requete.fini.connect(lambda: self._fiche_recue(nom))
        self._requete.erreur.connect(lambda e: self.etat.setText(e))
        self._requete.start()

    def _fiche_recue(self, nom):
        m = re.search(r"\{.*\}", self._tampon, re.S)
        try:
            d = json.loads(m.group()) if m else None
            if isinstance(d, dict) and d.get("erreur"):
                self.etat.setText(f"Claude ne connaît pas de composant nommé « {nom} ». Vérifie l'orthographe "
                                  "ou la référence exacte (souvent écrite sur la puce).")
                return
            fiche = K.valider_fiche(d)
        except (ValueError, TypeError):
            self.etat.setText("La réponse de Claude n'a pas pu être lue. Réessaie dans un instant.")
            return
        self.etat.setText("")
        self.ajouter(fiche)

    # ------------------------------------------------------------------ mise à jour
    def _enregistrer(self):
        if self.dossier:
            try:
                C.enregistrer(self.dossier, self.circuit)
            except OSError as e:
                self.etat.setText(f"Impossible d'enregistrer le circuit : {e}")
        self._empreinte = None
        self.changement.emit()

    def _retirer(self, uid):
        comp = next((c for c in self.circuit["composants"] if c["uid"] == uid), None)
        if comp and QMessageBox.question(self, "Retirer", f"Retirer « {comp['nom']} » du circuit ?") == \
                QMessageBox.StandardButton.Yes:
            self.circuit["composants"].remove(comp)
            self._enregistrer()
            self._reconstruire()

    def _tension_changee(self, v):
        if v < C.TENSION_EXT[0]:
            self.circuit.pop("ext_tension", None)
        else:
            self.circuit["ext_tension"] = round(v, 1)
        self._modifie()

    def _mode_alim_change(self, _):
        mode = self.mode_alim.currentData() or "usb"
        if mode == C.mode_alim(self.circuit):
            return
        if mode == "usb":
            self.circuit.pop("carte_alim", None)
        else:
            self.circuit["carte_alim"] = {"mode": mode}  # nouvelle broche : sa tension est à indiquer à nouveau
        self._modifie()

    def _tension_carte_changee(self, v):
        a = self.circuit.get("carte_alim")
        if not a:
            return
        if v < C.TENSION_EXT[0]:
            a.pop("tension", None)
        else:
            a["tension"] = round(v, 1)
        self._modifie()

    def _maj_alim(self, vide):
        """Ligne « Carte alimentée par » : choix possibles selon la carte, tension et plage conseillée."""
        self.ligne_alim.setVisible(not vide and bool(self.cc["c"]))
        if not self.cc["c"]:
            return
        modes = [m for m in C.ALIM_CARTE if not (m == "5v" and self.cc["c"].get("gpio"))]
        mode = C.mode_alim(self.circuit)
        self.mode_alim.blockSignals(True)
        if modes != self._modes_carte or self.mode_alim.property("carte") != self.cc["nom"]:
            self._modes_carte = modes
            self.mode_alim.setProperty("carte", self.cc["nom"])
            self.mode_alim.clear()
            for m in modes:
                lib = C.ALIM_CARTE[m]
                if m == "vin":
                    lib = C.broche_alim("vin", self.cc)[:1].upper() + C.broche_alim("vin", self.cc)[1:]
                elif m == "5v":
                    lib = f"Broche {C.broche_alim('5v', self.cc)} (tension déjà régulée)"
                elif m == "ext":
                    lib = f"Alim externe du circuit, sur {C.broche_alim('ext', self.cc)}"
                self.mode_alim.addItem(lib, m)
        self.mode_alim.setCurrentIndex(max(0, self.mode_alim.findData(mode)))
        self.mode_alim.blockSignals(False)
        self.tension_carte.setVisible(mode in ("vin", "5v"))
        self.tension_carte.blockSignals(True)
        self.tension_carte.setValue((self.circuit.get("carte_alim") or {}).get("tension") or 0.0)
        self.tension_carte.blockSignals(False)
        lim = C.limites_alim(mode, self.cc)
        if mode == "usb":
            self.aide_alim.setText("5 V du PC, 500 mA au plus")
        elif mode == "ext":
            self.aide_alim.setText("tension indiquée ci-dessous")
        elif lim:
            self.aide_alim.setText(f"conseillé {C._v(lim[0])} à {C._v(lim[1])}"
                                   + (f", jamais plus de {C._v(lim[2])}" if lim[2] > lim[1] else ""))
        else:
            self.aide_alim.setText("")

    def montrer_composant(self, uid):
        """Clic sur un composant du schéma : sa fiche défile à l'écran et clignote."""
        carte = next((c for c in self.cartes if c.comp["uid"] == uid), None)
        if not carte:
            return
        self.zone.ensureWidgetVisible(carte, 0, 12)
        carte.clignoter()

    def _modifie(self):
        self._enregistrer()
        QTimer.singleShot(0, lambda: self.rafraichir(force=True))

    def _reconstruire(self):
        t = self.theme_fn()
        defil = self.zone.verticalScrollBar().value()
        for c in self.cartes:
            c.setParent(None)
            c.deleteLater()
        self.cartes = []
        for comp in self.circuit["composants"]:
            carte = CarteComposant(comp, t)
            carte.definir_niveau(None)
            carte.change.connect(self._modifie)
            carte.retirer.connect(self._retirer)
            carte.bibliotheque.connect(self.bibliotheque)
            self.liste.addWidget(carte)
            self.cartes.append(carte)
        self.alertes.setStyleSheet(f"#alertesCircuit {{ background:{t['surface']}; border:1px solid "
                                   f"{t['bordure']}; border-radius:8px; padding:8px; }}")
        self.rafraichir(force=True)
        QTimer.singleShot(0, lambda: self.zone.verticalScrollBar().setValue(defil))

    def rafraichir(self, force=False):
        if not self.isVisible() and not force:
            return
        fqbn = self.fqbn_fn() or ""
        if fqbn != self.fqbn:  # carte changée dans le panneau Carte
            self.fqbn, self.cc = fqbn, C.carte_circuit(fqbn)
        fichiers = self.fichiers_fn() if self.dossier else {}
        empreinte = hash((tuple(sorted(fichiers.items())), self.fqbn, json.dumps(self.circuit, sort_keys=True)))
        if empreinte == self._empreinte and not force:
            return
        self._empreinte = empreinte
        t = self.theme_fn()
        self.lecture = C.lire_code(fichiers, self.circuit, self.cc)
        self.remarques = C.verifier(self.circuit, self.lecture, self.cc)
        vide = not self.circuit["composants"]
        self.vide.setVisible(vide)
        self.chips.setVisible(vide and bool(self.dossier))
        self.schema.setVisible(not vide)
        self.b_grand.setVisible(not vide)
        self.b_materiel.setVisible(not vide)
        self.resume.setVisible(not vide)
        self.ligne_ext.setVisible(not vide and C.utilise_externe(self.circuit, self.lecture, self.cc))
        self.tension_ext.blockSignals(True)
        self.tension_ext.setValue(self.circuit.get("ext_tension") or 0.0)
        self.tension_ext.blockSignals(False)
        self._maj_alim(vide)
        self.saisie.setEnabled(bool(self.dossier))
        if not self.dossier:
            self.vide.setText(f"<span style='color:{t['texte2']}'>Ouvre un projet pour construire son circuit.</span>")
        elif vide:
            self.vide.setText(
                f"<p style='color:{t['texte']}; font-size:11pt'><b>Le circuit de ton projet, avant de brancher</b></p>"
                f"<p style='color:{t['texte2']}'>Ajoute les composants de ton montage par leur nom. Leurs broches "
                "sont reliées à la carte d'après ton code (tu peux les changer), puis tout est contrôlé : "
                "tensions, niveaux 3,3 V / 5 V, broches en double, adresses I2C, consommation.</p>"
                f"<p style='color:{t['texte3']}'>Pour commencer :</p>")
        if not vide:
            self.schema.definir(C.vers_montage(self.circuit, self.lecture, self.cc, compact=True), t)
            n = len(self.circuit["composants"])
            self.resume.setText(f"{n} composant{'s' if n > 1 else ''} · carte {self.cc['nom'] or 'non reconnue'}")
            if self.grand and self.grand.isVisible():
                self.grand.maj(C.vers_montage(self.circuit, self.lecture, self.cc), t)
        rang = {"grave": 0, "attention": 1, "info": 2}
        pire: dict[str, str] = {}
        for r in self.remarques:
            if r.uid and rang[r.niveau] < rang.get(pire.get(r.uid), 3):
                pire[r.uid] = r.niveau
        for carte in self.cartes:
            carte.maj(self.lecture, self.cc)
            carte.definir_niveau(pire.get(carte.comp["uid"]))
        if self.materiel and self.materiel.isVisible():
            self.materiel.maj(C.materiel(self.circuit, self.lecture, self.cc))
        self._afficher_remarques(t)

    def _afficher_remarques(self, t):
        if not self.remarques:
            ok = bool(self.circuit["composants"])
            self.alertes.setVisible(ok)
            self.alertes.setText(f"<span style='color:{t['succes']}'>✓ Aucun problème repéré dans le circuit.</span>")
            return
        couleurs = {"grave": t["erreur"], "attention": ORANGE, "info": t["texte2"]}
        signes = {"grave": "⚠", "attention": "!", "info": "•"}
        lignes = [f"<div style='margin:2px 0; color:{couleurs[r.niveau]}'>{signes[r.niveau]} "
                  f"{'<b>' if r.niveau == 'grave' else ''}{html.escape(r.texte)}{'</b>' if r.niveau == 'grave' else ''}"
                  "</div>" for r in self.remarques]
        self.alertes.setText("".join(lignes))
        self.alertes.show()

    def _grand_format(self):
        t = self.theme_fn()
        m = C.vers_montage(self.circuit, self.lecture, self.cc)
        if self.grand is None:
            self.grand = DialogueSchema(m, t, self)
            self.grand.clic_composant.connect(self.montrer_composant)
        else:
            self.grand.maj(m, t)
        self.grand.show()
        self.grand.raise_()

    def _materiel(self):
        lignes = C.materiel(self.circuit, self.lecture, self.cc)
        if self.materiel is None:
            self.materiel = DialogueMateriel(self)
        self.materiel.maj(lignes)
        self.materiel.show()
        self.materiel.raise_()

    # ------------------------------------------------------------------ pour le reste de l'appli
    def graves(self) -> list[str]:
        self.rafraichir(force=True)
        return [r.texte for r in self.remarques if r.niveau == "grave"]

    def texte(self) -> str:
        return C.texte(self.circuit, self.lecture, self.cc)

    def ajouter_ids(self, ids: list[str]):
        for i in ids:
            if i in K.PAR_ID:
                C.ajouter(self.circuit, K.PAR_ID[i])
        self._enregistrer()
        self._reconstruire()
