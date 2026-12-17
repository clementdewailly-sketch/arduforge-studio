"""Fenêtre principale : panneaux déplaçables, éditeur à onglets, compilation et téléversement."""
import datetime
import html
import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import QRect, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QColor, QIcon, QDesktopServices, QFontDatabase, QKeySequence, QTextCharFormat,
                           QTextCursor)
from PySide6.QtSerialPort import QSerialPortInfo
from PySide6.QtWidgets import (QApplication, QComboBox, QCompleter, QDockWidget, QFileDialog, QFrame, QHBoxLayout,
                               QStackedWidget,
                               QInputDialog, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
                               QPushButton, QToolBar, QVBoxLayout, QWidget)

from . import NOM, __version__, animations, theme
from . import broches, dialogs, polices, secours, session
from . import session_ui as SessionUI
from .session import LiaisonEditeur
from .session_ui import PanneauSession
from . import mise_a_jour as maj
from . import bibliotheque as biblio
from .accueil import Accueil
from .assistant import DialogueDiff, PanneauAssistant
from .cli import ArduinoCli, Avancement, memoire, trouver_cli
from .dialogs import (DialogueAjoutModule, DialogueApparence, DialogueIphone, DialogueModule, DialogueNom,
                      DialogueParametres,
                      DialogueTeleversement)
from .editor import EditeurCode
from .jauges import SEUIL_RAM, JaugesMemoire
from .explorer import BarreContexte, Explorateur, ZoneOnglets, fichier_associe, icone_badge
from .raccourcis import PanneauRaccourcis
from .recherche import PanneauRecherche
from .project import ErreurProjet, Projet, lister_projets, nom_valide
from .serial_monitor import MoniteurSerie, vitesse_serie
from .share_server import ServeurPartage

RE_ERREUR = re.compile(r"((?:[A-Za-z]:)?[^:\n]+\.(?:ino|h|hpp|cpp|c)):(\d+):(?:\d+:)?\s*(error|warning|erreur)?")
GENRES = {"err": "erreur", "info": "info", "ok": "succes", "warn": "#f59e0b"}  # type de message -> couleur du thème


class Console(QPlainTextEdit):
    """Sortie de compilation ; double-clic sur une erreur = aller à la ligne."""

    def __init__(self, aller_fn):
        super().__init__(readOnly=True)
        self.aller_fn = aller_fn
        self.couleurs = theme.get(theme.DEFAUT)
        self.setMaximumBlockCount(10000)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))

    def ecrire(self, texte, genre="out"):
        fmt = QTextCharFormat()
        if genre in GENRES:
            fmt.setForeground(QColor(self.couleurs.get(GENRES[genre], GENRES[genre])))
        c = self.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(texte if texte.endswith("\n") else texte + "\n", fmt)
        self.ensureCursorVisible()

    def mouseDoubleClickEvent(self, e):
        ligne = self.cursorForPosition(e.position().toPoint()).block().text()
        m = RE_ERREUR.search(ligne)
        if m:
            self.aller_fn(Path(m.group(1).strip()), int(m.group(2)))
        else:
            super().mouseDoubleClickEvent(e)


