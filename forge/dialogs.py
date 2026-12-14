"""Boîtes de dialogue."""
import html as html_mod
import json
from pathlib import Path

import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QDialog, QDialogButtonBox,
                               QFileDialog, QFontComboBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QSpinBox, QTabWidget, QTextBrowser, QVBoxLayout, QWidget, QComboBox)

from .cli import URL_ESP32, URL_ESP8266
from . import animations
from . import theme as themes
from .project import nom_valide


def _boutons(dlg, valider_fn=None):
    b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    b.accepted.connect(valider_fn or dlg.accept)
    b.rejected.connect(dlg.reject)
    return b


class DialogueNom(QDialog):
    """Saisie d'un nom validé (projet ou en-tête)."""

    def __init__(self, titre, etiquette, parent=None, entete=False):
        super().__init__(parent)
        self.setWindowTitle(titre)
        self.nom = QLineEdit()
        self.erreur = QLabel(styleSheet="color:#ef4444")
        f = QFormLayout(self)
        f.addRow(etiquette, self.nom)
        self.desc = None
        self.avec_cpp = self.dans_src = None
        if entete:
            self.avec_cpp = QCheckBox("Créer aussi le fichier .cpp associé", checked=True)
            self.dans_src = QCheckBox("Placer dans le dossier src/")
            f.addRow(self.avec_cpp)
            f.addRow(self.dans_src)
        else:
            self.desc = QLineEdit()
            f.addRow("Description :", self.desc)
        f.addRow(self.erreur)
        f.addRow(_boutons(self, self._valider))
        self.nom.textChanged.connect(lambda: self.erreur.clear())

    def _valider(self):
        if not nom_valide(self.nom.text().strip()):
            self.erreur.setText("Lettres, chiffres et _ uniquement ; commence par une lettre.")
            return
        self.accept()


class DialogueParametres(QDialog):
    def __init__(self, reglages, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.setMinimumWidth(560)
        self.r = reglages
        self.cli = QLineEdit(reglages.value("cli", ""))
        self.racine = QLineEdit(reglages.value("racine", ""))
        self.urls = QPlainTextEdit("\n".join(reglages.value("urls", []) or []))
        self.urls.setFixedHeight(70)

        def ligne(champ, fn):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(champ, 1)
            b = QPushButton("…")
            b.clicked.connect(fn)
            h.addWidget(b)
            return w

        def choisir_cli():
            f, _ = QFileDialog.getOpenFileName(self, "arduino-cli", "", "arduino-cli (arduino-cli*)")
            if f:
                self.cli.setText(f)

        def choisir_racine():
            d = QFileDialog.getExistingDirectory(self, "Dossier des projets")
            if d:
                self.racine.setText(d)

        def ajouter_esp():
            actuelles = self.urls.toPlainText().split()
            for u in (URL_ESP32, URL_ESP8266):
                if u not in actuelles:
                    actuelles.append(u)
            self.urls.setPlainText("\n".join(actuelles))

        btn_esp = QPushButton("Ajouter ESP32 / ESP8266 (index officiels)")
        btn_esp.clicked.connect(ajouter_esp)
        f = QFormLayout(self)
        f.addRow("arduino-cli :", ligne(self.cli, choisir_cli))
        f.addRow(QLabel("<small>Vide = recherche automatique dans le PATH "
                        "(installation : <code>winget install ArduinoSA.CLI</code>)</small>"))
        f.addRow("Dossier des projets :", ligne(self.racine, choisir_racine))
        f.addRow(QLabel("<small>Astuce iPhone : choisis un dossier dans iCloud Drive pour voir "
                        "tes projets dans l'app Fichiers.</small>"))
        f.addRow("URLs de cartes\nsupplémentaires :", self.urls)
        f.addRow("", btn_esp)
        from .assistant import lire_cle
        self.cle = QLineEdit(echoMode=QLineEdit.EchoMode.Password,
                             placeholderText="clé enregistrée ✓" if lire_cle() else "sk-ant-…")
        f.addRow("Clé API Anthropic :", self.cle)
        f.addRow(QLabel("<small>Pour l'assistant Claude. Créée sur console.anthropic.com ; stockée dans le "
                        "Gestionnaire d'identifiants de Windows, jamais en clair.</small>", wordWrap=True))
        f.addRow(_boutons(self, self._ok))
        # option personnelle cachée (développeur) : pas proposée aux autres utilisateurs
        QShortcut(QKeySequence("Ctrl+Alt+Shift+C"), self, activated=self._mode_perso)

    def _mode_perso(self):
        from .assistant import claude_code_autorise
        actif = claude_code_autorise(self.r)
        rep = QMessageBox.question(
            self, "Mode personnel",
            ("Désactiver" if actif else "Activer") + " le mode personnel « Mon compte Claude (Claude Code) » "
            "sur ce PC ?\n\nRéservé à ton usage personnel avec ton propre abonnement : Anthropic n'autorise pas "
            "une appli distribuée à proposer ce mode aux autres utilisateurs.")
        if rep != QMessageBox.StandardButton.Yes:
            return
        self.r.setValue("perso/claude_code", not actif)
        assistant = getattr(self.parent(), "assistant", None)
        if assistant is not None:
            assistant.definir_mode_perso(not actif)

    def _ok(self):
        self.r.setValue("cli", self.cli.text().strip())
        self.r.setValue("racine", self.racine.text().strip())
        self.r.setValue("urls", [u for u in self.urls.toPlainText().split() if u.startswith("https://")])
        if self.cle.text().strip():
            from .assistant import ecrire_cle
            if not ecrire_cle(self.cle.text().strip()):
                QMessageBox.information(self, "Clé API", "Le coffre d'identifiants est indisponible : "
                                        "la clé est gardée seulement jusqu'à la fermeture de l'appli.")
        self.accept()


class DialogueTeleversement(QDialog):
    """Récapitulatif + vérifications avant d'écrire dans la carte."""

    def __init__(self, projet, fqbn, nom_carte, port, alerte="", parent=None, broches=()):
        super().__init__(parent)
        self.setWindowTitle("Confirmer le téléversement")
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"<b>Projet :</b> {projet}<br><b>Carte :</b> {nom_carte} "
                           f"<code>({fqbn})</code><br><b>Port :</b> {port}"))
        if alerte:
            a = QLabel(alerte, wordWrap=True)
            a.setStyleSheet("background:#7f1d1d;color:white;padding:8px;border-radius:4px")
            v.addWidget(a)
        if broches:  # remarques du contrôle des broches qui touchent au matériel
            b = QLabel("<b>⚠ Contrôle des broches</b><br>" + "<br>".join("• " + html_mod.escape(r) for r in broches),
                       wordWrap=True, textFormat=Qt.TextFormat.RichText)
            b.setStyleSheet("background:#78350f;color:white;padding:8px;border-radius:4px")
            b.setMaximumWidth(560)
            v.addWidget(b)
        self.cases = [
            QCheckBox("Le câblage est vérifié (pas de court-circuit, polarités respectées)"),
            QCheckBox("Aucune broche n'est reliée à une tension supérieure à celle de la carte (5 V ou 3,3 V)"),
            QCheckBox("L'alimentation externe éventuelle est adaptée et les moteurs/charges sont sécurisés"),
        ]
        if alerte:
            self.cases.append(QCheckBox("Je confirme vouloir téléverser malgré cette différence"))
        if broches:
            self.cases.append(QCheckBox("J'ai vérifié ces broches sur mon montage"))
        for c in self.cases:
            v.addWidget(c)
            c.toggled.connect(self._maj)
        self.memoriser = QCheckBox("Même montage : ne plus demander pour ce projet jusqu'à la fermeture")
        if not alerte and not broches:
            v.addWidget(self.memoriser)
        self.boutons = _boutons(self)
        self.boutons.button(QDialogButtonBox.StandardButton.Ok).setText("Téléverser")
        v.addWidget(self.boutons)
        self._maj()

    def _maj(self):
        self.boutons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            all(c.isChecked() for c in self.cases))


