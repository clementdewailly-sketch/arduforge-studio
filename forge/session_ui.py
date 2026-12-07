"""Panneau « Session » : ouvrir ou rejoindre une session, membres et droits, chat."""
import html
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox, QTextBrowser,
                               QToolButton, QVBoxLayout, QWidget)

from . import session as ss

AVERT = "#f59e0b"


def pseudo_defaut(reglages) -> str:
    return reglages.value("pseudo", "") or (os.environ.get("USERNAME") or os.environ.get("USER") or "Moi")[:24]


def confirmer_portee(parent, portee: str) -> bool:
    """Prévenir clairement avant d'ouvrir la session à plus que le réseau local."""
    if portee == "local":
        return True
    nom, texte = ss.PORTEES[portee]
    boite = QMessageBox(QMessageBox.Icon.Warning, "Sécurité réduite", f"<b>Ouvrir la session : {nom}</b><br><br>"
                        f"{texte}", QMessageBox.StandardButton.Cancel, parent)
    ok = boite.addButton("Je comprends, ouvrir", QMessageBox.ButtonRole.AcceptRole)
    if portee == "internet":
        boite.setInformativeText("Il faut aussi rediriger le port de la session sur ta box. Ferme la session dès "
                                 "que tu as fini : le port redevient alors inutile.")
    boite.exec()
    return boite.clickedButton() is ok