class FenetrePrincipale(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NOM)
        self.resize(1300, 820)
        self.r = QSettings("ArduForge", "ArduForge")  # nom interne conservé : réglages des utilisateurs existants
        self._premier_lancement = not self.r.contains("theme") and not self.r.contains("version_vue")
        if not self.r.value("migration_polices"):
            # avant 1.8, ouvrir « Apparence » enregistrait la police à chasse fixe du système (Courier New)
            # au lieu de Consolas : on revient au choix par défaut une fois
            if self.r.value("police_famille", "") in ("Courier New", "Courier", "Monospace", "DejaVu Sans Mono"):
                self.r.setValue("police_famille", "")
            self.r.setValue("migration_polices", True)
        if not self.r.value("racine"):
            self.r.setValue("racine", str(Path.home() / "Documents" / NOM))
        Path(self.racine).mkdir(parents=True, exist_ok=True)

        self.projet: Projet | None = None
        self.cartes: list[dict] = []
        self.ports: list[dict] = []
        self.ports_systeme: set[str] = set()
        self.checklist_ok: set[str] = set()

        self.cli = ArduinoCli(lambda: trouver_cli(self.r.value("cli", "")),
                              lambda: self.r.value("urls", []) or [], self)
        if not self.r.value("partage_jeton"):  # lien stable : l'icône iPhone reste valable
            self.r.setValue("partage_jeton", ServeurPartage.nouveau_jeton())
        self.partage = ServeurPartage(lambda: self.racine, self.r.value("partage_jeton"))

        self._construire_interface()
        self._construire_actions()
        self.cli.sortie.connect(self.console.ecrire)
        self.cli.occupe.connect(self._maj_occupe)

        self.etat_defaut = self.saveState()
        if self.r.value("geometrie"):
            self.restoreGeometry(self.r.value("geometrie"))
        if self.r.value("disposition"):
            self.restoreState(self.r.value("disposition"))
        theme.charger_perso()
        try:
            theme.definir_presets(json.loads(self.r.value("presets", "{}") or "{}"))
        except (TypeError, ValueError):
            pass
        self.toast = animations.Toast(self)
        self.bande = animations.BandeProgression(self)  # avancement de la compilation et du téléversement
        self._etape = ""
        from . import editor
        editor.PAIRES_AUTO = str(self.r.value("paires_auto", True)).lower() != "false"
        editor.GUIDES = str(self.r.value("guides_indent", True)).lower() != "false"
        self.appliquer_apparence(self.r.value("theme", theme.DEFAUT), int(self.r.value("police", 11)),
                                 self.r.value("police_famille", ""), self.r.value("explorateur", "structure"))

        self.rafraichir_projets()
        if self.r.value("dernier_projet") and (Path(self.racine) / self.r.value("dernier_projet")).is_dir():
            self.ouvrir_projet(Path(self.racine) / self.r.value("dernier_projet"))
        if not self.projet:
            self.montrer_accueil()

        # détection automatique des branchements / débranchements
        self.minuteur_ports = QTimer(self, interval=2000, timeout=self._surveiller_ports)
        self.minuteur_ports.start()
        QTimer.singleShot(300, self._demarrage)
        QTimer.singleShot(900, self._accueillir)
        self._secours: dict[Path, str] = {}  # dernier texte copié pour chaque fichier modifié
        self.minuteur_secours = QTimer(self, interval=30_000, timeout=self._sauver_secours)
        self.minuteur_secours.start()
        if "--auto-test" not in sys.argv:
            QTimer.singleShot(1500, self._proposer_secours)
        maj.nettoyer_anciens()
        QTimer.singleShot(4000, lambda: self.verifier_maj(silencieux=True))
        if self.r.value("partage_auto", False, type=bool):
            self.activer_partage(True)

    @property
    def racine(self) -> str:
        return self.r.value("racine")

    # ======================================================================
    # Interface
    # ======================================================================
    def _dock(self, titre, nom, widget, zone):
        d = QDockWidget(titre, self)
        d.setObjectName(nom)  # nécessaire pour mémoriser la disposition
        d.setWidget(widget)
        self.addDockWidget(zone, d)
        # panneau qui s'ouvre (ou onglet de panneau choisi) : il monte en douceur depuis le fond du thème
        d.visibilityChanged.connect(lambda v, d=d: v and self.pile.currentWidget() is not self.accueil
                                    and not getattr(self, "_retour_editeur", False)
                                    and QTimer.singleShot(0, lambda: animations.apparition(d.widget())))
        return d

    def _construire_interface(self):
        self.setDockNestingEnabled(True)
        # colonnes latérales sur toute la hauteur ; la sortie reste sous l'éditeur
        self.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)
        self.contexte = BarreContexte()
        self.contexte.ouvrir.connect(self.ouvrir_fichier)
        self.contexte.hide()
        self.onglets = ZoneOnglets(self.contexte)
        self.onglets.tabCloseRequested.connect(self.fermer_onglet)
        self.onglets.currentChanged.connect(lambda _: self._maj_contexte())
        self.accueil = Accueil(QIcon(str(maj.dossier_ressources() / "cuivre.ico")))
        self.accueil.action.connect(self._action_accueil)
        self.pile = QStackedWidget()
        self.pile.addWidget(self.onglets)
        self.pile.addWidget(self.accueil)
        centre = QWidget()
        self._centre = QVBoxLayout(centre)
        self._centre.setContentsMargins(0, 0, 0, 0)
        self._centre.setSpacing(0)
        self._centre.addWidget(self.pile)
        self._construire_bandeau()
        self.setCentralWidget(centre)

        # Projets
        self.explorateur = Explorateur()
        self.explorateur.ouvrir.connect(self.ouvrir_fichier)
        self.explorateur.changer_projet.connect(self.ouvrir_projet)
        self.explorateur.action.connect(self._action_explorateur)
        self.d_projets = self._dock("Projet", "projets", self.explorateur, Qt.DockWidgetArea.LeftDockWidgetArea)

        # Raccourcis de code
        self.raccourcis = PanneauRaccourcis()
        self.raccourcis.inserer.connect(self._inserer_raccourci)
        self.d_raccourcis = self._dock("Raccourcis", "raccourcis", self.raccourcis,
                                       Qt.DockWidgetArea.LeftDockWidgetArea)
        self.tabifyDockWidget(self.d_projets, self.d_raccourcis)
        self.d_projets.raise_()

        # Carte
        w = QWidget()
        v = QVBoxLayout(w)
        self.cb_carte = QComboBox(editable=True, insertPolicy=QComboBox.InsertPolicy.NoInsert)
        self.cb_carte.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.cb_carte.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.cb_carte.activated.connect(self._carte_choisie)
        self.cb_port = QComboBox()
        self.cb_port.activated.connect(self._port_choisi)
        self.lbl_detect = QLabel(wordWrap=True, objectName="discret")
        b_actu = QPushButton("Actualiser")
        b_actu.clicked.connect(self.detecter)
        b_auto = QPushButton("Utiliser la carte détectée")
        b_auto.clicked.connect(self.utiliser_detectee)
        b_core = QPushButton("Installer le support d'une carte…")
        b_core.clicked.connect(self.installer_core)
        v.setContentsMargins(12, 4, 12, 12)
        v.setSpacing(8)
        v.addWidget(QLabel("CARTE", objectName="section"))
        v.addWidget(self.cb_carte)
        v.addSpacing(6)
        v.addWidget(QLabel("PORT", objectName="section"))
        h = QHBoxLayout()
        h.addWidget(self.cb_port, 1)
        h.addWidget(b_actu)
        v.addLayout(h)
        v.addWidget(self.lbl_detect)
        v.addSpacing(6)
        v.addWidget(b_auto)
        v.addWidget(b_core)
        v.addStretch()
        self.d_carte = self._dock("Carte", "carte", w, Qt.DockWidgetArea.RightDockWidgetArea)

        # Notes du projet (visibles depuis l'iPhone)
        self.notes = QPlainTextEdit(placeholderText="Notes, câblage, à faire…")
        self.notes.textChanged.connect(lambda: self.minuteur_notes.start())
        self.minuteur_notes = QTimer(self, singleShot=True, interval=800, timeout=self._sauver_notes)
        self.d_notes = self._dock("Notes du projet", "notes", self.notes, Qt.DockWidgetArea.RightDockWidgetArea)

        # Sortie + moniteur
        self.console = Console(self.aller_a)
        self.d_sortie = self._dock("Sortie", "sortie", self.console, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.moniteur = MoniteurSerie()
        self.moniteur.lire_vitesse_code = lambda: vitesse_serie(self._fichiers_projet())
        self.d_moniteur = self._dock("Moniteur série", "moniteur", self.moniteur,
                                     Qt.DockWidgetArea.BottomDockWidgetArea)
        self.tabifyDockWidget(self.d_sortie, self.d_moniteur)
        self.recherche = PanneauRecherche(self._fichiers_projet,
                                          lambda: str(ed.chemin) if (ed := self.onglets.currentWidget()) else "",
                                          lambda: theme.get(self.r.value("theme")),
                                          lambda: self.projet.chemin if self.projet else None)
        self.recherche.aller.connect(self._aller_resultat)
        self.recherche.remplacer_fichiers.connect(self._remplacer_fichiers)
        self.d_recherche = self._dock("Rechercher", "recherche", self.recherche, Qt.DockWidgetArea.BottomDockWidgetArea)
        self.tabifyDockWidget(self.d_moniteur, self.d_recherche)
        self.d_sortie.raise_()
        self.assistant = PanneauAssistant(self._contexte_assistant, self.r)
        self.assistant.appliquer.connect(self.appliquer_proposition)
        self.assistant.inserer.connect(self._inserer_code)
        self.assistant.configurer.connect(self.parametres)
        self.d_assistant = self._dock("Assistant Claude", "assistant", self.assistant,
                                      Qt.DockWidgetArea.RightDockWidgetArea)
        # session à plusieurs : panneau dédié, rangé avec les notes et l'assistant
        self.srv_session = None
        self.cli_session = None
        self._projet_avant_session = None
        self.panneau_session = PanneauSession(lambda: theme.get(self.r.value("theme")))
        p = self.panneau_session
        p.ouvrir.connect(self.ouvrir_session)
        p.rejoindre.connect(self.rejoindre_session)
        p.fermer.connect(self.fermer_session)
        p.envoyer.connect(lambda t: (self.srv_session or self.cli_session).envoyer_chat(t))
        p.portee_changee.connect(lambda c: (self.srv_session.definir_portee(c), p.definir_portee_actuelle(c)))
        p.accepter.connect(lambda i: self.srv_session.accepter(i, self._droits_session))
        p.refuser.connect(lambda i: self.srv_session.refuser(i))
        p.exclure.connect(lambda i: self.srv_session.exclure(i))
        p.droits.connect(lambda i, d: self.srv_session.definir_droits(i, d))
        p.supprimer.connect(lambda mid: self.srv_session.supprimer_message(mid))
        self.d_session = self._dock("Session", "session", p, Qt.DockWidgetArea.RightDockWidgetArea)
        from .circuit_ui import PanneauCircuit
        self.panneau_circuit = PanneauCircuit(self._fichiers_projet, lambda: theme.get(self.r.value("theme")),
                                              lambda: self.cb_carte.currentData() or "", self.r)
        self.panneau_circuit.bibliotheque.connect(self._chercher_bibliotheque)
        self.d_circuit = self._dock("Circuit", "circuit", self.panneau_circuit, Qt.DockWidgetArea.RightDockWidgetArea)
        self.splitDockWidget(self.d_carte, self.d_notes, Qt.Orientation.Vertical)
        self.tabifyDockWidget(self.d_notes, self.d_assistant)
        self.tabifyDockWidget(self.d_assistant, self.d_session)
        self.tabifyDockWidget(self.d_session, self.d_circuit)
        self.d_assistant.raise_()
        self.resizeDocks([self.d_projets, self.d_carte], [300, 380], Qt.Orientation.Horizontal)
        self.resizeDocks([self.d_carte, self.d_notes], [280, 600], Qt.Orientation.Vertical)
        self.resizeDocks([self.d_sortie], [190], Qt.Orientation.Vertical)

        self.lbl_etat = QLabel()
        self.jauges = JaugesMemoire(lambda: theme.get(self.r.value("theme")))
        self.statusBar().addPermanentWidget(self.jauges)
        self.statusBar().addPermanentWidget(self.lbl_etat)

    def _action(self, texte, fn, raccourci=None, menu=None, checkable=False):
        a = QAction(texte, self, checkable=checkable)
        if raccourci:
            a.setShortcut(QKeySequence(raccourci))
            touches = a.shortcut().toString(QKeySequence.SequenceFormat.NativeText).replace("Shift", "Maj")
            a.setToolTip(f"{texte.replace('&', '').rstrip('…')} ({touches})")  # bulle : nom + raccourci en couleur
        a.triggered.connect(fn)
        if menu is not None:
            menu.addAction(a)
        return a

    def _construire_actions(self):
        mb = self.menuBar()
        m = mb.addMenu("&Fichier")
        self.a_accueil = self._action("Accueil — projets et modules", lambda: self.montrer_accueil(), "Ctrl+Shift+O", m)
        m.addSeparator()
        self.a_nouveau = self._action("Nouveau projet…", self.nouveau_projet, "Ctrl+Shift+N", m)
        self.a_entete = self._action("Nouveau module (.h + .cpp)…", self.nouvel_entete, "Ctrl+Shift+H", m)
        self._action("Nouveau fichier…", self.nouveau_fichier, None, m)
        m.addSeparator()
        self.a_enreg = self._action("Enregistrer", self.enregistrer, "Ctrl+S", m)
        self._action("Tout enregistrer", self.tout_enregistrer, "Ctrl+Shift+S", m)
        self._action("Fermer l'onglet", lambda: self.fermer_onglet(self.onglets.currentIndex()), "Ctrl+W", m)
        self._action("Basculer .h ⇄ .cpp", self.basculer_paire, "Alt+O", m)
        m.addSeparator()
        self._action("Ouvrir le dossier du projet", self.ouvrir_dossier, None, m)
        self._action("Changer de dossier des projets…", self.parametres, None, m)
        m.addSeparator()
        self._action("Quitter", self.close, "Ctrl+Q", m)

        m = mb.addMenu("&Croquis")
        self.a_verifier = self._action("Vérifier / Compiler", self.verifier, "Ctrl+R", m)
        self.a_televerser = self._action("Téléverser", self.televerser, "Ctrl+U", m)
        self.a_arreter = self._action("Arrêter", self.arreter, None, m)
        self.a_arreter.setEnabled(False)
        m.addSeparator()
        self._action("Rechercher dans le fichier", lambda: self.rechercher(True), "Ctrl+F", m)
        self._action("Rechercher dans le projet", lambda: self.rechercher(False), "Ctrl+Shift+F", m)
        self._action("Mettre en forme le code", self.mettre_en_forme, "Ctrl+T", m)
        m.addSeparator()
        self._action("Bibliothèques…", self.installer_lib, "Ctrl+Shift+I", m)
        self._action("Sauvegarder maintenant", self.sauvegarde_manuelle, None, m)
        self._action("Ouvrir les sauvegardes", lambda: self.ouvrir_dossier(".sauvegardes"), None, m)

        m = mb.addMenu("&Affichage")
        for d in (self.d_projets, self.d_raccourcis, self.d_carte, self.d_notes, self.d_assistant, self.d_sortie,
                  self.d_moniteur, self.d_recherche, self.d_circuit):
            m.addAction(d.toggleViewAction())
        m.addSeparator()
        self._action("Apparence…", self.apparence, "Ctrl+Shift+A", m)
        self._action("Agrandir le texte", lambda: self.taille_police(+1), "Ctrl++", m)
        self._action("Réduire le texte", lambda: self.taille_police(-1), "Ctrl+-", m)
        m.addSeparator()
        self.a_plein_ecran = self._action("Plein écran", self.basculer_plein_ecran, "F11", m, checkable=True)
        self._action("Réinitialiser la disposition", lambda: self.restoreState(self.etat_defaut), None, m)

        m = mb.addMenu("&Aide")
        self._action("Nouveautés", lambda: dialogs.DialogueNouveautes(self).exec(), None, m)
        self._action("Rechercher les mises à jour…", lambda: self.verifier_maj(silencieux=False), None, m)
        self._action(f"À propos de {NOM}", self.a_propos, None, m)
        m = mb.addMenu("&Outils")
        self.a_assistant = self._action("Assistant Claude", self.montrer_assistant, "Ctrl+L", m)
        self.a_raccourcis = self._action("Raccourcis de code", self.montrer_raccourcis, "Ctrl+J", m)
        self.a_montage = self._action("Aide au montage…", self.aide_montage, "Ctrl+M", m)
        self.a_circuit = self._action("Circuit du projet", self.montrer_circuit, "Ctrl+Shift+K", m)
        self.a_session = self._action("Session à plusieurs", self.montrer_session, "Ctrl+Shift+S", m)
        self._action("App iPhone…", self.app_iphone, None, m)
        self._action("Paramètres…", self.parametres, "Ctrl+,", m)
        aide = next(a for a in mb.actions() if a.text() == "&Aide")
        mb.removeAction(aide)
        mb.addAction(aide)

        tb = self.barre = self.addToolBar("Principale")
        tb.setObjectName("barre")
        tb.setMovable(True)
        tb.addAction(self.a_accueil)
        tb.addSeparator()
        for a in (self.a_verifier, self.a_televerser, self.a_arreter, None,
                  self.a_nouveau, self.a_entete, self.a_enreg):
            tb.addSeparator() if a is None else tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.d_moniteur.toggleViewAction())
        tb.addAction(self.a_raccourcis)
        tb.addAction(self.a_montage)
        tb.addAction(self.a_circuit)
        tb.addAction(self.a_session)
        tb.addAction(self.a_assistant)
        icones = {self.a_accueil: "⌂  Accueil", self.a_verifier: "✓   Vérifier", self.a_televerser: "↑   Téléverser",
                  self.a_arreter: "■   Arrêter", self.a_nouveau: "＋  Projet",
                  self.a_entete: "＋  Module", self.a_enreg: "Enregistrer",
                  self.a_assistant: "✦  Assistant", self.a_raccourcis: "{ }  Raccourcis",
                  self.a_montage: "⚡  Montage", self.a_circuit: "◫  Circuit", self.a_session: "👥  Session"}
        for action, texte in icones.items():
            action.setIconText(texte)
        tb.widgetForAction(self.a_televerser).setObjectName("primaire")
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)

    # ======================================================================
    # Démarrage, thème
    # ======================================================================
    def _demarrage(self):
        if not self.cli.disponible():
            self.console.ecrire("arduino-cli est introuvable.\n"
                                "→ Installe-le : winget install ArduinoSA.CLI (puis relance l'appli)\n"
                                "→ ou indique son chemin dans Outils > Paramètres.", "err")
            return
        self.charger_cartes()

    def appliquer_apparence(self, nom, taille, famille="", design=None):
        nom = theme.nom_theme(nom)
        if nom != theme.APERCU:  # un aperçu en cours d'édition n'est pas mémorisé
            self.r.setValue("theme", nom)
        self.r.setValue("police", taille)
        self.r.setValue("police_famille", famille)
        t = theme.get(nom)
        theme.appliquer(QApplication.instance(), nom)
        animations.definir(self.r.value("animations", "completes"), t)
        animations.definir_ambiance(nom)
        animations.configurer(self.r.value("transition", "theme"), self.r.value("amplitude", "normale"),
                              str(self.r.value("ondes_clic", True)).lower() != "false")
        self.console.couleurs = t
        self.moniteur.definir_theme(t)
        if hasattr(self, "bande"):
            self.bande.definir_couleurs(t["accent"], t["erreur"])
        if hasattr(self, "panneau_circuit"):
            self.panneau_circuit.definir_theme(t)
        for i, ed in enumerate(self._editeurs()):
            ed.appliquer_theme(nom)
            ed.changer_police(taille, famille)
            self.onglets.setTabIcon(i, icone_badge(ed.chemin.suffix, t))
        self.explorateur.definir_theme(t)
        self.accueil.definir_theme(t)
        self.assistant.definir_theme(t, polices.code(famille))
        self.raccourcis.definir_theme(t, polices.code(famille))
        self.partage.definir_theme(t)
        if design and design != self.explorateur.design:
            self.r.setValue("explorateur", design)
            self.explorateur.definir_design(design)
        ed = self.onglets.currentWidget()
        self.contexte.definir(self.projet, ed.chemin if ed else None, t)
        if getattr(self, "_montage", None):
            self._montage.definir_theme(t)

    def apparence(self):
        DialogueApparence(self.r, self.appliquer_apparence, self.explorateur.design, self).exec()

    def taille_police(self, delta):
        t = max(7, min(32, int(self.r.value("police", 11)) + delta))
        self.appliquer_apparence(self.r.value("theme"), t, self.r.value("police_famille", ""))

    # ======================================================================
    # Projets
    # ======================================================================
    def rafraichir_projets(self):
        projets = lister_projets(self.racine)
        self.explorateur.definir(projets, self.projet)
        ed = self.onglets.currentWidget()
        self.explorateur.selectionner(ed.chemin if ed else None)
        try:
            modules = biblio.lister_modules(self.racine)
        except OSError:
            modules = []
        self.accueil.definir(projets, self.projet, modules, {c["fqbn"]: c["name"] for c in self.cartes})

    def _action_explorateur(self, cle, arg):
        {"nouveau_projet": self.nouveau_projet, "nouveau_module": self.nouvel_entete,
         "nouveau_fichier": self.nouveau_fichier, "dossier": self.ouvrir_dossier,
         "supprimer": lambda: self.supprimer_fichier(arg),
         "importer_biblio": lambda: self.montrer_accueil("modules"),
         "importer_fichiers": self.importer_fichiers_projet,
         "vers_biblio": lambda: self.copier_vers_biblio(arg)}[cle]()

    # ======================================================================
    # Accueil : projets et bibliothèque de modules
    # ======================================================================
    def montrer_accueil(self, page="projets"):
        self.rafraichir_projets()
        self.accueil.montrer(page)
        if self.pile.currentWidget() is not self.accueil:
            self._etat_editeur = self.saveState()  # disposition des panneaux, rétablie au retour

            def vers_accueil():
                for d in self.findChildren(QDockWidget):
                    d.hide()
                self.pile.setCurrentWidget(self.accueil)
            animations.transition(self, vers_accueil, -1, self._zone_contenu())

    def montrer_editeur(self):
        if self.pile.currentWidget() is self.accueil:
            def vers_editeur():
                self._retour_editeur = True  # les panneaux arrivent avec la transition globale
                QTimer.singleShot(60, lambda: setattr(self, "_retour_editeur", False))
                self.pile.setCurrentWidget(self.onglets)
                if getattr(self, "_etat_editeur", None):
                    self.restoreState(self._etat_editeur)
                else:
                    for d in (self.d_projets, self.d_carte, self.d_sortie):
                        d.show()
            animations.transition(self, vers_editeur, 1, self._zone_contenu())

    def _zone_contenu(self):
        """Zone de la fenêtre sous le menu et la barre d'outils (ce qui change entre Accueil et éditeur)."""
        haut = self.menuBar().geometry().bottom() + 1
        for tb in self.findChildren(QToolBar):
            if tb.isVisible() and tb.parentWidget() is self:
                haut = max(haut, tb.geometry().bottom() + 1)
        bas = self.statusBar().geometry().top() if self.statusBar().isVisible() else self.height()
        return QRect(0, haut, self.width(), bas - haut)

    def _action_accueil(self, nom, obj):
        actions = {
            "editeur": self.montrer_editeur,
            "nouveau_projet": self.nouveau_projet,
            "importer_projet": self.importer_projet,
            "ouvrir_projet": lambda: self.ouvrir_projet(obj.chemin),
            "renommer_projet": lambda: self.renommer_projet(obj),
            "dupliquer_projet": lambda: self.dupliquer_projet(obj),
            "dossier_projet": lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(obj.chemin))),
            "supprimer_projet": lambda: self.supprimer_projet(obj),
            "nouveau_module_biblio": self.nouveau_module_biblio,
            "importer_fichiers_biblio": self.importer_fichiers_biblio,
            "ajouter_module": lambda: self.ajouter_module_au_projet(obj),
            "modifier_module": lambda: self.modifier_module(obj),
            "dossier_module": lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(obj.chemin))),
            "supprimer_module": lambda: self.supprimer_module(obj),
        }
        if obj is None and nom not in ("editeur", "nouveau_projet", "importer_projet",
                                       "nouveau_module_biblio", "importer_fichiers_biblio"):
            return
        actions[nom]()

    def _fermer_projet_courant(self) -> bool:
        if not self._fermer_tous_onglets():
            return False
        self._sauver_notes()
        self.projet = None
        self.setWindowTitle(NOM)
        self.notes.blockSignals(True)
        self.notes.clear()
        self.notes.blockSignals(False)
        return True

    def importer_projet(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier du projet Arduino à importer")
        if not d:
            return
        try:
            p = biblio.importer_projet(self.racine, Path(d))
        except (ErreurProjet, OSError, FileExistsError) as e:
            QMessageBox.warning(self, "Importer un projet", str(e))
            return
        self.console.ecrire(f"Projet {p.nom} importé (copie) depuis {d}.", "ok")
        self.ouvrir_projet(p.chemin)

    def renommer_projet(self, projet):
        nom, ok = QInputDialog.getText(self, "Renommer le projet", "Nouveau nom :", text=projet.nom)
        if not ok or nom.strip() == projet.nom:
            return
        courant = self.projet is not None and self.projet.chemin == projet.chemin
        if courant and not self._fermer_projet_courant():
            return
        try:
            nouveau = biblio.renommer_projet(projet, nom.strip())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Renommer", str(e))
            nouveau = projet if projet.chemin.exists() else None
        if courant and nouveau:
            self.ouvrir_projet(nouveau.chemin)
            self.montrer_accueil()
        self.rafraichir_projets()

    def dupliquer_projet(self, projet):
        nom, ok = QInputDialog.getText(self, "Dupliquer le projet", "Nom de la copie :", text=f"{projet.nom}_copie")
        if not ok:
            return
        try:
            biblio.dupliquer_projet(projet, nom.strip())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Dupliquer", str(e))
        self.rafraichir_projets()

    def supprimer_projet(self, projet):
        if QMessageBox.warning(
                self, "Supprimer le projet",
                f"Déplacer le projet « {projet.nom} » dans la corbeille ?\n\nIl reste récupérable dans le "
                f"dossier .corbeille de {self.racine}.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if self.projet is not None and self.projet.chemin == projet.chemin and not self._fermer_projet_courant():
            return
        try:
            biblio.supprimer_projet(projet)
        except OSError as e:
            QMessageBox.warning(self, "Supprimer", str(e))
        self.rafraichir_projets()

    def nouveau_module_biblio(self):
        d = DialogueModule("Nouveau module de bibliothèque", parent=self)
        if not d.exec():
            return
        try:
            m = biblio.creer_module(self.racine, d.nom.text().strip(), d.desc.text().strip(), d.avec_cpp.isChecked())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Nouveau module", str(e))
            return
        self.rafraichir_projets()
        self.modifier_module(m)

    def _choisir_sources(self, titre):
        fichiers, _ = QFileDialog.getOpenFileNames(self, titre, "", "Code C/C++ (*.h *.hpp *.cpp *.c)")
        return [Path(f) for f in fichiers]

    def importer_fichiers_biblio(self):
        fichiers = self._choisir_sources("Fichiers à ajouter à la bibliothèque")
        if fichiers:
            self._vers_biblio(fichiers, fichiers[0].stem, f"importé depuis {fichiers[0].parent}")

    def copier_vers_biblio(self, fichier: Path):
        paire = [fichier] + ([p] if (p := next((fichier.with_suffix(e) for e in (".h", ".hpp", ".cpp", ".c")
                                                if fichier.with_suffix(e) != fichier
                                                and fichier.with_suffix(e).exists()), None)) else [])
        self._vers_biblio(paire, fichier.stem, f"projet {self.projet.nom}" if self.projet else "")

    def _vers_biblio(self, fichiers, nom, origine):
        d = DialogueModule("Ajouter à ma bibliothèque", nom=nom if nom_valide(nom) else "", choix_cpp=False,
                           parent=self)
        if not d.exec():
            return
        nom = d.nom.text().strip()
        try:
            biblio.module_vers_bibliotheque(self.racine, fichiers, nom, d.desc.text().strip(), origine)
        except FileExistsError:
            if QMessageBox.question(self, "Bibliothèque", f"Le module « {nom} » existe déjà. Le remplacer ?\n"
                                    "(l'ancienne version part dans sa corbeille)") != QMessageBox.StandardButton.Yes:
                return
            biblio.module_vers_bibliotheque(self.racine, fichiers, nom, d.desc.text().strip(), origine, ecraser=True)
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Bibliothèque", str(e))
            return
        self.console.ecrire(f"Module {nom} ajouté à ta bibliothèque.", "ok")
        self.rafraichir_projets()

    def modifier_module(self, module):
        for f in module.fichiers():
            self.ouvrir_fichier(f)
        self.montrer_editeur()

    def supprimer_module(self, module):
        if QMessageBox.question(self, "Supprimer le module",
                                f"Retirer « {module.nom} » de ta bibliothèque ?\nLes projets qui l'utilisent "
                                "gardent leur copie. Récupérable dans le dossier .corbeille.") \
                != QMessageBox.StandardButton.Yes:
            return
        for i in reversed(range(self.onglets.count())):  # ferme ses fichiers ouverts
            if module.chemin.resolve() in self.onglets.widget(i).chemin.parents and not self.fermer_onglet(i):
                return
        biblio.supprimer_module(self.racine, module)
        self.rafraichir_projets()

    def ajouter_module_au_projet(self, module):
        if self._projet_requis():
            self._importer_dans_projet(module.fichiers(), f"Ajouter le module {module.nom}")

    def importer_fichiers_projet(self):
        if self._projet_requis():
            fichiers = self._choisir_sources("Fichiers .h / .cpp à importer dans le projet")
            if fichiers:
                self._importer_dans_projet(fichiers, "Importer des fichiers")

    def _importer_dans_projet(self, fichiers, titre):
        d = DialogueAjoutModule(titre, self.projet.nom, fichiers, self)
        if not d.exec():
            return
        dans_src = d.dans_src.isChecked()
        # un fichier ouvert et modifié ne doit pas être remplacé sous les pieds de l'éditeur
        dest = self.projet.chemin / "src" if dans_src else self.projet.chemin
        ouverts = {e.chemin: e for e in self._editeurs()}
        try:
            copies = biblio.importer_dans_projet(self.projet, fichiers, dans_src)
        except FileExistsError as e:
            noms = ", ".join(e.args[0])
            if any(ouverts.get(dest / n) and ouverts[dest / n].est_modifie for n in e.args[0]):
                QMessageBox.warning(self, titre, f"{noms} est ouvert avec des modifications non enregistrées : "
                                    "enregistre ou ferme-le d'abord.")
                return
            if QMessageBox.question(self, titre, f"Déjà présent dans le projet : {noms}.\nRemplacer ? "
                                    "(les anciennes versions partent dans la corbeille du projet)") \
                    != QMessageBox.StandardButton.Yes:
                return
            copies = biblio.importer_dans_projet(self.projet, fichiers, dans_src, ecraser=True)
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, titre, str(e))
            return
        for c in copies:  # recharge les fichiers déjà ouverts
            if c.resolve() in ouverts:
                ouverts[c.resolve()].charger()
        self.rafraichir_projets()
        entete = next((c for c in copies if c.suffix in (".h", ".hpp")), None)
        if d.inclure.isChecked() and entete:
            ed = self.ouvrir_fichier(self.projet.fichier_principal)
            texte = ed.toPlainText()
            rel = entete.relative_to(self.projet.chemin).as_posix()
            nouveau = biblio.ajouter_include(texte, rel)
            if nouveau != texte:
                ed.remplacer_tout(nouveau)  # annulable, à enregistrer
        if entete:
            self.ouvrir_fichier(entete)
        self.montrer_editeur()
        self.console.ecrire(f"✔ Ajouté au projet : {', '.join(c.name for c in copies)}"
                            + (" — #include ajouté au programme principal (Ctrl+S pour enregistrer)."
                               if d.inclure.isChecked() and entete else ""), "ok")

    def ouvrir_projet(self, chemin: Path, ouvrir_principal=True):
        if (self.srv_session or self.cli_session) and not getattr(self, "_changement_session", False) \
                and not (self.projet and self.projet.chemin == Path(chemin).resolve()):
            QMessageBox.information(self, "Session en cours", "Une session à plusieurs est ouverte sur ce projet : "
                                    "ferme-la (ou quitte-la) avant d'ouvrir un autre projet.")
            self.rafraichir_projets()
            return
        if self.projet and self.projet.chemin == Path(chemin).resolve():
            if ouvrir_principal:
                self.ouvrir_fichier(self.projet.fichier_principal)
            return
        if not self._fermer_tous_onglets():
            self.rafraichir_projets()  # remet le sélecteur sur le projet courant
            return
        try:
            self.projet = Projet(chemin)
        except ErreurProjet as e:
            self.console.ecrire(str(e), "err")
            return
        self.r.setValue("dernier_projet", self.projet.nom)
        self.jauges.definir({})  # les jauges reviennent à la prochaine compilation de ce projet
        self.panneau_circuit.definir_projet(self.projet.chemin)
        self.setWindowTitle(f"{self.projet.nom} — {NOM}")
        self.notes.blockSignals(True)
        self.notes.setPlainText(self.projet.meta.get("notes", ""))
        self.notes.blockSignals(False)
        self._selectionner_carte(self.projet.meta.get("fqbn", ""))
        self._remplir_ports()
        if ouvrir_principal:
            self.ouvrir_fichier(self.projet.fichier_principal)
        self.rafraichir_projets()
        self.montrer_editeur()
        self._maj_etat()
        self.moniteur.caler_vitesse()  # vitesse de Serial.begin du projet

    def nouveau_projet(self):
        d = DialogueNom("Nouveau projet", "Nom du projet :", self)
        if not d.exec():
            return
        try:
            p = Projet.creer(self.racine, d.nom.text().strip(), d.desc.text().strip())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Nouveau projet", str(e))
            return
        self.ouvrir_projet(p.chemin)

    def nouvel_entete(self):
        if not self._projet_requis() or self._bloque_membre("créer un module"):
            return
        d = DialogueNom("Nouvel en-tête", "Nom (sans .h) :", self, entete=True)
        if not d.exec():
            return
        try:
            crees = self.projet.ajouter_entete(d.nom.text().strip(), d.avec_cpp.isChecked(),
                                               d.dans_src.isChecked())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Nouvel en-tête", str(e))
            return
        self.rafraichir_projets()
        self._partager_nouveaux(crees)
        for f in crees:
            self.ouvrir_fichier(f)
        inc = f'src/{crees[0].name}' if d.dans_src.isChecked() else crees[0].name
        self.console.ecrire(f'Ajoute #include "{inc}" dans {self.projet.fichier_principal.name} pour l\'utiliser.',
                            "info")

    def nouveau_fichier(self):
        if not self._projet_requis() or self._bloque_membre("créer un fichier"):
            return
        nom, ok = QInputDialog.getText(self, "Nouveau fichier", "Nom (ex : config.h, moteur.cpp) :")
        if not ok or not nom.strip():
            return
        try:
            f = self.projet.ajouter_fichier(nom.strip())
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Nouveau fichier", str(e))
            return
        self.rafraichir_projets()
        self._partager_nouveaux([f])
        self.ouvrir_fichier(f)

    def supprimer_fichier(self, chemin: Path):
        if self._bloque_membre("supprimer un fichier") or self._bloque_hote("supprimer un fichier"):
            return
        if QMessageBox.question(self, "Supprimer", f"Déplacer {chemin.name} dans la corbeille du projet ?\n"
                                "(récupérable dans le dossier .corbeille)") != QMessageBox.StandardButton.Yes:
            return
        for i, ed in enumerate(self._editeurs()):
            if ed.chemin == chemin:
                self.onglets.removeTab(i)
                break
        try:
            self.projet.supprimer_fichier(chemin)
        except (ErreurProjet, OSError) as e:
            QMessageBox.warning(self, "Supprimer", str(e))
        self.rafraichir_projets()

    def _sauver_notes(self):
        if self.projet:
            self.projet.meta["notes"] = self.notes.toPlainText()
            self.projet.sauver_meta()

    def ouvrir_dossier(self, sous=""):
        if self._projet_requis():
            d = self.projet.chemin / sous
            d.mkdir(exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _projet_requis(self):
        if not self.projet:
            QMessageBox.information(self, "Aucun projet", "Ouvre ou crée d'abord un projet.")
            return False
        return True

    # ======================================================================
    # Onglets / éditeurs
    # ======================================================================
    def _editeurs(self) -> list[EditeurCode]:
        return [self.onglets.widget(i) for i in range(self.onglets.count())]

    def ouvrir_fichier(self, chemin: Path) -> EditeurCode | None:
        chemin = Path(chemin).resolve()
        for i, ed in enumerate(self._editeurs()):
            if ed.chemin == chemin:
                self.onglets.setCurrentIndex(i)
                return ed
        if not chemin.is_file():
            return None
        ed = EditeurCode(chemin, self.r.value("theme", theme.DEFAUT), int(self.r.value("police", 11)),
                         self.r.value("police_famille", ""))
        i = self.onglets.addTab(ed, chemin.name)
        self.onglets.setTabToolTip(i, str(chemin))
        self.onglets.setTabIcon(i, icone_badge(chemin.suffix, theme.get(self.r.value("theme"))))
        ed.modifie.connect(lambda m, e=ed: self._titre_onglet(e, m))
        ed.raccourcis_fn = self.raccourcis.par_declencheur
        ed.fichiers_fn = self._fichiers_projet
        ed.aller_definition.connect(lambda f, n: (self.ouvrir_fichier(Path(f)) or ed).aller_ligne(n))
        ed.demande.connect(lambda consigne, extrait: (self.montrer_assistant(), self.assistant.demander(consigne, extrait)))
        self._lier_session(ed)
        self.onglets.setCurrentIndex(i)
        self.montrer_editeur()
        return ed

    def _fichiers_projet(self) -> dict[str, str]:
        """{chemin: texte} des fichiers du projet (version de l'éditeur si ouverts)."""
        if not self.projet:
            return {}
        ouverts = {e.chemin: e for e in self._editeurs()}
        res = {}
        for f in self.projet.fichiers():
            try:
                res[str(f)] = ouverts[f].toPlainText() if f in ouverts else f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        return res

    def _sources_projet(self, sauf=None) -> list[str]:
        """Texte des autres fichiers du projet (version de l'éditeur si ouverts) pour la complétion."""
        if not self.projet:
            return []
        ouverts = {e.chemin: e for e in self._editeurs()}
        res = []
        for f in self.projet.fichiers():
            if f == sauf:
                continue
            try:
                res.append(ouverts[f].toPlainText() if f in ouverts else f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                pass
        return res

    def _titre_onglet(self, ed, modifie):
        if not modifie:  # enregistré (ou rechargé) : la copie de secours ne sert plus
            self._oublier_secours(ed.chemin)
        i = self.onglets.indexOf(ed)
        if i >= 0:
            self.onglets.setTabText(i, ("● " if modifie else "") + ed.chemin.name)
        self.explorateur.definir_modifies({str(e.chemin) for e in self._editeurs() if e.est_modifie})
        if not modifie:  # fichier enregistré : les autres onglets mettent à jour les couleurs de ses symboles
            for e in self._editeurs():
                if e is not ed:
                    e.minuteur_symboles.start()

    def _maj_contexte(self):
        ed = self.onglets.currentWidget()
        self.contexte.definir(self.projet, ed.chemin if ed else None, theme.get(self.r.value("theme")))
        self.explorateur.selectionner(ed.chemin if ed else None)

    def mettre_en_forme(self):
        ed = self.onglets.currentWidget()
        if not ed or self.pile.currentWidget() is self.accueil:
            return
        if ed.isReadOnly():
            self.toast.montrer("Fichier en lecture seule : rien n'a été changé")
            return
        n = ed.mettre_en_forme()
        self.toast.montrer(f"✔ {n} ligne{'s' if n > 1 else ''} réindentée{'s' if n > 1 else ''} (Ctrl+Z pour annuler)"
                           if n else "✔ Le code est déjà bien indenté")

    def basculer_paire(self):
        ed = self.onglets.currentWidget()
        paire = fichier_associe(ed.chemin) if ed else None
        if paire:
            self.ouvrir_fichier(paire)

    def enregistrer(self):
        ed = self.onglets.currentWidget()
        if ed and ed.enregistrer():
            self.toast.montrer(f"✔ {ed.chemin.name} enregistré")
            self.moniteur.caler_vitesse()

    def tout_enregistrer(self) -> bool:
        return all(ed.enregistrer() for ed in self._editeurs() if ed.est_modifie)

    def fermer_onglet(self, i) -> bool:
        ed = self.onglets.widget(i)
        if ed is None:
            return True
        if ed.est_modifie:
            rep = QMessageBox.question(
                self, "Fichier modifié", f"Enregistrer {ed.chemin.name} avant de fermer ?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel)
            if rep == QMessageBox.StandardButton.Cancel:
                return False
            if rep == QMessageBox.StandardButton.Save and not ed.enregistrer():
                return False
        self.onglets.removeTab(i)
        self._oublier_secours(ed.chemin)
        ed.deleteLater()
        return True

    # --- copie de secours (plantage, coupure de courant) ------------------
    def _sauver_secours(self):
        """Toutes les 30 s : copie le texte des onglets modifiés hors du projet (rien n'est enregistré)."""
        if self.cli_session:  # invité d'une session : les fichiers sont ceux de l'hôte
            return
        for ed in self._editeurs():
            if not ed.est_modifie:
                continue
            texte = ed.toPlainText()
            if self._secours.get(ed.chemin) == texte:
                continue
            try:
                secours.ecrire(ed.chemin, texte)
                self._secours[ed.chemin] = texte
            except OSError:
                pass

    def _oublier_secours(self, chemin):
        """Seules les copies faites (ou reprises) pendant cette séance sont effacées : une copie laissée pour
        « Plus tard » reste proposée au prochain lancement."""
        if self._secours.pop(chemin, None) is not None:
            secours.effacer(chemin)

    def _proposer_secours(self):
        """Au lancement : des modifications non enregistrées ont survécu à un plantage ? On propose de les reprendre."""
        copies = [c for c in secours.lister() if c["chemin"].is_file()]
        if not copies:
            return
        racine = Path(self.racine).resolve()

        def projet_de(chemin: Path):
            try:
                return racine / chemin.resolve().relative_to(racine).parts[0]
            except (ValueError, IndexError):
                return None

        projet = projet_de(copies[0]["chemin"])  # la copie la plus récente choisit le projet
        copies = [c for c in copies if projet and projet_de(c["chemin"]) == projet]
        if not copies:
            return
        lignes = []
        for c in copies:
            quand = datetime.datetime.fromtimestamp(c["date"]).strftime("%d/%m à %H:%M")
            lignes.append(f"• {html.escape(c['chemin'].name)} — copie du {quand}"
                          + (" <i>(le fichier a changé depuis)</i>" if c["change"] else ""))
        boite = QMessageBox(QMessageBox.Icon.Question, "Modifications non enregistrées",
                            f"{NOM} s'est fermé sans enregistrer ces modifications du projet "
                            f"<b>{html.escape(projet.name)}</b> (plantage, coupure de courant…) :<br><br>"
                            + "<br>".join(lignes) + "<br><br>Les récupérer ? Les fichiers s'ouvrent avec leur copie, "
                            "sans être enregistrés : vérifie-les, puis Ctrl+S. Ctrl+Z revient à la version du disque.",
                            parent=self)
        b_oui = boite.addButton("Récupérer", QMessageBox.ButtonRole.AcceptRole)
        boite.addButton("Plus tard", QMessageBox.ButtonRole.RejectRole)
        b_non = boite.addButton("Supprimer les copies", QMessageBox.ButtonRole.DestructiveRole)
        boite.setDefaultButton(b_oui)
        boite.exec()
        if boite.clickedButton() is b_non:
            for c in copies:
                secours.effacer(c["chemin"])
            return
        if boite.clickedButton() is not b_oui:
            return
        if not (self.projet and self.projet.chemin == projet.resolve()):
            self.ouvrir_projet(projet, ouvrir_principal=False)
            if not (self.projet and self.projet.chemin == projet.resolve()):
                return
        for c in copies:
            ed = self.ouvrir_fichier(c["chemin"])
            if ed is None or ed.toPlainText() == c["texte"]:
                continue
            curseur = QTextCursor(ed.document())  # une seule étape : Ctrl+Z revient au fichier enregistré
            curseur.select(QTextCursor.SelectionType.Document)
            curseur.insertText(c["texte"])
            self._secours[ed.chemin] = c["texte"]
        self.toast.montrer(f"✔ {len(copies)} fichier{'s' if len(copies) > 1 else ''} récupéré"
                           f"{'s' if len(copies) > 1 else ''} : vérifie puis Ctrl+S", 3500)

    def _fermer_tous_onglets(self) -> bool:
        while self.onglets.count():
            if not self.fermer_onglet(0):
                return False
        return True

    def aller_a(self, chemin: Path, ligne: int):
        if not self.projet:
            return
        if not chemin.is_absolute():
            chemin = self.projet.chemin / chemin
        try:
            chemin = self.projet.chemin_sur(str(chemin.resolve().relative_to(self.projet.chemin)))
        except (ValueError, ErreurProjet):
            return  # erreur dans une bibliothèque externe : on n'ouvre pas
        ed = self.ouvrir_fichier(chemin)
        if ed:
            ed.aller_ligne(ligne)

    # ======================================================================
    # Cartes et ports
    # ======================================================================
    def charger_cartes(self):
        def fin(cartes):
            self.cartes = cartes
            self.rafraichir_projets()  # noms lisibles des cartes sur l'Accueil
            self.cb_carte.clear()
            for c in cartes:
                self.cb_carte.addItem(f"{c['name']}  ({c['fqbn']})", c["fqbn"])
            if not cartes:
                self.lbl_detect.setText("Aucun support de carte installé. "
                                        "Clique sur « Installer le support d'une carte… » (ex : arduino:avr).")
            if self.projet:
                self._selectionner_carte(self.projet.meta.get("fqbn", ""))
            self.detecter()
        self.cli.lister_cartes(fin)

    def _selectionner_carte(self, fqbn):
        i = self.cb_carte.findData(fqbn) if fqbn else -1
        self.cb_carte.setCurrentIndex(i)
        if i < 0 and fqbn:
            self.cb_carte.setEditText(fqbn)
        self._maj_etat()

    def _carte_choisie(self, _i):
        if self.projet:
            self.projet.meta["fqbn"] = self.cb_carte.currentData() or ""
            self.projet.sauver_meta()
        self._maj_etat()

    def _port_choisi(self, _i):
        port = self.cb_port.currentData() or ""
        self.moniteur.definir_port(port)
        if self.projet:
            self.projet.meta["port"] = port
            self.projet.sauver_meta()
        self._maj_detection()
        self._maj_etat()

    def detecter(self):
        if self.cli.est_occupe:
            return
        self.cli.lister_ports(self._ports_recus)

    def _ports_recus(self, ports):
        self.ports = [p for p in ports if p["protocole"] == "serial"]
        self._remplir_ports()

    def _remplir_ports(self):
        voulu = self.cb_port.currentData() or (self.projet.meta.get("port", "") if self.projet else "")
        self.cb_port.clear()
        for p in self.ports:
            carte = ", ".join(c["name"] for c in p["cartes"]) or p["label"]
            self.cb_port.addItem(f"{p['port']} — {carte}", p["port"])
        # ports connus du système mais pas encore listés par arduino-cli
        for nom in sorted(self.ports_systeme - {p["port"] for p in self.ports}):
            self.cb_port.addItem(nom, nom)
        i = self.cb_port.findData(voulu)
        if i < 0 and self.cb_port.count() == 1:
            i = 0
        self.cb_port.setCurrentIndex(i)
        self.moniteur.definir_port(self.cb_port.currentData() or "")
        self._maj_detection()
        self._maj_etat()

    def _info_port(self, port):
        return next((p for p in self.ports if p["port"] == port), None)

    def _maj_detection(self):
        info = self._info_port(self.cb_port.currentData())
        if info and info["cartes"]:
            self.lbl_detect.setText("Détectée : " + ", ".join(f"{c['name']}" for c in info["cartes"]))
        elif info or self.cb_port.currentData():
            self.lbl_detect.setText("Carte non identifiée (clone ou ESP ?) : choisis-la manuellement.")
        else:
            self.lbl_detect.setText("Aucune carte branchée.")

    def utiliser_detectee(self):
        info = self._info_port(self.cb_port.currentData())
        if not info or not info["cartes"] or not info["cartes"][0]["fqbn"]:
            QMessageBox.information(self, "Détection", "Aucune carte identifiée automatiquement sur ce port.")
            return
        fqbn = info["cartes"][0]["fqbn"]
        if self.cb_carte.findData(fqbn) < 0:
            core = ":".join(fqbn.split(":")[:2])
            if QMessageBox.question(self, "Support manquant",
                                    f"Le support « {core} » n'est pas installé. L'installer ?") \
                    == QMessageBox.StandardButton.Yes:
                self._installer_core(core)
            return
        self._selectionner_carte(fqbn)
        self._carte_choisie(0)

    def _surveiller_ports(self):
        actuels = {p.portName() if sys.platform == "win32" else p.systemLocation()
                   for p in QSerialPortInfo.availablePorts()}
        if actuels != self.ports_systeme:
            self.ports_systeme = actuels
            if self.cli.disponible() and not self.cli.est_occupe:
                self.detecter()
            else:
                self._remplir_ports()

    def installer_core(self):
        core, ok = QInputDialog.getText(
            self, "Installer le support", "Identifiant (ex : arduino:avr, arduino:renesas_uno, "
            "esp32:esp32, esp8266:esp8266) :", text="arduino:avr")
        if ok and re.fullmatch(r"[\w.-]+:[\w.-]+(@[\w.-]+)?", core.strip()):
            self._installer_core(core.strip())

    def _installer_core(self, core):
        self.d_sortie.raise_()
        self.cli.installer_core(core, lambda ok, _: (
            self.console.ecrire(f"Support {core} installé." if ok else f"Échec de l'installation de {core} "
                                "(pour ESP, ajoute d'abord les URLs dans Paramètres).", "ok" if ok else "err"),
            ok and self.charger_cartes()))

    def installer_lib(self):
        """Gestionnaire de bibliothèques (fenêtre non modale) : recherche, installation, mise à jour."""
        from .gestion_libs import DialogueBibliotheques
        if getattr(self, "_libs", None) is None:
            self._libs = DialogueBibliotheques(self.cli, self)
        self._libs.show()
        self._libs.raise_()
        self._libs.activateWindow()
        self._libs.actualiser()

    # ======================================================================
    # Compilation et téléversement
    # ======================================================================
    def _pret(self) -> str | None:
        if not self._projet_requis():
            return None
        fqbn = self.cb_carte.currentData()
        if not fqbn:
            QMessageBox.warning(self, "Carte", "Choisis d'abord une carte dans le panneau « Carte ».")
            return None
        if not self.tout_enregistrer():
            return None
        return fqbn

    def verifier(self, puis=None, effacer=True):
        fqbn = self._pret()
        if not fqbn:
            return
        if effacer:
            self.console.clear()
        self.d_sortie.raise_()
        self._controle_broches(fqbn)
        self.console.ecrire(f"Compilation de {self.projet.nom} pour {fqbn}…", "info")
        self._etape = "Compilation…"
        self._placer_bande()
        self.bande.demarrer()

        def fin(ok, sortie):
            if not puis or not ok:
                self._etape = ""
                self.bande.terminer(ok)
            self._noter("derniere_compilation", {"ok": ok})
            if ok:
                self._afficher_memoire(memoire(sortie))
            self.console.ecrire("✔ Compilation réussie." if ok else
                                "✘ Échec de la compilation (double-clic sur une erreur pour y aller).",
                                "ok" if ok else "err")
            if not puis or not ok:
                self.toast.montrer("✔ Compilation réussie" if ok else "✘ Échec de la compilation", 2200)
            if ok and puis:
                puis()
        self.cli.compiler(self.projet.chemin, fqbn, self.projet.dossier_build, fin)

    # ======================================================================
    # Rechercher / remplacer
    # ======================================================================
    def rechercher(self, fichier_seul: bool):
        if not self._projet_requis():
            return
        ed = self.onglets.currentWidget()
        selection = ed.textCursor().selectedText() if isinstance(ed, EditeurCode) else ""
        self.d_recherche.show()
        self.d_recherche.raise_()
        self.recherche.preparer(selection, fichier_seul and isinstance(ed, EditeurCode))

    def _aller_resultat(self, chemin, ligne, col, longueur):
        ed = self.ouvrir_fichier(Path(chemin))
        if not ed:
            return
        bloc = ed.document().findBlockByNumber(ligne - 1)
        c = QTextCursor(bloc)
        c.setPosition(bloc.position() + col)
        c.setPosition(bloc.position() + col + longueur, QTextCursor.MoveMode.KeepAnchor)
        ed.setTextCursor(c)
        ed.centerCursor()

    def _remplacer_fichiers(self, nouveaux: dict):
        faits, refuses = 0, []
        for chemin, texte in nouveaux.items():
            ed = self.ouvrir_fichier(Path(chemin))
            if ed is None or ed.isReadOnly():
                refuses.append(Path(chemin).name)
                continue
            ed.remplacer_tout(texte)  # une étape annulable (Ctrl+Z), non enregistrée
            faits += 1
        self.toast.montrer(f"Remplacé dans {faits} fichier(s) — rien n'est enregistré, Ctrl+Z pour annuler", 3200)
        if refuses:
            self.console.ecrire("Non modifiés (lecture seule) : " + ", ".join(refuses), "warn")

    def _alertes_broches(self, fqbn) -> list:
        try:
            return broches.analyser(self._fichiers_projet(), fqbn, self.projet.chemin)
        except Exception:  # l'analyse ne doit jamais bloquer une compilation
            return []

    def _controle_broches(self, fqbn):
        self.moniteur.caler_vitesse()
        alertes = self._alertes_broches(fqbn)
        if alertes:
            self.console.ecrire(f"Contrôle des broches : {len(alertes)} remarque(s) (double-clic pour y aller).", "warn")
            for a in alertes:
                self.console.ecrire(f"{a.fichier}:{a.ligne}: {'⚠ ' if a.grave else ''}{a.texte}", "warn")
        for r in self.panneau_circuit.graves():  # le circuit dit : risque pour le matériel
            self.console.ecrire(f"⚠ Circuit : {r}", "warn")

    def _afficher_memoire(self, mem: dict):
        self.jauges.definir(mem)
        if "ram" in mem:
            u, m = mem["ram"]
            if u / m > SEUIL_RAM:
                self.console.ecrire(
                    f"⚠ RAM remplie à {round(100 * u / m)} % : il ne reste que {m - u} octets pour les variables "
                    "locales. Au-delà de 75 %, la carte peut planter ou se comporter au hasard. Astuce : "
                    "Serial.print(F(\"texte\")) garde les textes dans la Flash.", "warn")

    def televerser(self):
        if self.cli_session:
            QMessageBox.information(self, "Session en cours",
                                    "Tu travailles sur le projet de l'hôte : il n'est pas envoyé sur ta carte pendant la "
                                    "session (il peut changer à tout moment). « Vérifier » reste disponible.\n\n"
                                    "Si l'hôte t'autorise à récupérer une copie, tu l'obtiendras à la fin de la session "
                                    "et tu pourras la téléverser en toute sécurité.")
            return
        fqbn = self._pret()
        if not fqbn:
            return
        port = self.cb_port.currentData()
        if not port:
            QMessageBox.warning(self, "Port", "Aucun port sélectionné. Branche la carte puis « Actualiser ».")
            return
        if self.cli.est_occupe:
            return
        # nouvelle détection juste avant d'écrire, pour être sûr de la carte branchée
        self.cli.lister_ports(lambda ports: self._confirmer_televersement(ports, fqbn, port))

    def _confirmer_televersement(self, ports, fqbn, port):
        self.ports = [p for p in ports if p["protocole"] == "serial"] or self.ports
        if port not in {p["port"] for p in ports} | self.ports_systeme:
            QMessageBox.warning(self, "Port", f"{port} n'est plus détecté. Vérifie le câble USB.")
            self._remplir_ports()
            return
        info = self._info_port(port)
        alerte = ""
        if info and info["cartes"]:
            detectees = [c["fqbn"] for c in info["cartes"] if c["fqbn"]]
            if detectees and fqbn not in detectees:
                alerte = (f"⚠ La carte détectée sur {port} est « {info['cartes'][0]['name']} » "
                          f"({detectees[0]}) mais tu as choisi {fqbn}. Un programme compilé pour une "
                          "autre carte peut échouer, ou faire fonctionner les broches de façon imprévue.")
        nom = self.cb_carte.currentText().split("  (")[0]
        cle = f"{self.projet.chemin}|{fqbn}|{port}"
        remarques = [f"{a.fichier}, ligne {a.ligne} : {a.texte}" for a in self._alertes_broches(fqbn) if a.grave]
        remarques += [f"Circuit : {r}" for r in self.panneau_circuit.graves()]
        if alerte or remarques or cle not in self.checklist_ok:
            d = DialogueTeleversement(self.projet.nom, fqbn, nom, port, alerte, self, remarques)
            if not d.exec():
                self.console.ecrire("Téléversement annulé.", "info")
                return
            if d.memoriser.isChecked():
                self.checklist_ok.add(cle)

        self.console.clear()
        reconnecter = self.moniteur.connecte and self.moniteur.port_nom == port
        self.moniteur.fermer()  # le port doit être libre pendant l'écriture
        try:
            archive = self.projet.sauvegarder()
            self.console.ecrire(f"Sauvegarde : {archive.name}", "info")
        except OSError as e:
            self.console.ecrire(f"Sauvegarde impossible ({e}), téléversement annulé.", "err")
            return

        def apres_compilation():
            self.console.ecrire(f"Téléversement vers {port}… ne débranche pas la carte.", "info")
            self._avancement = Avancement()
            self._etape = self._avancement.texte()
            self.bande.demarrer()
            self.cli.sortie.connect(self._suivre_televersement)

            def fin(ok, _):
                try:
                    self.cli.sortie.disconnect(self._suivre_televersement)
                except (RuntimeError, TypeError):
                    pass
                self._etape = ""
                self.bande.terminer(ok)
                if ok:
                    self._noter("dernier_televersement", {"carte": fqbn, "port": port})
                self.console.ecrire("✔ Téléversement réussi et vérifié." if ok else
                                    "✘ Échec du téléversement. Vérifie le port, le câble et la carte "
                                    "(pour certains ESP32 : maintiens BOOT pendant l'envoi).",
                                    "ok" if ok else "err")
                self.toast.montrer("✔ Téléversement réussi" if ok else "✘ Échec du téléversement", 2600)
                if ok and reconnecter:
                    QTimer.singleShot(1500, lambda: self.moniteur.btn.setChecked(True))
            self.cli.televerser(self.projet.chemin, fqbn, port, self.projet.dossier_build, fin)

        self.verifier(puis=apres_compilation, effacer=False)

    def _suivre_televersement(self, texte, _genre=""):
        """Étape et pourcentage lus dans la sortie d'arduino-cli : bande de progression et barre d'état."""
        self._avancement.lire(texte)
        if self._avancement.fraction is not None:
            self.bande.avancer(self._avancement.fraction)
        if self._avancement.texte() != self._etape:
            self._etape = self._avancement.texte()
            self._maj_etat(self._etape)

    def _placer_bande(self):
        """Juste sous la barre d'outils (ou sous le menu si elle est cachée ou rangée sur un côté)."""
        tb = getattr(self, "barre", None)
        if tb and tb.isVisible() and not tb.isFloating() \
                and self.toolBarArea(tb) == Qt.ToolBarArea.TopToolBarArea:
            y = tb.geometry().bottom() + 1
        else:
            y = self.menuBar().geometry().bottom() + 1
        self.bande.setGeometry(0, y, self.width(), self.bande.HAUTEUR)
        self.bande.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "bande"):
            self._placer_bande()

    def sauvegarde_manuelle(self):
        if self._projet_requis() and self.tout_enregistrer():
            self.console.ecrire(f"Sauvegarde : {self.projet.sauvegarder().name}", "ok")

    # ======================================================================
    # Divers
    # ======================================================================
    def _maj_occupe(self, occupe):
        for a in (self.a_verifier, self.a_televerser, self.a_nouveau):
            a.setEnabled(not occupe)
        self.a_arreter.setEnabled(occupe)
        self._maj_etat((self._etape or "En cours…") if occupe else "")

    def _maj_etat(self, extra=""):
        carte = self.cb_carte.currentText().split("  (")[0] if self.cb_carte.currentData() else ""
        port = self.cb_port.currentData() or ""
        self.explorateur.definir_carte("  ·  ".join(x for x in (carte or "Carte non choisie", port) if x)
                                       if self.projet else "")
        morceaux = [self.projet.nom if self.projet else "Aucun projet",
                    self.cb_carte.currentData() or "carte ?", self.cb_port.currentData() or "port ?"]
        if self.partage.actif:
            morceaux.append("📱 app iPhone active")
        if extra:
            morceaux.append(extra)
        self.lbl_etat.setText("   |   ".join(morceaux))

    def _noter(self, cle, valeur):
        """Historique affiché dans l'app iPhone."""
        if self.projet:
            self.projet.meta[cle] = {"date": datetime.datetime.now().isoformat(timespec="minutes"), **valeur}
            self.projet.sauver_meta()

    def activer_partage(self, actif) -> bool:
        if not actif:
            self.partage.arreter()
        else:
            try:
                self.partage.demarrer()
            except OSError as e:
                self.console.ecrire(f"App iPhone : impossible de démarrer ({e}).", "err")
        self._maj_etat()
        return self.partage.actif

    def app_iphone(self):
        DialogueIphone(self.partage, self.r, self.activer_partage, self).exec()

    # ======================================================================
    # Assistant
    # ======================================================================
    # --- sessions à plusieurs ------------------------------------------------------
    def montrer_session(self):
        self.d_session.show()
        self.d_session.raise_()

    def _bloque_membre(self, quoi) -> bool:
        if self.cli_session:
            QMessageBox.information(self, "Session", f"Pendant une session, seul l'hôte peut {quoi}.")
            return True
        return False

    def _bloque_hote(self, quoi) -> bool:
        if self.srv_session:
            QMessageBox.information(self, "Session", f"Ferme d'abord la session pour {quoi}.")
            return True
        return False

    def _rel(self, chemin: Path) -> str | None:
        try:
            return Path(chemin).resolve().relative_to(self.projet.chemin).as_posix()
        except (ValueError, AttributeError):
            return None

    def _lier_session(self, ed):
        rel = self._rel(ed.chemin)
        if self.srv_session and rel in self.srv_session.docs:
            LiaisonEditeur(ed, rel, self.srv_session.docs[rel], self.srv_session.maj_locale,
                           self.srv_session.curseur_local)
        elif self.cli_session and rel in self.cli_session.docs:
            LiaisonEditeur(ed, rel, self.cli_session.docs[rel], self.cli_session.maj_locale,
                           self.cli_session.curseur_local, not self.cli_session.droits.get("modifier"))

    def _partager_nouveaux(self, fichiers):
        if self.srv_session:
            for f in fichiers:
                rel = self._rel(f)
                if rel and session.nom_sur(rel):
                    self.srv_session.ajouter_fichier(rel, Path(f).read_text(encoding="utf-8", errors="replace"))

    def _curseur_distant(self, membre, f, octets, nom, couleur):
        for ed in self._editeurs():
            if getattr(ed, "liaison", None) and ed.liaison.nom == f:
                ed.liaison.curseur_distant(membre, nom, couleur, octets if octets >= 0 else None)
            elif getattr(ed, "liaison", None) and octets >= 0:
                ed.liaison.curseur_distant(membre, nom, couleur, None)  # il est passé sur un autre fichier

    def ouvrir_session(self):
        if not self._projet_requis() or self.srv_session or self.cli_session:
            return
        if not self.tout_enregistrer():
            return
        d = SessionUI.DialogueOuvrir(self.r, self.projet.nom, self)
        if not d.exec():
            return
        self._droits_session = d.droits()
        fichiers = {}
        for f in self.projet.fichiers():
            rel = self._rel(f)
            if rel and session.nom_sur(rel):
                fichiers[rel] = f.read_text(encoding="utf-8", errors="replace")
        try:
            self.projet.sauvegarder()  # point de retour avant que d'autres modifient le projet
        except OSError:
            pass
        srv = session.ServeurSession(self.projet.nom, fichiers, self.r.value("pseudo"), d.portee.currentData(),
                                     d.port.value(), self)
        if not srv.demarrer():
            QMessageBox.warning(self, "Session", "Impossible d'ouvrir la session (port déjà utilisé ?).")
            return
        self.srv_session = srv
        p = self.panneau_session
        srv.demande.connect(lambda i, n, a: (self.montrer_session(), self.toast.montrer(f"{n} veut rejoindre la session",
                                                                                         3000)))
        srv.membres_changes.connect(lambda: p.maj_membres(srv.membres()))
        srv.chat.connect(p.ajouter_message)
        srv.chat_supprime.connect(p.retirer_message)
        srv.journal.connect(p.message_systeme)
        noms = lambda m: next(((c.nom, c.couleur) for c in srv.connexions.values() if c.id == m), ("?", "#888"))
        srv.curseur.connect(lambda m, f, o: self._curseur_distant(m, f, o, *noms(m)))
        for ed in self._editeurs():
            self._lier_session(ed)
        adresses = ", ".join(f"{a}:{srv.port}" for a in session.mes_adresses()) or f"port {srv.port}"
        p.definir_portee_actuelle(srv.portee)
        p.montrer("hote", f"<b>Session ouverte</b> · {html.escape(self.projet.nom)}", srv.code,
                  f"Adresse : {adresses}<br>Donne le code aux personnes invitées.", srv.portee)
        p.maj_membres(srv.membres())
        p.message_systeme("Session ouverte. Windows peut demander d'autoriser Cuivre Studio sur le réseau : "
                          "accepte pour les réseaux privés.")
        self.montrer_session()

    def rejoindre_session(self):
        if self.srv_session or self.cli_session:
            return
        d = SessionUI.DialogueRejoindre(self.r, self)
        if not d.exec():
            return
        adresse, port = d.cible()
        cli = session.ClientSession(self)
        self.cli_session = cli
        p = self.panneau_session
        p.montrer("membre", "<b>Connexion…</b>")
        cli.etat.connect(lambda t: p.titre.setText(f"<b>{html.escape(t)}</b>"))
        cli.bienvenue.connect(self._session_bienvenue)
        cli.membres_changes.connect(p.maj_membres)
        cli.chat.connect(p.ajouter_message)
        cli.chat_supprime.connect(p.retirer_message)
        cli.erreur.connect(lambda t: (p.message_systeme(t), self.toast.montrer(t, 2600)))
        cli.droits_changes.connect(self._session_droits)
        cli.fichier_ajoute.connect(self._session_fichier_ajoute)
        cli.termine.connect(self._session_terminee)
        self._membres_vus = {}
        cli.membres_changes.connect(lambda l: self._membres_vus.update({m["id"]: (m["nom"], m["couleur"]) for m in l}))
        cli.curseur.connect(lambda m, f, o: self._curseur_distant(m, f, o, *self._membres_vus.get(m, ("?", "#888"))))
        self.montrer_session()
        cli.connecter(adresse, port, d.code.text(), self.r.value("pseudo"))

    def _session_bienvenue(self, msg):
        import tempfile
        cli = self.cli_session
        self._nom_session = "".join(c for c in str(msg.get("projet", "Session")) if c.isalnum() or c in " _-")[:40] \
            or "Session"
        dossier = Path(tempfile.mkdtemp(prefix="cuivre_session_")) / self._nom_session
        principal = None
        for rel, doc in cli.docs.items():
            f = dossier / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(doc.contenu(), encoding="utf-8")
            if f.suffix == ".ino" and "/" not in rel:
                principal = principal or f
        if principal and principal.stem != dossier.name:  # un croquis doit porter le nom de son dossier
            dossier = principal.parent
        self._projet_avant_session = self.projet.chemin if self.projet else None
        self._changement_session = True
        try:
            if not self._fermer_tous_onglets():
                return cli.quitter()
            self.ouvrir_projet(dossier)
        finally:
            self._changement_session = False
        hote = html.escape(str(msg.get("hote", "")))
        self.panneau_session.montrer("membre", f"<b>Session de {hote}</b> · {html.escape(str(msg.get('projet', '')))}"
                                     f"<br><span>{'Tu peux modifier le code.' if cli.droits.get('modifier') else 'Lecture seule.'}"
                                     "</span>")
        for m in msg.get("chat", []):
            self.panneau_session.ajouter_message(m)
        self.toast.montrer(f"Tu as rejoint la session de {msg.get('hote', '')}", 2600)

    def _session_droits(self, droits):
        for ed in self._editeurs():
            if getattr(ed, "liaison", None):
                ed.setReadOnly(not droits.get("modifier"))
        self.panneau_session.message_systeme("L'hôte a changé tes droits : " + (
            "tu peux modifier le code." if droits.get("modifier") else "lecture seule.") + (
            "" if droits.get("chat") else " Chat désactivé."))

    def _session_fichier_ajoute(self, rel):
        if self.projet:
            f = self.projet.chemin / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(self.cli_session.docs[rel].contenu(), encoding="utf-8")
            self.rafraichir_projets()
            self.panneau_session.message_systeme(f"Nouveau fichier partagé : {rel}")

    def _session_terminee(self, raison, copie):
        cli, self.cli_session = self.cli_session, None
        for ed in self._editeurs():
            if getattr(ed, "liaison", None):
                ed.liaison.detacher()
                ed.document().setModified(False)
        self.panneau_session.montrer("")
        texte = raison
        cible = self._projet_avant_session
        if copie:
            racine = Path(self.r.value("racine"))
            nom = f"{getattr(self, '_nom_session', 'Session').replace(' ', '_')}_session_{datetime.datetime.now():%d-%m_%Hh%M}"
            dossier = racine / nom
            try:
                for rel, contenu in copie.items():
                    f = dossier / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(contenu, encoding="utf-8")
                principal = next((dossier / r for r in copie if r.endswith(".ino") and "/" not in r), None)
                if principal and principal.stem != dossier.name:
                    principal.rename(dossier / f"{dossier.name}.ino")
                cible = dossier
                texte += f"\n\nUne copie du projet a été enregistrée dans tes projets : « {nom} »."
            except OSError as e:
                texte += f"\n\nLa copie n'a pas pu être enregistrée : {e}"
        self._changement_session = True
        try:
            self._fermer_tous_onglets_sans_question()
            if cible and Path(cible).exists():
                self.ouvrir_projet(Path(cible))
            else:
                self.montrer_accueil()
        finally:
            self._changement_session = False
        self.rafraichir_projets()
        QMessageBox.information(self, "Session terminée", texte)

    def _fermer_tous_onglets_sans_question(self):
        while self.onglets.count():
            ed = self.onglets.widget(0)
            ed.document().setModified(False)
            self.onglets.removeTab(0)
            ed.deleteLater()

    def fermer_session(self, confirmer=True):
        if self.cli_session:
            if confirmer and QMessageBox.question(self, "Quitter la session", "Quitter la session ?") \
                    != QMessageBox.StandardButton.Yes:
                return
            self.cli_session.quitter()
            return
        srv = self.srv_session
        if not srv:
            return
        garder = True
        if confirmer:
            boite = QMessageBox(QMessageBox.Icon.Question, "Fermer la session",
                                "Fermer la session ? Les participants sont déconnectés (ceux que tu as autorisés "
                                "reçoivent une copie).\n\nGarder dans ton projet les modifications faites pendant "
                                "la session ?", QMessageBox.StandardButton.Cancel, self)
            oui = boite.addButton("Fermer et garder", QMessageBox.ButtonRole.AcceptRole)
            non = boite.addButton("Fermer sans garder", QMessageBox.ButtonRole.DestructiveRole)
            boite.exec()
            if boite.clickedButton() not in (oui, non):
                return
            garder = boite.clickedButton() is oui
        srv.fermer()
        self.srv_session = None
        ouverts = {}
        for ed in self._editeurs():
            if getattr(ed, "liaison", None):
                ed.liaison.detacher()
            ouverts[self._rel(ed.chemin)] = ed
        for rel, doc in srv.docs.items():
            ed = ouverts.get(rel)
            if garder:
                if ed:
                    ed.enregistrer()
                else:
                    try:
                        (self.projet.chemin / rel).write_text(doc.contenu(), encoding="utf-8", newline="\n")
                    except OSError:
                        pass
            elif ed:
                ed.charger()  # retour à la version enregistrée avant la session
        self.panneau_session.montrer("")
        self.rafraichir_projets()
        self.toast.montrer("Session fermée" + (" · modifications gardées" if garder else ""), 2400)

    def aide_montage(self):
        """Fenêtre non modale : on peut câbler en gardant le code sous les yeux."""
        from .montage import DialogueMontage
        if getattr(self, "_montage", None) is None:
            self._montage = d = DialogueMontage(theme.get(self.r.value("theme")), self._fichiers_projet,
                                                lambda: self.cb_carte.currentData(), self)
            d.inserer_code.connect(self._inserer_exemple)
            d.ajouter_notes.connect(self._ajouter_notes)
            d.demander.connect(lambda txt: (self.montrer_assistant(), self.assistant.envoyer(txt)))
            d.ajouter_circuit.connect(self._montage_vers_circuit)
        self._montage.definir_theme(theme.get(self.r.value("theme")))
        self._montage.show()
        self._montage.raise_()
        self._montage.activateWindow()

    def montrer_circuit(self):
        self.d_circuit.show()
        self.d_circuit.raise_()
        self.panneau_circuit.saisie.setFocus()

    def _chercher_bibliotheque(self, nom):
        self.installer_lib()
        self._libs.recherche.setText(nom)
        self._libs.chercher()

    def _inserer_exemple(self, code):
        ed = self.onglets.currentWidget()
        if not ed:
            QMessageBox.information(self, "Code d'exemple", "Ouvre d'abord un fichier du projet.")
            return
        if ed.textCursor().hasSelection() or ed.toPlainText().strip():
            rep = QMessageBox.question(self, "Code d'exemple",
                                       f"Insérer le code d'exemple à la position du curseur dans {ed.chemin.name} ?\n"
                                       "(Rien n'est remplacé ; Ctrl+Z pour annuler.)")
            if rep != QMessageBox.StandardButton.Yes:
                return
        self._inserer_code(code)
        self.toast.montrer("Code d'exemple inséré")

    def _montage_vers_circuit(self, ids):
        if not self._projet_requis():
            return
        self.panneau_circuit.ajouter_ids(ids)
        self.montrer_circuit()
        self.toast.montrer("Composants ajoutés au circuit du projet")

    def _ajouter_notes(self, texte):
        if not self._projet_requis():
            return
        actuel = self.notes.toPlainText().rstrip()
        self.notes.setPlainText((actuel + "\n\n" if actuel else "") + texte + "\n")
        self.d_notes.show()
        self.d_notes.raise_()
        self.toast.montrer("Montage ajouté aux notes")

    def montrer_assistant(self):
        self.d_assistant.show()
        self.d_assistant.raise_()
        self.assistant.saisie.setFocus()

    def _contexte_assistant(self) -> dict:
        if not self.projet:
            return {}
        ouverts = {ed.chemin: ed.toPlainText() for ed in self._editeurs()}
        contenus = {}
        for f in self.projet.fichiers():
            rel = f.relative_to(self.projet.chemin).as_posix()
            try:
                contenus[rel] = ouverts.get(f) if f in ouverts else f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        ed = self.onglets.currentWidget()
        return {"projet": self.projet, "fqbn": self.cb_carte.currentData(),
                "fichiers": list(contenus), "contenus": contenus,
                "courant": (ed.chemin.relative_to(self.projet.chemin).as_posix()
                            if ed and self.projet.chemin in ed.chemin.parents else None),
                "console": self.console.toPlainText()[-4000:], "circuit": self.panneau_circuit.texte()}

    def montrer_raccourcis(self):
        self.d_raccourcis.show()
        self.d_raccourcis.raise_()
        self.raccourcis.focus_recherche()

    def _inserer_raccourci(self, code):
        ed = self.onglets.currentWidget()
        if not ed:
            QMessageBox.information(self, "Raccourcis", "Ouvre d'abord un fichier pour y insérer du code.")
            return
        ed.inserer_raccourci(code)
        ed.setFocus()

    def _inserer_code(self, code):
        ed = self.onglets.currentWidget()
        if ed:
            ed.insertPlainText(code)
            ed.setFocus()

    def appliquer_proposition(self, rel: str, contenu: str):
        """Applique un fichier proposé par Claude, après affichage de la différence."""
        if not self.projet:
            return
        chemin_rel = Path(rel)
        try:
            cible = self.projet.chemin_sur(rel)
            if (chemin_rel.suffix not in (".ino", ".h", ".hpp", ".cpp", ".c")
                    or not nom_valide(chemin_rel.stem)
                    or chemin_rel.parent.as_posix() not in (".", "src")):
                raise ErreurProjet("emplacement non autorisé")
        except ErreurProjet as e:
            QMessageBox.warning(self, "Assistant", f"Impossible d'appliquer à « {rel} » : {str(e).rstrip('.')}.")
            return
        ed = next((e for e in self._editeurs() if e.chemin == cible), None)
        ancien = ed.toPlainText() if ed else (cible.read_text(encoding="utf-8", errors="replace")
                                              if cible.exists() else "")
        if ancien == contenu:
            QMessageBox.information(self, "Assistant", f"{rel} est déjà identique à la proposition.")
            return
        t = theme.get(self.r.value("theme"))
        if not DialogueDiff(rel, ancien, contenu, t, self.assistant.police, self).exec():
            return
        try:
            self.projet.sauvegarder()
            if not cible.exists():
                cible.parent.mkdir(exist_ok=True)
                cible.write_text("", encoding="utf-8")
                self.rafraichir_projets()
        except OSError as e:
            QMessageBox.warning(self, "Assistant", f"Échec : {e}")
            return
        ed = self.ouvrir_fichier(cible)
        if ed:
            ed.remplacer_tout(contenu)
            self.console.ecrire(f"✦ Modifications appliquées à {rel} — Ctrl+Z pour annuler, Ctrl+S pour enregistrer.",
                                "info")

    def parametres(self):
        ancienne = self.racine
        if DialogueParametres(self.r, self).exec():
            if not self.racine:
                self.r.setValue("racine", ancienne)
            Path(self.racine).mkdir(parents=True, exist_ok=True)
            if self.racine != ancienne:
                if self._fermer_tous_onglets():
                    self.projet = None
                self.rafraichir_projets()
            if self.cli.disponible():
                self.charger_cartes()
            self.assistant.rendre()

    def arreter(self) -> bool:
        if not self.cli.est_occupe:
            return True
        if QMessageBox.warning(
                self, "Arrêter ?", "Interrompre un téléversement peut laisser la carte avec un programme "
                "incomplet (il suffira de téléverser à nouveau). Arrêter quand même ?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return False
        self.cli.arreter()
        return True

    # ======================================================================
    # Mises à jour
    # ======================================================================
    def _construire_bandeau(self):
        self.bandeau = QFrame(objectName="bandeau")
        h = QHBoxLayout(self.bandeau)
        h.setContentsMargins(14, 6, 8, 6)
        self.lbl_maj = QLabel()
        self.b_notes = QPushButton("Nouveautés", objectName="lienBandeau")
        self.b_notes.clicked.connect(self._montrer_notes)
        self.b_installer = QPushButton("Installer et redémarrer")
        self.b_installer.setDefault(True)
        self.b_installer.clicked.connect(self.installer_maj)
        b_plus_tard = QPushButton("Plus tard", objectName="lienBandeau")
        b_plus_tard.clicked.connect(self.bandeau.hide)
        h.addWidget(self.lbl_maj, 1)
        for b in (self.b_notes, self.b_installer, b_plus_tard):
            h.addWidget(b)
        self.bandeau.hide()
        self._centre.insertWidget(0, self.bandeau)
        self.maj_info = None
        self._installateur = None
        self._verif = self._telechargement = None

    def verifier_maj(self, silencieux=True):
        if self._verif and self._verif.isRunning():
            return
        self._verif = maj.Verification(self)
        self._verif.disponible.connect(self._maj_disponible)
        if not silencieux:
            self._verif.a_jour.connect(lambda: QMessageBox.information(
                self, "Mises à jour", f"Tu as déjà la dernière version ({__version__})."))
            self._verif.erreur.connect(lambda m: QMessageBox.warning(
                self, "Mises à jour", f"Impossible de vérifier les mises à jour :\n{m}"))
        self._verif.start()

    def _maj_disponible(self, info):
        self.maj_info = info
        self.lbl_maj.setText(f"✨  <b>{NOM} {info['version']}</b> est disponible "
                             f"(tu as la {__version__}).")
        self.b_installer.setText("Installer et redémarrer" if maj.est_installee() else "Télécharger")
        self.b_installer.setEnabled(True)
        self.bandeau.show()

    def _montrer_notes(self):
        if self.maj_info:
            QMessageBox.information(self, f"Nouveautés de la version {self.maj_info['version']}",
                                    self.maj_info["notes"] or "Pas de notes pour cette version.")

    def installer_maj(self):
        if not self.maj_info:
            return
        if not maj.est_installee():  # lancé avec python main.py : on ouvre la page
            QDesktopServices.openUrl(QUrl(maj.PAGE))
            return
        if self._installateur:
            self.close()
            return
        if self.cli.est_occupe:
            QMessageBox.information(self, "Mise à jour", "Une opération sur la carte est en cours : "
                                    "attends qu'elle se termine avant de mettre à jour.")
            return
        self.b_installer.setEnabled(False)
        self._telechargement = maj.Telechargement(self.maj_info, self)
        self._telechargement.progression.connect(
            lambda p: self.lbl_maj.setText(f"Téléchargement de {NOM} {self.maj_info['version']}… {p} %"))
        self._telechargement.erreur.connect(self._maj_erreur)
        self._telechargement.fini.connect(self._maj_prete)
        self._telechargement.start()

    def _maj_erreur(self, msg):
        self.lbl_maj.setText(f"⚠  Mise à jour impossible : {msg}")
        self.b_installer.setText("Réessayer")
        self.b_installer.setEnabled(True)

    def _maj_prete(self, chemin):
        self._installateur = chemin
        self.lbl_maj.setText(f"✔  {NOM} {self.maj_info['version']} est prête : l'appli va se fermer, "
                             "s'installer puis se rouvrir.")
        self.b_installer.setText("Installer maintenant")
        self.b_installer.setEnabled(True)
        self.close()  # demande d'enregistrer les fichiers modifiés ; si annulé, le bandeau reste

    def a_propos(self):
        dialogs.DialogueAPropos(maj.PAGE, self).exec()

    def basculer_plein_ecran(self, actif):
        """F11 : tout l'écran pour le code ; la disposition des panneaux est conservée."""
        if actif:
            self._etait_agrandie = self.isMaximized()
            self.showFullScreen()
            self.toast.montrer("Plein écran · F11 pour revenir", 2200)
        elif getattr(self, "_etait_agrandie", True):
            self.showMaximized()
        else:
            self.showNormal()

    def _accueillir(self):
        """Premier lancement : Bienvenue ; après une mise à jour : Nouveautés (une seule fois par version)."""
        if "--auto-test" in sys.argv:
            return
        vue = self.r.value("version_vue", "")
        self.r.setValue("version_vue", __version__)
        if vue == __version__:
            return
        if self._premier_lancement:
            dialogs.DialogueBienvenue(self.cli.disponible(), self).exec()
        else:
            dialogs.DialogueNouveautes(self).exec()

    def closeEvent(self, e):
        if self._installateur and self.cli.est_occupe:
            QMessageBox.information(self, "Mise à jour", "Opération en cours sur la carte : "
                                    "la mise à jour attendra qu'elle soit terminée.")
            e.ignore()
            return
        if not self.arreter() or not self._fermer_tous_onglets():
            e.ignore()
            return
        if self.srv_session or self.cli_session:
            if QMessageBox.question(self, "Session en cours", "Fermer l'appli met fin à la session. Continuer ?") \
                    != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            self.fermer_session(confirmer=False)
        self._sauver_notes()
        self.moniteur.fermer()
        self.cli.arreter()
        self.assistant.arreter()
        self.partage.arreter()
        self.r.setValue("geometrie", self.saveGeometry())
        self.r.setValue("disposition", self._etat_editeur if self.pile.currentWidget() is self.accueil
                        and getattr(self, "_etat_editeur", None) else self.saveState())
        e.accept()
        if self._installateur:
            try:
                maj.lancer_installation(self._installateur)
            except (OSError, ValueError) as err:
                QMessageBox.warning(None, "Mise à jour", f"Installation impossible : {err}")