def apercu_theme(t: dict, l=168, h=104) -> QPixmap:
    """Miniature d'un thème : barre, panneau latéral, code coloré, bouton d'accent."""
    pm = QPixmap(l, h)
    pm.fill(QColor(t["fond"]))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t["bordure"]))
    p.drawRect(0, 18, l, 1)
    p.setBrush(QColor(t["accent"]))
    p.drawRoundedRect(l - 40, 5, 32, 9, 4, 4)
    for i, w in enumerate((22, 30, 18)):
        p.setBrush(QColor(t["texte3"]))
        p.drawRoundedRect(8, 28 + i * 12, w, 5, 2, 2)
    p.setBrush(QColor(t["editeur"]))
    p.drawRect(44, 19, l - 44, h - 19)
    lignes = [[("mot", 18), ("arduino", 26)], [("prepro", 30), ("chaine", 34)],
              [("mot", 14), ("texte", 22), ("nombre", 10)], [("comment", 50)],
              [("arduino", 24), ("chaine", 28)], [("mot", 20), ("texte", 30)]]
    for i, ligne in enumerate(lignes):
        x = 56 + (10 if i in (2, 4) else 0)
        for cle, w in ligne:
            p.setBrush(QColor(t[cle]))
            p.drawRoundedRect(x, 28 + i * 12, w, 5, 2, 2)
            x += w + 5
    p.end()
    return pm