class DialogueOuvrir(QDialog):
    def __init__(self, reglages, projet: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ouvrir une session")
        self.r = reglages
        self.pseudo = QLineEdit(pseudo_defaut(reglages), maxLength=24)
        self.portee = QComboBox()
        for cle, (nom, _) in ss.PORTEES.items():
            self.portee.addItem(nom, cle)
        self.aide = QLabel(wordWrap=True, objectName="discret")
        self.portee.currentIndexChanged.connect(self._aide)
        self.port = QSpinBox(minimum=1024, maximum=65535, value=int(reglages.value("session_port", ss.PORT_DEFAUT)))
        self.modifier = QCheckBox("Peuvent modifier le code", checked=True)
        self.chat = QCheckBox("Peuvent écrire dans le chat", checked=True)
        self.copie = QCheckBox("Récupèrent une copie du projet à la fin", checked=False)
        f = QFormLayout()
        f.addRow("Ton prénom :", self.pseudo)
        f.addRow("Accessible depuis :", self.portee)
        f.addRow("", self.aide)
        f.addRow("Port :", self.port)
        f.addRow("Par défaut, les invités :", self.modifier)
        f.addRow("", self.chat)
        f.addRow("", self.copie)
        ok = QPushButton("Ouvrir la session", default=True)
        ok.clicked.connect(self._ok)
        annuler = QPushButton("Annuler")
        annuler.clicked.connect(self.reject)
        b = QHBoxLayout()
        b.addStretch()
        b.addWidget(annuler)
        b.addWidget(ok)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.addWidget(QLabel(f"Partager « {projet} »", objectName="grandTitre"))
        v.addWidget(QLabel("Ton PC héberge la session : les fichiers restent chez toi. Chaque arrivée doit être "
                           "acceptée, et tu peux changer les droits ou retirer quelqu'un à tout moment.",
                           wordWrap=True, objectName="discret"))
        v.addLayout(f)
        v.addLayout(b)
        self._aide()

    def _aide(self):
        cle = self.portee.currentData()
        couleur = "" if cle == "local" else f"color:{AVERT};"
        self.aide.setText(f"<span style='{couleur}'>{html.escape(ss.PORTEES[cle][1])}</span>")

    def _ok(self):
        if not confirmer_portee(self, self.portee.currentData()):
            return
        self.r.setValue("pseudo", self.pseudo.text().strip() or pseudo_defaut(self.r))
        self.r.setValue("session_port", self.port.value())
        self.accept()

    def droits(self):
        return {"modifier": self.modifier.isChecked(), "chat": self.chat.isChecked(), "copie": self.copie.isChecked()}


class DialogueRejoindre(QDialog):
    def __init__(self, reglages, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Rejoindre une session")
        self.setMinimumWidth(460)
        self.r = reglages
        self.decouverte = ss.Decouverte(self)
        self.liste = QListWidget()
        self.liste.setMinimumHeight(140)
        self.decouverte.sessions.connect(self._sessions)
        self.code = QLineEdit(placeholderText="XXXX-XXXX-XXXX", maxLength=16)
        self.pseudo = QLineEdit(pseudo_defaut(reglages), maxLength=24)
        self.adresse = QLineEdit(placeholderText="ex : 192.168.1.20 ou 100.101.2.3")
        self.port = QSpinBox(minimum=1, maximum=65535, value=ss.PORT_DEFAUT)
        self.manuel = QWidget()
        fm = QFormLayout(self.manuel)
        fm.setContentsMargins(0, 0, 0, 0)
        fm.addRow("Adresse de l'hôte :", self.adresse)
        fm.addRow("Port :", self.port)
        self.manuel.hide()
        autre = QToolButton(text="Autre réseau (adresse manuelle)…", objectName="lien")
        autre.clicked.connect(lambda: self.manuel.setVisible(not self.manuel.isVisible()))
        f = QFormLayout()
        f.addRow("Code de session :", self.code)
        f.addRow("Ton prénom :", self.pseudo)
        ok = QPushButton("Rejoindre", default=True)
        ok.clicked.connect(self._ok)
        annuler = QPushButton("Annuler")
        annuler.clicked.connect(self.reject)
        b = QHBoxLayout()
        b.addStretch()
        b.addWidget(annuler)
        b.addWidget(ok)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 16)
        v.addWidget(QLabel("Rejoindre une session", objectName="grandTitre"))
        v.addWidget(QLabel("SESSIONS SUR TON RÉSEAU", objectName="section"))
        v.addWidget(self.liste)
        v.addLayout(f)
        v.addWidget(autre, 0, Qt.AlignmentFlag.AlignLeft)
        v.addWidget(self.manuel)
        v.addLayout(b)
        self._sessions([])

    def _sessions(self, sessions):
        choisi = self.liste.currentItem().data(Qt.ItemDataRole.UserRole) if self.liste.currentItem() else None
        self.liste.clear()
        for s in sessions:
            it = QListWidgetItem(f"{s['projet']}   ·   hôte : {s['hote']}   ({s['adresse']})")
            it.setData(Qt.ItemDataRole.UserRole, (s["adresse"], s["port"]))
            self.liste.addItem(it)
            if choisi == (s["adresse"], s["port"]):
                self.liste.setCurrentItem(it)
        if not sessions:
            it = QListWidgetItem("Recherche des sessions ouvertes sur ce réseau…")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.liste.addItem(it)
        elif self.liste.currentRow() < 0:
            self.liste.setCurrentRow(0)

    def cible(self):
        if self.manuel.isVisible() and self.adresse.text().strip():
            return self.adresse.text().strip(), self.port.value()
        it = self.liste.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it and it.data(Qt.ItemDataRole.UserRole) else None

    def _ok(self):
        if not ss.normaliser_code(self.code.text()):
            QMessageBox.warning(self, "Code", "Le code fait 12 caractères, par exemple K7F2-9QXA-M3TD.")
            return
        if not self.cible():
            QMessageBox.warning(self, "Session", "Choisis une session dans la liste, ou indique l'adresse de l'hôte.")
            return
        self.r.setValue("pseudo", self.pseudo.text().strip() or pseudo_defaut(self.r))
        self.accept()

    def done(self, r):
        self.decouverte.arreter()
        super().done(r)


class PanneauSession(QWidget):
    """Contenu du panneau : état, code, portée, membres et droits, demandes, chat."""
    ouvrir = Signal()
    rejoindre = Signal()
    fermer = Signal()
    envoyer = Signal(str)
    portee_changee = Signal(str)
    accepter = Signal(str)
    refuser = Signal(str)
    exclure = Signal(str)
    droits = Signal(str, dict)
    supprimer = Signal(str)

    def __init__(self, theme_fn, parent=None):
        super().__init__(parent)
        self.theme_fn = theme_fn
        self.role = ""  # "", "hote", "membre"
        self.messages: list[dict] = []
        # --- accueil (aucune session) ---
        self.vide = QWidget()
        lv = QVBoxLayout(self.vide)
        lv.addWidget(QLabel("<b>Travailler à plusieurs</b><br>Ouvre ton projet aux autres : ils le modifient avec "
                            "toi en direct et vous discutez ici. Ton PC héberge tout, sans compte ni service en ligne.",
                            wordWrap=True))
        b1 = QPushButton("Ouvrir une session sur ce projet")
        b1.setObjectName("primaire")
        b1.clicked.connect(self.ouvrir)
        b2 = QPushButton("Rejoindre une session…")
        b2.clicked.connect(self.rejoindre)
        lv.addWidget(b1)
        lv.addWidget(b2)
        lv.addStretch()
        # --- session active ---
        self.actif = QWidget()
        la = QVBoxLayout(self.actif)
        la.setContentsMargins(0, 0, 0, 0)
        self.titre = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.bloc_code = QFrame(objectName="carteProjet")
        lc = QVBoxLayout(self.bloc_code)
        self.code = QLabel(textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
        self.code.setStyleSheet("font-size:22px; font-weight:700; letter-spacing:2px;")
        self.adresses = QLabel(objectName="discret", wordWrap=True)
        copier = QToolButton(text="Copier le code", objectName="lien")
        copier.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.code.text()))
        lc.addWidget(QLabel("CODE DE SESSION", objectName="section"))
        lc.addWidget(self.code)
        lc.addWidget(self.adresses)
        lc.addWidget(copier, 0, Qt.AlignmentFlag.AlignLeft)
        self.portee = QComboBox()
        for cle, (nom, _) in ss.PORTEES.items():
            self.portee.addItem(nom, cle)
        self.portee.activated.connect(self._portee)
        self.alerte = QLabel(wordWrap=True)
        self.ligne_portee = QWidget()
        lp = QHBoxLayout(self.ligne_portee)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.addWidget(QLabel("Accessible depuis"))
        lp.addWidget(self.portee, 1)
        self.demandes = QVBoxLayout()
        self.membres = QVBoxLayout()
        self.chat_vue = QTextBrowser(openLinks=False)
        self.chat_vue.anchorClicked.connect(lambda u: self.supprimer.emit(u.toString().split(":", 1)[-1]))
        self.saisie = QLineEdit(placeholderText="Écrire un message…", maxLength=2000)
        self.saisie.returnPressed.connect(self._envoyer)
        env = QPushButton("Envoyer")
        env.clicked.connect(self._envoyer)
        ls = QHBoxLayout()
        ls.addWidget(self.saisie, 1)
        ls.addWidget(env)
        self.b_fermer = QPushButton()
        self.b_fermer.clicked.connect(self.fermer)
        la.addWidget(self.titre)
        la.addWidget(self.bloc_code)
        la.addWidget(self.ligne_portee)
        la.addWidget(self.alerte)
        la.addLayout(self.demandes)
        la.addWidget(QLabel("PARTICIPANTS", objectName="section"))
        la.addLayout(self.membres)
        la.addWidget(QLabel("CHAT", objectName="section"))
        la.addWidget(self.chat_vue, 1)
        la.addLayout(ls)
        la.addWidget(self.b_fermer)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        v.addWidget(self.vide)
        v.addWidget(self.actif)
        self.montrer("")

    # --- états ---------------------------------------------------------------
    def montrer(self, role: str, titre="", code="", adresses="", portee="local"):
        self.role = role
        self.vide.setVisible(not role)
        self.actif.setVisible(bool(role))
        hote = role == "hote"
        self.bloc_code.setVisible(hote)
        self.ligne_portee.setVisible(hote)
        self.alerte.setVisible(hote)
        if role:
            self.titre.setText(titre)
            self.code.setText(code)
            self.adresses.setText(adresses)
            self.portee.setCurrentIndex(max(0, self.portee.findData(portee)))
            self._maj_alerte(portee)
            self.b_fermer.setText("Fermer la session" if hote else "Quitter la session")
        else:
            self.messages = []
            self.chat_vue.clear()
            self._vider(self.membres)
            self._vider(self.demandes)

    def _maj_alerte(self, portee):
        if portee == "local":
            self.alerte.setText(f"<span style='color:{self.theme_fn()['succes']}'>● Réseau local uniquement</span>")
        else:
            self.alerte.setText(f"<span style='color:{AVERT}'>▲ Sécurité réduite : {html.escape(ss.PORTEES[portee][0])}"
                                f". Ferme la session dès que vous avez fini.</span>")

    def _portee(self):
        cle = self.portee.currentData()
        if confirmer_portee(self, cle):
            self.portee_changee.emit(cle)
            self._maj_alerte(cle)
        else:
            self.portee.setCurrentIndex(self.portee.findData(self._portee_actuelle))

    def definir_portee_actuelle(self, portee):
        self._portee_actuelle = portee

    @staticmethod
    def _vider(lay):
        while lay.count():
            w = lay.takeAt(0).widget()
            if w:
                w.deleteLater()

    # --- membres et demandes ---------------------------------------------------
    def maj_membres(self, liste: list[dict]):
        self._vider(self.membres)
        self._vider(self.demandes)
        for m in liste:
            if m.get("etat") == "attente":
                self._demande(m)
                continue
            ligne = QWidget()
            h = QHBoxLayout(ligne)
            h.setContentsMargins(0, 2, 0, 2)
            pastille = QLabel("●")
            pastille.setStyleSheet(f"color:{m['couleur']};")
            h.addWidget(pastille)
            h.addWidget(QLabel(html.escape(m["nom"]) + ("  (hôte)" if m.get("hote") else "")), 1)
            if self.role == "hote" and not m.get("hote"):
                for cle, lib, aide in (("modifier", "✎", "Peut modifier le code"), ("chat", "💬", "Peut écrire dans le chat"),
                                       ("copie", "⤓", "Récupère une copie à la fin")):
                    b = QToolButton(text=lib, checkable=True, checked=bool(m["droits"].get(cle)), toolTip=aide)
                    b.setObjectName("pastille")
                    b.toggled.connect(lambda v, m=m, cle=cle: self.droits.emit(m["id"], {**m["droits"], cle: v}))
                    h.addWidget(b)
                ex = QToolButton(text="Retirer", objectName="lien")
                ex.clicked.connect(lambda _=False, m=m: self.exclure.emit(m["id"]))
                h.addWidget(ex)
            elif m.get("droits") and not m.get("hote"):
                h.addWidget(QLabel("modifie" if m["droits"].get("modifier") else "lecture seule", objectName="discret"))
            self.membres.addWidget(ligne)

    def _demande(self, m):
        cadre = QFrame(objectName="carteProjet")
        h = QHBoxLayout(cadre)
        h.addWidget(QLabel(f"<b>{html.escape(m['nom'])}</b> veut rejoindre<br>"
                           f"<span style='color:{self.theme_fn()['texte2']}'>depuis {m.get('adresse', '')}</span>"), 1)
        ok = QPushButton("Accepter")
        ok.setObjectName("primaire")
        ok.clicked.connect(lambda: self.accepter.emit(m["id"]))
        non = QPushButton("Refuser")
        non.clicked.connect(lambda: self.refuser.emit(m["id"]))
        h.addWidget(ok)
        h.addWidget(non)
        self.demandes.addWidget(cadre)

    # --- chat ------------------------------------------------------------------
    def _envoyer(self):
        t = self.saisie.text().strip()
        if t:
            self.envoyer.emit(t)
            self.saisie.clear()

    def ajouter_message(self, m: dict):
        self.messages.append(m)
        self._rendre_chat()

    def retirer_message(self, mid: str):
        self.messages = [m for m in self.messages if m.get("id") != mid]
        self._rendre_chat()

    def message_systeme(self, texte: str):
        self.messages.append({"id": "", "systeme": True, "texte": texte})
        self._rendre_chat()

    def _rendre_chat(self):
        t = self.theme_fn()
        morceaux = []
        for m in self.messages[-300:]:
            if m.get("systeme"):
                morceaux.append(f"<p style='color:{t['texte3']}; margin:4px 0'><i>{html.escape(m['texte'])}</i></p>")
                continue
            suppr = (f" <a href='suppr:{m['id']}' style='color:{t['texte3']}; text-decoration:none'>✕</a>"
                     if self.role == "hote" else "")
            morceaux.append(
                f"<p style='margin:5px 0'><b style='color:{m.get('couleur', t['accent'])}'>{html.escape(m['nom'])}</b>"
                f" <span style='color:{t['texte3']}'>{html.escape(m.get('heure', ''))}</span>{suppr}<br>"
                f"{html.escape(m['texte']).replace(chr(10), '<br>')}</p>")
        self.chat_vue.setHtml("".join(morceaux))
        self.chat_vue.verticalScrollBar().setValue(self.chat_vue.verticalScrollBar().maximum())