class DialogueApparence(QDialog):
    """Thème, explorateur et police, appliqués en direct (Annuler = retour à l'état initial)."""

    def __init__(self, reglages, appliquer_fn, design_actuel, parent=None):
        super().__init__(parent)
        from .explorer import DESIGNS
        self.setWindowTitle("Apparence")
        self.r = reglages
        self.appliquer_fn = appliquer_fn
        self.initial = (themes.nom_theme(reglages.value("theme", themes.DEFAUT)),
                        int(reglages.value("police", 11)), reglages.value("police_famille", ""), design_actuel)

        self.liste = QListWidget(viewMode=QListWidget.ViewMode.IconMode, movement=QListWidget.Movement.Static,
                                 resizeMode=QListWidget.ResizeMode.Adjust, spacing=10)
        self.liste.setIconSize(QSize(168, 104))
        self.liste.setFixedHeight(316)
        self.liste.setMinimumWidth(640)
        self._remplir(self.initial[0])

        b_perso = QPushButton("Personnaliser les couleurs…")
        b_perso.clicked.connect(self._personnaliser)
        self.b_suppr = QPushButton("Supprimer ce thème")
        self.b_suppr.clicked.connect(self._supprimer)
        ligne = QHBoxLayout()
        ligne.addWidget(b_perso)
        ligne.addWidget(self.b_suppr)
        ligne.addStretch()

        # designs de l'explorateur
        self.designs = QButtonGroup(self)
        grille = QHBoxLayout()
        for cle, (nom, desc) in DESIGNS.items():
            rb = QRadioButton(nom)
            rb.setToolTip(desc)
            rb.setChecked(cle == design_actuel)
            rb.setProperty("cle", cle)
            self.designs.addButton(rb)
            bloc = QVBoxLayout()
            bloc.addWidget(rb)
            bloc.addWidget(QLabel(desc, objectName="discret", wordWrap=True))
            grille.addLayout(bloc, 1)
        self.designs.buttonToggled.connect(lambda *_: self._apercu())

        from . import polices
        # polices du code : choix soignés (embarquées) + toutes celles du PC si on le souhaite
        self.police = QComboBox()
        for famille, libelle in polices.POLICES_CODE:
            if polices.disponible(famille):
                self.police.addItem(libelle, famille)
                self.police.setItemData(self.police.count() - 1, QFont(polices.code(famille), 11),
                                        Qt.ItemDataRole.FontRole)
        self.police.addItem("Autre police installée sur le PC…", "__autre__")
        self.police_autre = QFontComboBox(fontFilters=QFontComboBox.FontFilter.MonospacedFonts)
        i = self.police.findData(self.initial[2] or "")
        if i < 0:
            i = self.police.findData("__autre__")
            self.police_autre.setCurrentFont(QFont(self.initial[2]))
        self.police.setCurrentIndex(i)
        self.police_autre.setVisible(self.police.currentData() == "__autre__")
        self.police.currentIndexChanged.connect(
            lambda: (self.police_autre.setVisible(self.police.currentData() == "__autre__"), self._apercu()))
        self.police_autre.currentFontChanged.connect(lambda *_: self._apercu())
        # police de l'interface et ligatures (appliquées en direct, annulées avec « Annuler »)
        self.interface_init = reglages.value("police_interface", "")
        self.ligatures_init = polices.LIGATURES
        self.police_ui = QComboBox()
        for famille, libelle in polices.POLICES_INTERFACE:
            if polices.disponible(famille):
                self.police_ui.addItem(libelle, famille)
                self.police_ui.setItemData(self.police_ui.count() - 1, QFont(famille or self.font().family(), 10),
                                           Qt.ItemDataRole.FontRole)
        self.police_ui.setCurrentIndex(max(0, self.police_ui.findData(self.interface_init)))
        self.police_ui.currentIndexChanged.connect(
            lambda: polices.appliquer_interface(QApplication.instance(), self.police_ui.currentData()))
        self.ligatures = QCheckBox("Ligatures du code (!= devient ≠, -> devient →)", checked=polices.LIGATURES)
        self.ligatures.setToolTip("Seulement avec Cascadia Code, JetBrains Mono et Fira Code ; le texte enregistré "
                                  "ne change pas.")
        self.ligatures.toggled.connect(lambda v: (setattr(polices, "LIGATURES", v), self._apercu()))
        self.taille = QSpinBox(minimum=7, maximum=32, value=self.initial[1], suffix=" pt")
        self.anim = QComboBox()
        for cle, (nom, _) in animations.NIVEAUX.items():
            self.anim.addItem(nom, cle)
        self.anim_initial = reglages.value("animations", "completes")
        self.anim.setCurrentIndex(max(0, self.anim.findData(self.anim_initial)))
        self.anim.currentIndexChanged.connect(
            lambda: animations.definir(self.anim.currentData(), themes.get(self._cle())))
        f = QFormLayout()
        f.addRow("Police du code :", self.police)
        f.addRow("", self.police_autre)
        f.addRow("Taille du code :", self.taille)
        f.addRow("", self.ligatures)
        f.addRow("Police de l'interface :", self.police_ui)
        f.addRow("Animations :", self.anim)
        self.anim_init = (reglages.value("transition", "theme"), reglages.value("amplitude", "normale"),
                          str(reglages.value("ondes_clic", True)).lower() != "false")
        self.profil = QComboBox()
        for cle, nom in animations.PROFILS.items():
            self.profil.addItem(nom, cle)
        self.profil.setCurrentIndex(max(0, self.profil.findData(self.anim_init[0])))
        self.amplitude = QComboBox()
        for cle, (nom, _) in animations.AMPLITUDES.items():
            self.amplitude.addItem(nom, cle)
        self.amplitude.setCurrentIndex(max(0, self.amplitude.findData(self.anim_init[1])))
        self.ondes = QCheckBox("Petite onde au clic sur les boutons et onglets", checked=self.anim_init[2])
        essayer = QPushButton("▶ Essayer", autoDefault=False)
        essayer.setToolTip("Rejoue la transition sur cette fenêtre")
        essayer.clicked.connect(self._essayer_transition)
        ligne_t = QHBoxLayout()
        ligne_t.addWidget(self.profil, 1)
        ligne_t.addWidget(essayer)
        for w in (self.profil, self.amplitude):
            w.currentIndexChanged.connect(self._maj_transitions)
        self.ondes.toggled.connect(self._maj_transitions)
        f.addRow("Transitions :", ligne_t)
        f.addRow("Amplitude :", self.amplitude)
        f.addRow("", self.ondes)
        from . import editor
        self.paires_initial = editor.PAIRES_AUTO
        self.paires = QCheckBox("Fermer automatiquement ( ) [ ] { } et les guillemets", checked=editor.PAIRES_AUTO)
        self.paires.toggled.connect(lambda v: setattr(editor, "PAIRES_AUTO", v))
        f.addRow("", self.paires)
        self.guides_initial = editor.GUIDES
        self.guides = QCheckBox("Guides d'indentation et accolade correspondante en couleur", checked=editor.GUIDES)
        self.guides.toggled.connect(self._maj_guides)
        f.addRow("", self.guides)

        general = QWidget()
        v = QVBoxLayout(general)
        v.setContentsMargins(4, 12, 4, 4)
        v.setSpacing(10)
        v.addWidget(QLabel("THÈME", objectName="section"))
        v.addWidget(self.liste)
        v.addLayout(ligne)
        v.addSpacing(8)
        v.addWidget(QLabel("EXPLORATEUR DE PROJET", objectName="section"))
        v.addLayout(grille)
        v.addSpacing(8)
        v.addWidget(QLabel("ÉDITEUR", objectName="section"))
        v.addLayout(f)
        v.addStretch()

        self.presets_initiaux = dict(themes.PRESETS_ACTIFS)
        onglets = QTabWidget()
        onglets.addTab(general, "Général")
        onglets.addTab(self._page_presets(), "Couleurs du code")
        racine = QVBoxLayout(self)
        racine.setContentsMargins(20, 18, 20, 16)
        racine.addWidget(onglets)
        racine.addWidget(_boutons(self, self._valider))

        self.liste.currentItemChanged.connect(lambda *_: self._apercu())
        self.taille.valueChanged.connect(lambda *_: self._apercu())
        self._maj_boutons()

    def _remplir(self, selection):
        self.liste.blockSignals(True)
        self.liste.clear()
        for cle, t in themes.tous().items():
            genre = "perso" if cle.startswith("perso_") else ("sombre" if t["sombre"] else "clair")
            it = QListWidgetItem(QIcon(apercu_theme(t)), f"{t['titre']}  ·  {genre}")
            it.setData(Qt.ItemDataRole.UserRole, cle)
            it.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.liste.addItem(it)
            if cle == selection:
                self.liste.setCurrentItem(it)
        self.liste.blockSignals(False)

    def _cle(self):
        it = self.liste.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else self.initial[0]

    def _valeurs(self, cle=None):
        b = self.designs.checkedButton()
        return (cle or self._cle(), self.taille.value(), self._famille_code(),
                b.property("cle") if b else self.initial[3])

    def _famille_code(self) -> str:
        d = self.police.currentData()
        return self.police_autre.currentFont().family() if d == "__autre__" else (d or "")

    def _maj_boutons(self):
        self.b_suppr.setEnabled(self._cle().startswith("perso_"))

    def _apercu(self):
        self._maj_boutons()
        self.appliquer_fn(*self._valeurs())
        self._maj_apercu_code()

    def _personnaliser(self):
        d = DialogueCouleurs(self._cle(), lambda cle: self.appliquer_fn(*self._valeurs(cle)), self)
        if d.exec():
            self._remplir(d.cle)
        self._apercu()

    def _supprimer(self):
        cle = self._cle()
        if QMessageBox.question(self, "Supprimer", f"Supprimer le thème « {themes.get(cle)['titre']} » ?") \
                == QMessageBox.StandardButton.Yes:
            themes.supprimer_perso(cle)
            self._remplir(themes.DEFAUT)
            self._apercu()

    # --- presets par catégorie --------------------------------------------
    APERCU_CODE = ('#include <Wire.h>\n'
                   'const uint8_t PIN_LED = 13;   // broche de la LED\n'
                   'class Capteur { public: float lire(); };\n'
                   'Capteur capteur;\n'
                   'float seuil = 28.5;\n\n'
                   'void alerter(bool fort) {\n'
                   '  if (capteur.lire() > seuil) {\n'
                   '    digitalWrite(PIN_LED, HIGH);\n'
                   '    Serial.println("Trop chaud !");\n'
                   '  }\n'
                   '}')

    def _page_presets(self):
        from .editor import ColorationCpp
        page = QWidget()
        grille = QGridLayout()
        grille.setHorizontalSpacing(12)
        grille.setVerticalSpacing(6)
        self.combos_presets = {}
        for i, (cat, nom) in enumerate(themes.NOMS_CATEGORIES.items()):
            cb = QComboBox(iconSize=QSize(28, 16))
            cb.addItem("Couleur du thème", "")
            for pid, libelle, sombre, clair in themes.PRESETS[cat]:
                cb.addItem(QIcon(self._pastille(sombre, clair)), libelle, pid)
            cb.setCurrentIndex(max(0, cb.findData(themes.PRESETS_ACTIFS.get(cat, ""))))
            cb.currentIndexChanged.connect(self._maj_presets)
            self.combos_presets[cat] = cb
            grille.addWidget(QLabel(nom), i % 6, (i // 6) * 2)
            grille.addWidget(cb, i % 6, (i // 6) * 2 + 1)
        b_reset = QPushButton("Tout remettre aux couleurs du thème")
        b_reset.clicked.connect(lambda: [cb.setCurrentIndex(0) for cb in self.combos_presets.values()])

        self.apercu_code = QPlainTextEdit(self.APERCU_CODE, readOnly=True)
        self.apercu_code.setFixedHeight(262)
        self.coloration_apercu = ColorationCpp(self.apercu_code.document(), themes.get(self._cle()))
        self.coloration_apercu.definir_symboles({"PIN_LED": "constante", "Capteur": "classe", "capteur": "variable",
                                                 "seuil": "variable", "alerter": "fonction", "lire": "fonction",
                                                 "fort": "variable"})
        v = QVBoxLayout(page)
        v.setContentsMargins(4, 12, 4, 4)
        v.addWidget(QLabel("Chaque catégorie garde sa couleur quel que soit le thème choisi. "
                           "Pastille : version thème sombre | thème clair.", objectName="discret", wordWrap=True))
        v.addLayout(grille)
        v.addWidget(b_reset, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(QLabel("APERÇU", objectName="section"))
        v.addWidget(self.apercu_code)
        v.addStretch()
        self._maj_apercu_code()
        return page

    @staticmethod
    def _pastille(sombre, clair):
        pm = QPixmap(28, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1b1f27"))
        p.drawRoundedRect(0, 0, 14, 16, 3, 3)
        p.setBrush(QColor("#f5f5f2"))
        p.drawRoundedRect(14, 0, 14, 16, 3, 3)
        p.setBrush(QColor(sombre))
        p.drawEllipse(3, 4, 8, 8)
        p.setBrush(QColor(clair))
        p.drawEllipse(17, 4, 8, 8)
        p.end()
        return pm

    def _choix_presets(self):
        return {cat: cb.currentData() for cat, cb in self.combos_presets.items() if cb.currentData()}

    def _maj_presets(self):
        themes.definir_presets(self._choix_presets())
        self._apercu()

    def _maj_apercu_code(self):
        if not hasattr(self, "apercu_code"):
            return
        t = themes.get(self._cle())
        self.apercu_code.setStyleSheet(f"QPlainTextEdit {{ background:{t['editeur']}; color:{t['texte']};"
                                       f" border:1px solid {t['bordure']}; border-radius:6px; padding:6px; }}")
        from . import polices
        f = QFont(polices.code(self._famille_code()))
        f.setPointSize(self.taille.value())
        self.apercu_code.setFont(polices.regler(f))
        self.coloration_apercu.appliquer_theme(t)
        self.coloration_apercu.rehighlight()

    def _maj_transitions(self):
        animations.configurer(self.profil.currentData(), self.amplitude.currentData(), self.ondes.isChecked())

    def _essayer_transition(self):
        """Rejoue la transition choisie sur la fenêtre (depuis le bouton « Essayer »)."""
        onglets = self.findChild(QTabWidget)
        animations.transition(onglets, lambda: None, 1)

    def _valider(self):
        self.r.setValue("presets", json.dumps(self._choix_presets()))
        self.r.setValue("animations", self.anim.currentData())
        self.r.setValue("police_interface", self.police_ui.currentData())
        self.r.setValue("ligatures", self.ligatures.isChecked())
        self.r.setValue("transition", self.profil.currentData())
        self.r.setValue("amplitude", self.amplitude.currentData())
        self.r.setValue("ondes_clic", self.ondes.isChecked())
        self.r.setValue("paires_auto", self.paires.isChecked())
        self.r.setValue("guides_indent", self.guides.isChecked())
        self.accept()

    @staticmethod
    def _maj_guides(actif):
        """Guides d'indentation : appliqués tout de suite aux éditeurs ouverts (aperçu)."""
        from . import editor
        editor.GUIDES = actif
        for w in QApplication.allWidgets():
            if isinstance(w, editor.EditeurCode):
                w._surligner_ligne()
                w.viewport().update()

    def reject(self):
        themes.definir_presets(self.presets_initiaux)
        from . import editor
        editor.PAIRES_AUTO = self.paires_initial
        if editor.GUIDES != self.guides_initial:
            self._maj_guides(self.guides_initial)
        animations.definir(self.anim_initial, themes.get(self.initial[0]))
        animations.configurer(*self.anim_init)
        from . import polices
        polices.LIGATURES = self.ligatures_init
        polices.appliquer_interface(QApplication.instance(), self.interface_init)
        self.appliquer_fn(*self.initial)
        super().reject()


class DialogueCouleurs(QDialog):
    """Éditeur de thème : chaque couleur est réglable, avec aperçu en direct."""

    ACCENTS = ["#2dd4bf", "#8b9cff", "#f472b6", "#fb923c", "#facc15", "#4ade80", "#38bdf8", "#c4572b", "#00979d"]

    def __init__(self, base, apercu_fn, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Personnaliser les couleurs")
        self.apercu_fn = apercu_fn
        self.cle = base if base.startswith("perso_") else None  # modifier un perso, ou en créer un
        self.t = dict(themes.get(base, presets=False))
        if not self.cle:
            self.t["titre"] = f"{self.t['titre']} perso"
        self.boutons_c: dict[str, QPushButton] = {}

        self.nom = QLineEdit(self.t["titre"], maxLength=40)
        self.sombre = QCheckBox("Thème sombre", checked=self.t["sombre"])
        self.sombre.toggled.connect(lambda v: self._modifier("sombre", v))
        self.gras = QCheckBox("Mots-clés en gras", checked=self.t.get("mots_gras", True))
        self.gras.toggled.connect(lambda v: self._modifier("mots_gras", v))
        cases = QHBoxLayout()
        cases.addWidget(self.sombre)
        cases.addWidget(self.gras)
        cases.addStretch()
        haut = QFormLayout()
        haut.addRow("Nom :", self.nom)
        haut.addRow("", cases)

        # accents rapides
        rapides = QHBoxLayout()
        rapides.addWidget(QLabel("Accent rapide :"))
        for c in self.ACCENTS:
            b = QPushButton(objectName="pastille", fixedSize=QSize(24, 24), toolTip=c)
            b.setStyleSheet(f"background:{c}; border:2px solid transparent;")
            b.clicked.connect(lambda _=False, c=c: self._accent_rapide(c))
            rapides.addWidget(b)
        rapides.addStretch()

        # toutes les couleurs, par groupe
        contenu = QWidget()
        cv = QVBoxLayout(contenu)
        cv.setContentsMargins(0, 0, 8, 0)
        for titre, groupe in themes.GROUPES:
            cv.addWidget(QLabel(titre.upper(), objectName="section"))
            grille = QGridLayout()
            grille.setHorizontalSpacing(14)
            for i, (cle, nom) in enumerate(groupe):
                b = QPushButton(objectName="pastille", fixedSize=QSize(44, 22))
                b.clicked.connect(lambda _=False, k=cle, n=nom: self._choisir(k, n))
                self.boutons_c[cle] = b
                grille.addWidget(b, i // 2, (i % 2) * 2)
                grille.addWidget(QLabel(nom), i // 2, (i % 2) * 2 + 1)
            grille.setColumnStretch(1, 1)
            grille.setColumnStretch(3, 1)
            cv.addLayout(grille)
            cv.addSpacing(6)
        defil = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        defil.setWidget(contenu)
        defil.setMinimumSize(600, 380)
        defil.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        b_imp = QPushButton("Importer…")
        b_imp.clicked.connect(self._importer)
        b_exp = QPushButton("Exporter…")
        b_exp.clicked.connect(self._exporter)
        bas = QHBoxLayout()
        bas.addWidget(b_imp)
        bas.addWidget(b_exp)
        bas.addStretch()
        ok = _boutons(self, self._enregistrer)
        ok.button(QDialogButtonBox.StandardButton.Ok).setText("Enregistrer le thème")
        bas.addWidget(ok)

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 16, 20, 16)
        v.addLayout(haut)
        v.addLayout(rapides)
        v.addWidget(defil, 1)
        v.addLayout(bas)
        self._maj_pastilles()
        self.apercu_fn(themes.apercu(self.t))

    def _maj_pastilles(self):
        for cle, b in self.boutons_c.items():
            b.setStyleSheet(f"background:{self.t[cle]}; border:1px solid {self.t['texte3']};")
            b.setToolTip(self.t[cle])

    def _modifier(self, cle, valeur):
        self.t[cle] = valeur
        self._maj_pastilles()
        self.apercu_fn(themes.apercu(self.t))

    def _choisir(self, cle, nom):
        c = QColorDialog.getColor(QColor(self.t[cle]), self, nom)
        if c.isValid():
            self._modifier(cle, c.name())

    def _accent_rapide(self, c):
        self.t["badge_ino"] = c
        self._modifier("accent", c)

    def _importer(self):
        f, _ = QFileDialog.getOpenFileName(self, "Importer un thème", "", "Thème (*.json)")
        if not f:
            return
        try:
            data = json.loads(Path(f).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError
        except (OSError, ValueError):
            QMessageBox.warning(self, "Importer", "Ce fichier n'est pas un thème valide.")
            return
        self.t = themes.nettoyer(data, self.t)  # seules les couleurs valides sont reprises
        self.nom.setText(self.t["titre"])
        self.sombre.setChecked(self.t["sombre"])
        self.gras.setChecked(self.t.get("mots_gras", True))
        self._modifier("titre", self.t["titre"])

    def _exporter(self):
        f, _ = QFileDialog.getSaveFileName(self, "Exporter le thème", f"{self.nom.text() or 'theme'}.json",
                                           "Thème (*.json)")
        if f:
            data = {"titre": self.nom.text(), "sombre": self.t["sombre"], "mots_gras": self.t.get("mots_gras", True),
                    **{k: self.t[k] for k in themes.CLES}}
            Path(f).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _enregistrer(self):
        self.t["titre"] = self.nom.text().strip() or "Perso"
        self.cle = themes.sauver_perso(self.t, self.cle)
        self.accept()


def qr_pixmap(texte: str, taille=220, fond="#ffffff", encre="#000000") -> QPixmap | None:
    try:
        import qrcode
    except ImportError:
        return None
    q = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(texte)
    q.make(fit=True)
    m = q.get_matrix()
    pm = QPixmap(taille, taille)
    pm.fill(QColor(fond))
    p = QPainter(pm)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(encre))
    case = taille / len(m)
    for y, ligne in enumerate(m):
        for x, plein in enumerate(ligne):
            if plein:
                p.drawRect(int(x * case), int(y * case), int((x + 1) * case) - int(x * case),
                           int((y + 1) * case) - int(y * case))
    p.end()
    return pm


class DialogueIphone(QDialog):
    """Installer l'app Cuivre Studio sur l'écran d'accueil de l'iPhone."""

    def __init__(self, partage, reglages, activer_fn, parent=None):
        super().__init__(parent)
        self.setWindowTitle("App iPhone")
        self.partage, self.r, self.activer_fn = partage, reglages, activer_fn

        self.etat = QLabel()
        self.b_activer = QPushButton()
        self.b_activer.clicked.connect(self._basculer)
        self.auto = QCheckBox("Démarrer automatiquement avec Cuivre Studio",
                              checked=reglages.value("partage_auto", False, type=bool))
        self.auto.toggled.connect(lambda v: reglages.setValue("partage_auto", v))
        self.par_nom = QCheckBox("Utiliser le nom du PC (.local) plutôt que l'adresse IP",
                                 checked=reglages.value("partage_nom", False, type=bool))
        self.par_nom.toggled.connect(lambda v: (reglages.setValue("partage_nom", v), self._maj()))

        self.qr = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.qr.setFixedSize(236, 236)
        self.lien = QLabel(objectName="discret", wordWrap=True,
                           textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
        b_copier = QPushButton("Copier le lien")
        b_copier.clicked.connect(lambda: QApplication.clipboard().setText(self._url()))
        b_revoquer = QPushButton("Nouveau lien (révoque l'ancien)")
        b_revoquer.clicked.connect(self._revoquer)

        etapes = QLabel(
            "<b>Installer l'app (une seule fois)</b><ol style='margin-left:-20px'>"
            "<li>iPhone sur le même Wi-Fi que ce PC</li>"
            "<li>Scanne le QR code avec l'appareil photo, ouvre dans <b>Safari</b></li>"
            "<li>Suis la page : installe le certificat de ce PC, puis ouvre l'app et touche <b>Partager</b> → "
            "<b>Sur l'écran d'accueil</b></li></ol>"
            "L'icône <b>Cuivre</b> garde tes projets sur l'iPhone : ils restent lisibles <b>PC éteint</b>, "
            "jusqu'à la prochaine actualisation (↻ quand le PC est allumé).", wordWrap=True)
        conseils = QLabel(
            "• Le certificat ne vaut que pour les adresses de ton réseau local : il ne peut pas servir à lire "
            "tes autres sites. Sa clé reste sur ce PC.<br>"
            "• Pour que l'icône marche toujours, réserve une IP fixe à ce PC dans ta box "
            "(ou coche l'option .local).<br>"
            "• Lecture seule : rien ne peut être modifié ni téléversé depuis l'iPhone.",
            objectName="discret", wordWrap=True)

        gauche = QVBoxLayout()
        gauche.addWidget(self.qr)
        gauche.addWidget(self.lien)
        gauche.addWidget(b_copier)
        gauche.addStretch()
        droite = QVBoxLayout()
        ligne = QHBoxLayout()
        ligne.addWidget(self.etat, 1)
        ligne.addWidget(self.b_activer)
        droite.addLayout(ligne)
        droite.addWidget(self.auto)
        droite.addWidget(self.par_nom)
        droite.addSpacing(8)
        droite.addWidget(etapes)
        droite.addSpacing(6)
        droite.addWidget(conseils)
        droite.addStretch()
        droite.addWidget(b_revoquer, 0, Qt.AlignmentFlag.AlignLeft)
        h = QHBoxLayout()
        h.addLayout(gauche)
        h.addSpacing(16)
        h.addLayout(droite, 1)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.addLayout(h)
        fermer = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        fermer.rejected.connect(self.reject)
        v.addWidget(fermer)
        self.setMinimumWidth(720)
        self._maj()

    def _maj(self):
        actif = self.partage.actif
        t = themes.get(self.r.value("theme"))
        self.etat.setText(f"<b style='color:{t['succes'] if actif else t['texte2']}'>"
                          f"{'● App iPhone active' if actif else '○ App iPhone désactivée'}</b>")
        self.b_activer.setText("Désactiver" if actif else "Activer")
        url = self._url()
        pm = qr_pixmap(url) if actif else None
        if pm:
            self.qr.setPixmap(pm)
        else:
            self.qr.setText("Active l'app pour afficher le QR code" if not actif
                            else "Module qrcode manquant :\npip install qrcode")
        self.lien.setText(url if actif else "")

    def _url(self):
        return self.partage.url_installer(self.par_nom.isChecked())

    def _basculer(self):
        self.activer_fn(not self.partage.actif)
        self._maj()

    def _revoquer(self):
        if QMessageBox.question(self, "Nouveau lien", "L'ancien lien et l'icône déjà installée ne marcheront plus. "
                                "Il faudra rescanner le QR code. Continuer ?") == QMessageBox.StandardButton.Yes:
            self.partage.jeton = self.partage.nouveau_jeton()
            self.r.setValue("partage_jeton", self.partage.jeton)
            self._maj()


class DialogueModule(QDialog):
    """Nouveau module de la bibliothèque (ou nom d'un module importé)."""

    def __init__(self, titre, nom="", description="", avec_cpp=True, choix_cpp=True, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titre)
        self.nom = QLineEdit(nom, placeholderText="ex : Capteur, Moteur, Ecran")
        self.desc = QLineEdit(description, placeholderText="À quoi sert ce module ?")
        self.avec_cpp = QCheckBox("Créer aussi le fichier .cpp", checked=avec_cpp)
        self.erreur = QLabel(styleSheet="color:#ef4444")
        f = QFormLayout(self)
        f.addRow("Nom :", self.nom)
        f.addRow("Description :", self.desc)
        if choix_cpp:
            f.addRow("", self.avec_cpp)
        f.addRow(self.erreur)
        f.addRow(_boutons(self, self._valider))
        self.setMinimumWidth(420)

    def _valider(self):
        if not nom_valide(self.nom.text().strip()):
            self.erreur.setText("Lettres, chiffres et _ uniquement ; commence par une lettre.")
            return
        self.accept()


class DialogueAjoutModule(QDialog):
    """Confirmation avant de copier des fichiers dans le projet."""

    def __init__(self, titre, projet_nom, fichiers, parent=None):
        super().__init__(parent)
        self.setWindowTitle(titre)
        liste = "".join(f"<li><code>{html_mod.escape(Path(x).name)}</code></li>" for x in fichiers)
        info = QLabel(f"Copier dans <b>{html_mod.escape(projet_nom)}</b> :<ul>{liste}</ul>", wordWrap=True)
        self.dans_src = QCheckBox("Placer dans le dossier src/")
        entetes = [Path(x) for x in fichiers if Path(x).suffix in (".h", ".hpp")]
        self.inclure = QCheckBox(f"Ajouter #include \"{entetes[0].name}\" au programme principal"
                                 if entetes else "", checked=bool(entetes))
        self.inclure.setVisible(bool(entetes))
        note = QLabel("Une sauvegarde du projet est faite avant. Les fichiers copiés deviennent "
                      "indépendants de leur source.", objectName="discret", wordWrap=True)
        v = QVBoxLayout(self)
        for w in (info, self.dans_src, self.inclure, note):
            v.addWidget(w)
        b = _boutons(self)
        b.button(QDialogButtonBox.StandardButton.Ok).setText("Ajouter au projet")
        v.addWidget(b)
        self.setMinimumWidth(440)


# --------------------------------------------------------------------------
# Bienvenue, Nouveautés, À propos : mêmes en-tête et style, aux couleurs du thème
# --------------------------------------------------------------------------
def _logo(taille: int) -> QLabel:
    from .mise_a_jour import dossier_ressources
    l = QLabel()
    l.setPixmap(QIcon(str(dossier_ressources() / "cuivre.ico")).pixmap(taille, taille))
    return l


def _entete(titre: str, sous_titre: str, taille_logo=56) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(14)
    h.addWidget(_logo(taille_logo))
    bloc = QVBoxLayout()
    bloc.setSpacing(2)
    bloc.addWidget(QLabel(titre, objectName="grandTitre"))
    bloc.addWidget(QLabel(sous_titre, objectName="discret", wordWrap=True))
    h.addLayout(bloc, 1)
    return h


def lire_nouveautes() -> str:
    from .mise_a_jour import dossier_ressources
    for f in (dossier_ressources().parent / "NOUVEAUTES.md", dossier_ressources() / "NOUVEAUTES.md"):
        try:
            return f.read_text(encoding="utf-8")
        except OSError:
            continue
    return "Les notes de version sont introuvables."


class DialogueNouveautes(QDialog):
    """Notes de version, montrées une fois après chaque mise à jour (et dans Aide > Nouveautés)."""

    def __init__(self, parent=None):
        from . import NOM, __version__
        super().__init__(parent)
        self.setWindowTitle("Nouveautés")
        self.resize(680, 620)
        texte = QTextBrowser(openExternalLinks=True)
        md = re.sub(r"^## Nouveautés de la (\S+)", r"#### Version \1", lire_nouveautes(), flags=re.M)
        texte.setMarkdown(md)
        texte.document().setDocumentMargin(12)
        texte.setFrameShape(QFrame.Shape.NoFrame)
        ok = QPushButton("C'est noté", default=True)
        ok.clicked.connect(self.accept)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 16)
        v.setSpacing(14)
        v.addLayout(_entete(f"Quoi de neuf dans {NOM} {__version__}", "Les changements des dernières versions."))
        v.addWidget(texte, 1)
        v.addWidget(ok, 0, Qt.AlignmentFlag.AlignRight)


class DialogueBienvenue(QDialog):
    """Premier lancement : l'essentiel, et la vérification d'arduino-cli."""
    POINTS = [
        ("🛡", "Ta carte d'abord", "Le code est compilé et vérifié avant chaque envoi ; la carte et le port sont "
                                  "re-détectés et une liste de contrôle s'affiche avant d'écrire dans la carte."),
        ("💾", "Rien ne se perd", "Sauvegarde automatique avant chaque téléversement, corbeille pour les "
                                 "fichiers supprimés."),
        ("⚡", "Bien brancher", "Outils > Aide au montage : schémas, consignes de sécurité et vérification des "
                               "broches de ton projet."),
        ("✦", "Assistant Claude (facultatif)", "Avec ta propre clé API. Il propose, tu valides : rien n'est "
                                               "modifié, enregistré ou téléversé sans toi."),
        ("🔒", "Tes données restent chez toi", "Aucune statistique collectée. Seule la recherche de mises à jour "
                                              "contacte GitHub."),
    ]

    def __init__(self, cli_ok: bool, parent=None):
        from . import NOM
        super().__init__(parent)
        self.setWindowTitle(f"Bienvenue dans {NOM}")
        self.setMinimumWidth(600)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(12)
        v.addLayout(_entete(f"Bienvenue dans {NOM}", "Programmer tes cartes compatibles Arduino®, simplement "
                                                     "et en toute sécurité.", 64))
        for icone, titre, texte in self.POINTS:
            h = QHBoxLayout()
            h.setSpacing(12)
            i = QLabel(icone)
            i.setFixedWidth(26)
            i.setStyleSheet("font-size:17px;")
            h.addWidget(i, 0, Qt.AlignmentFlag.AlignTop)
            h.addWidget(QLabel(f"<b>{titre}</b><br><span>{texte}</span>", wordWrap=True), 1)
            v.addLayout(h)
        v.addWidget(QLabel("POUR COMMENCER", objectName="section"))
        if cli_ok:
            v.addWidget(QLabel("✔ arduino-cli est installé : tout est prêt.", wordWrap=True))
        else:
            v.addWidget(QLabel("arduino-cli (l'outil officiel qui compile et envoie le code) n'est pas encore "
                               "installé. Le bouton ouvre une fenêtre qui l'installe avec winget, l'installateur "
                               "de Windows ; relance ensuite l'appli.", wordWrap=True))
            b = QPushButton("Installer arduino-cli")
            b.clicked.connect(self._installer_cli)
            v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        go = QPushButton("Commencer", default=True)
        go.clicked.connect(self.accept)
        v.addWidget(go, 0, Qt.AlignmentFlag.AlignRight)

    def _installer_cli(self):
        import subprocess
        import sys
        if sys.platform != "win32":
            QMessageBox.information(self, "arduino-cli", "Installe arduino-cli depuis arduino.cc puis relance l'appli.")
            return
        try:  # fenêtre visible : l'utilisateur voit et accepte ce que fait winget
            subprocess.Popen(["winget", "install", "--id", "ArduinoSA.CLI", "-e", "--source", "winget"],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError:
            QMessageBox.information(self, "arduino-cli", "winget est introuvable : installe arduino-cli depuis "
                                    "arduino.cc (page « Arduino CLI »), puis relance l'appli.")


class DialogueAPropos(QDialog):
    def __init__(self, page_versions: str, parent=None):
        from . import NOM, __version__
        super().__init__(parent)
        self.setWindowTitle(f"À propos de {NOM}")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 18)
        v.setSpacing(12)
        v.addLayout(_entete(NOM, f"Version {__version__} · anciennement ArduForge Studio", 72))
        texte = QLabel(
            "Environnement de programmation en C++ pour cartes compatibles Arduino® et ESP.<br><br>"
            "<b>Confidentialité</b> — aucune statistique ni télémétrie. Connexions réseau : recherche de mises à "
            f"jour (<a href='{page_versions}'>page des versions</a>) et, seulement si tu l'utilises, l'API "
            "Anthropic pour l'assistant Claude.<br><br>"
            "<b>Composants tiers</b> — Qt / PySide6 (LGPL v3), Python (licence PSF), anthropic (MIT), keyring (MIT), "
            "qrcode (BSD), pycrdt (MIT), cryptography (Apache 2.0 / BSD) ; polices Cascadia Code, JetBrains Mono, "
            "Fira Code, IBM Plex, Inter (SIL OFL 1.1, textes dans le dossier polices). arduino-cli (GPL v3) est "
            "installé séparément et piloté tel quel.<br><br>"
            "<span style='font-size:11px'>Arduino® est une marque déposée d'Arduino SA. Cuivre Studio est un "
            "logiciel indépendant, ni affilié à Arduino, ni approuvé par Arduino.</span>",
            wordWrap=True, openExternalLinks=True, textFormat=Qt.TextFormat.RichText)
        v.addWidget(texte)
        nouveautes = QPushButton("Nouveautés")
        nouveautes.clicked.connect(lambda: DialogueNouveautes(self).exec())
        ok = QPushButton("Fermer", default=True)
        ok.clicked.connect(self.accept)
        h = QHBoxLayout()
        h.addWidget(nouveautes)
        h.addStretch()
        h.addWidget(ok)
        v.addLayout(h)
