"""Sessions à plusieurs : le PC de l'hôte sert le projet, les autres le rejoignent avec un code.

Sécurité :
- connexion chiffrée (WebSocket sur TLS 1.2+) avec un certificat créé pour la session ;
- le code de session (60 bits) n'est jamais envoyé : chacun prouve qu'il le connaît (HMAC) en y liant
  l'empreinte du certificat vu, ce qui empêche un intermédiaire de se faire passer pour l'hôte ;
- l'hôte accepte chaque arrivée, fixe les droits de chacun et peut exclure à tout moment ;
- seules les adresses de la portée choisie (réseau local par défaut) peuvent se connecter ;
- les modifications d'un membre sans droit d'édition sont refusées par l'hôte, pas seulement masquées.

Édition simultanée : chaque fichier est un document CRDT (pycrdt, compatible Yjs) ; les modifications
se fusionnent sans conflit, et « Annuler » ne revient que sur ses propres modifications.
"""
import base64
import datetime
import hashlib
import hmac
import json
import secrets
import time

from pycrdt import Doc, Text, UndoManager
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QTextCursor
from PySide6.QtNetwork import (QAbstractSocket, QHostAddress, QNetworkInterface, QSsl, QSslCertificate,
                               QSslConfiguration, QSslKey, QSslSocket, QUdpSocket)
from PySide6.QtWebSockets import QWebSocket, QWebSocketProtocol, QWebSocketServer

PORT_DEFAUT = 47611
PORT_DECOUVERTE = 47610
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford : sans I, L, O, U (pas de confusion)
MAX_MEMBRES = 16
MAX_MESSAGE = 4 * 1024 * 1024
MAX_FICHIER = 512 * 1024  # un croquis Arduino fait quelques Ko
COULEURS = ["#f59e0b", "#3b82f6", "#22c55e", "#a855f7", "#ec4899", "#06b6d4", "#eab308", "#ef4444"]
DROITS_DEFAUT = {"modifier": True, "chat": True, "copie": False}

PORTEES = {
    "local": ("Ce réseau local", "Seuls les appareils de ton réseau (même Wi-Fi ou même salle) peuvent rejoindre."),
    "prive": ("Réseaux privés et VPN", "Ajoute les autres réseaux privés et les VPN comme Tailscale. Sécurité un peu "
                                        "moindre : n'importe quel appareil de ces réseaux pourra tenter de se connecter."),
    "internet": ("Internet", "N'importe qui sur Internet peut tenter de se connecter si le port est ouvert sur ta box. "
                             "Le chiffrement et le code protègent la session, mais ton PC devient visible de "
                             "l'extérieur : à n'utiliser que le temps de la session."),
}


# --------------------------------------------------------------------------
# Outils
# --------------------------------------------------------------------------
def generer_code() -> str:
    c = "".join(secrets.choice(ALPHABET) for _ in range(12))
    return f"{c[:4]}-{c[4:8]}-{c[8:]}"


def normaliser_code(code: str) -> str:
    c = code.upper().replace("O", "0").replace("I", "1").replace("L", "1")
    c = "".join(ch for ch in c if ch in ALPHABET)
    return f"{c[:4]}-{c[4:8]}-{c[8:]}" if len(c) == 12 else ""


def preuve(code: str, qui: str, empreinte: bytes, ns: str, nc: str) -> str:
    message = b"|".join([qui.encode(), empreinte, ns.encode(), nc.encode()])
    return hmac.new(code.encode(), message, hashlib.sha256).hexdigest()


def certificat():
    """Certificat auto-signé créé pour la session (RSA 2048 : compris par tous les moteurs TLS de Qt, valable 2 jours)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Cuivre Studio — session")])
    maintenant = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - datetime.timedelta(minutes=5))
            .not_valid_after(maintenant + datetime.timedelta(days=2))
            .sign(cle, hashes.SHA256()))
    der = cert.public_bytes(serialization.Encoding.DER)
    pem_cle = cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                serialization.NoEncryption())
    return (QSslCertificate(der, QSsl.EncodingFormat.Der), QSslKey(pem_cle, QSsl.KeyAlgorithm.Rsa),
            hashlib.sha256(der).digest())


def _ipv4(adresse: QHostAddress) -> QHostAddress:
    """::ffff:192.168.1.5 -> 192.168.1.5"""
    s = adresse.toString()
    if s.lower().startswith("::ffff:") and "." in s:
        return QHostAddress(s[7:])
    return adresse


def adresse_autorisee(adresse: QHostAddress, portee: str) -> bool:
    a = _ipv4(adresse)
    if portee == "internet":
        return True
    if a.isLoopback():
        return True
    if portee == "prive":
        prives = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10",
                  "fc00::/7", "fe80::/10"]
        return any(a.isInSubnet(QHostAddress.parseSubnet(s)) for s in prives)
    # local : même sous-réseau qu'une de mes interfaces
    for interface in QNetworkInterface.allInterfaces():
        for e in interface.addressEntries():
            if e.ip().protocol() == a.protocol() and e.prefixLength() > 0 \
                    and a.isInSubnet(e.ip(), e.prefixLength()):
                return True
    return False


def mes_adresses() -> list[str]:
    res = []
    for a in QNetworkInterface.allAddresses():
        a = _ipv4(a)
        if a.protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol and not a.isLoopback():
            res.append(a.toString())
    return res


def _octets(texte: str, pos_u16: int) -> int:
    """Position Qt (unités UTF-16) -> position pycrdt (octets UTF-8)."""
    u, i = 0, 0
    while i < len(texte) and u < pos_u16:
        u += 2 if ord(texte[i]) > 0xFFFF else 1
        i += 1
    return len(texte[:i].encode("utf-8"))


def _u16(texte: str, octets: int) -> int:
    """Position pycrdt (octets UTF-8) -> position Qt (unités UTF-16)."""
    prefixe = texte.encode("utf-8")[:octets].decode("utf-8", errors="ignore")
    return sum(2 if ord(c) > 0xFFFF else 1 for c in prefixe)


EXTENSIONS = {".ino", ".h", ".hpp", ".cpp", ".c", ".md", ".txt"}


def nom_sur(f: str) -> bool:
    """Chemin relatif reçu d'un autre PC : rien qui puisse sortir du dossier du projet."""
    import re
    if not f or len(f) > 120 or f.startswith(("/", "\\")) or "\\" in f or ":" in f:
        return False
    parties = f.split("/")
    return all(p not in ("", ".", "..") and re.fullmatch(r"[\w .()+-]+", p) for p in parties) \
        and ("." + f.rsplit(".", 1)[-1].lower()) in EXTENSIONS and len(parties) <= 3


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _de64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"), validate=True)


# --------------------------------------------------------------------------
# Document partagé (un par fichier)
# --------------------------------------------------------------------------
class DocPartage:
    def __init__(self, texte: str = "", etat: bytes | None = None):
        self.doc = Doc()
        self.texte = Text()
        self.doc["texte"] = self.texte
        if etat:
            self.doc.apply_update(etat)
        elif texte:
            self.texte += texte
        self.annulation = UndoManager(scopes=[self.texte], capture_timeout_millis=600)
        self.annulation.include_origin("local")

    def contenu(self) -> str:
        return str(self.texte)

    def etat(self) -> bytes:
        return self.doc.get_update()

    def modifier_local(self, fn) -> bytes:
        """Applique fn() comme modification locale et retourne la mise à jour à envoyer."""
        sv = self.doc.get_state()
        with self.doc.transaction(origin="local"):
            fn()
        return self.doc.get_update(sv)

    def appliquer(self, maj: bytes):
        self.doc.apply_update(maj)

    def annuler(self, refaire=False) -> bytes:
        sv = self.doc.get_state()
        (self.annulation.redo if refaire else self.annulation.undo)()
        return self.doc.get_update(sv)


# --------------------------------------------------------------------------
# Liaison éditeur <-> document partagé
# --------------------------------------------------------------------------
class LiaisonEditeur(QObject):
    """Garde un EditeurCode et un DocPartage identiques, dans les deux sens."""

    def __init__(self, editeur, nom_fichier: str, doc: DocPartage, envoyer, envoyer_curseur, lecture_seule=False):
        super().__init__(editeur)
        self.ed, self.nom, self.doc, self.envoyer, self.envoyer_curseur = editeur, nom_fichier, doc, envoyer, envoyer_curseur
        self._depuis_qt = False
        self._vers_qt = False
        texte = doc.contenu()
        if editeur.toPlainText() != texte:
            curseur = editeur.textCursor().position()
            editeur.setPlainText(texte)
            c = editeur.textCursor()
            c.setPosition(min(curseur, len(editeur.toPlainText())))
            editeur.setTextCursor(c)
        self.ombre = editeur.toPlainText()
        editeur.document().setUndoRedoEnabled(False)  # « Annuler » passe par le document partagé
        editeur.document().contentsChange.connect(self._changement_qt)
        self.abonnement = doc.texte.observe(self._changement_doc)
        editeur.liaison = self
        editeur.setReadOnly(lecture_seule)
        editeur.curseurs_distants = {}
        self.minuteur_curseur = QTimer(self, singleShot=True, interval=120, timeout=self._envoyer_curseur)
        editeur.cursorPositionChanged.connect(self.minuteur_curseur.start)
        editeur.destroyed.connect(self._editeur_detruit)

    def _editeur_detruit(self, *_):
        try:  # onglet fermé : le document continue de vivre sans l'éditeur
            self.doc.texte.unobserve(self.abonnement)
        except Exception:
            pass

    def detacher(self):
        try:
            self.ed.document().contentsChange.disconnect(self._changement_qt)
            self.ed.cursorPositionChanged.disconnect(self.minuteur_curseur.start)
        except (RuntimeError, TypeError):
            pass
        try:
            self.doc.texte.unobserve(self.abonnement)
        except Exception:
            pass
        self.ed.liaison = None
        self.ed.curseurs_distants = {}
        self.ed.setReadOnly(False)
        self.ed.document().setUndoRedoEnabled(True)
        self.ed.viewport().update()

    def _changement_qt(self, pos, retire, ajoute):
        if self._vers_qt:
            return
        nouveau = self.ed.toPlainText()
        avant = self.ombre
        # segment remplacé (positions Qt en UTF-16)
        debut = _octets(avant, pos)
        fin = _octets(avant, pos + retire)
        ajout_debut, ajout_fin = _octets(nouveau, pos), _octets(nouveau, pos + ajoute)
        insere = nouveau.encode("utf-8")[ajout_debut:ajout_fin].decode("utf-8", errors="ignore")
        if avant.encode("utf-8")[debut:fin].decode("utf-8", errors="ignore") == insere:
            self.ombre = nouveau  # simple changement de mise en forme
            return
        if len(nouveau.encode("utf-8")) > MAX_FICHIER:
            return

        def modif():
            if fin > debut:
                del self.doc.texte[debut:fin]
            if insere:
                self.doc.texte.insert(debut, insere)
        self._depuis_qt = True
        try:
            maj = self.doc.modifier_local(modif)
        finally:
            self._depuis_qt = False
        self.ombre = nouveau
        if self.doc.contenu() != nouveau:  # garde-fou : on resynchronise l'éditeur sur le document
            self._remplacer_tout(self.doc.contenu())
        self.envoyer(self.nom, maj)

    def _changement_doc(self, evenement):
        if self._depuis_qt:
            return
        try:
            self.ed.document()
        except RuntimeError:
            return self._editeur_detruit()
        self._vers_qt = True
        doc_qt = self.ed.document()
        c = QTextCursor(doc_qt)
        c.beginEditBlock()
        try:
            octet = 0
            courant = self.ed.toPlainText()
            for op in evenement.delta:
                if "retain" in op:
                    octet += op["retain"]
                elif "delete" in op:
                    a, b = _u16(courant, octet), _u16(courant, octet + op["delete"])
                    c.setPosition(a)
                    c.setPosition(b, QTextCursor.MoveMode.KeepAnchor)
                    c.removeSelectedText()
                    courant = self.ed.toPlainText()
                elif "insert" in op and isinstance(op["insert"], str):
                    c.setPosition(_u16(courant, octet))
                    c.insertText(op["insert"])
                    octet += len(op["insert"].encode("utf-8"))
                    courant = self.ed.toPlainText()
        finally:
            c.endEditBlock()
            self._vers_qt = False
        self.ombre = self.ed.toPlainText()
        if self.ombre != self.doc.contenu():
            self._remplacer_tout(self.doc.contenu())

    def _remplacer_tout(self, texte):
        self._vers_qt = True
        try:
            pos = self.ed.textCursor().position()
            self.ed.setPlainText(texte)
            c = self.ed.textCursor()
            c.setPosition(min(pos, len(texte)))
            self.ed.setTextCursor(c)
        finally:
            self._vers_qt = False
        self.ombre = self.ed.toPlainText()

    def annuler(self, refaire=False):
        maj = self.doc.annuler(refaire)  # l'observateur reporte la modification dans l'éditeur
        if maj:
            self.envoyer(self.nom, maj)

    def _envoyer_curseur(self):
        try:
            self.envoyer_curseur(self.nom, _octets(self.ombre, self.ed.textCursor().position()))
        except RuntimeError:
            pass

    def curseur_distant(self, membre: str, nom: str, couleur: str, octets: int | None):
        if octets is None:
            self.ed.curseurs_distants.pop(membre, None)
        else:
            self.ed.curseurs_distants[membre] = (_u16(self.ombre, octets), couleur, nom)
        self.ed.viewport().update()


def dessiner_curseurs(editeur):
    """Appelé par EditeurCode.paintEvent : barres colorées et prénoms des autres participants."""
    if not getattr(editeur, "curseurs_distants", None):
        return
    p = QPainter(editeur.viewport())
    f = editeur.font()
    f.setPointSizeF(max(7.0, f.pointSizeF() * 0.72))
    f.setBold(True)
    p.setFont(f)
    n = len(editeur.toPlainText())
    for pos, couleur, nom in editeur.curseurs_distants.values():
        c = QTextCursor(editeur.document())
        c.setPosition(max(0, min(pos, n)))
        r = editeur.cursorRect(c)
        col = QColor(couleur)
        p.fillRect(r.left(), r.top(), 2, r.height(), col)
        largeur = p.fontMetrics().horizontalAdvance(nom) + 8
        etiquette = r.adjusted(0, -p.fontMetrics().height() - 2, 0, 0)
        etiquette.setHeight(p.fontMetrics().height() + 1)
        etiquette.setWidth(largeur)
        p.fillRect(etiquette, col)
        p.setPen(QColor("#111111"))
        p.drawText(etiquette.adjusted(4, 0, 0, 0), 0x81, nom)  # AlignLeft | AlignVCenter
    p.end()


# --------------------------------------------------------------------------
# Hôte
# --------------------------------------------------------------------------
class _Connexion:
    def __init__(self, ident, socket):
        self.id, self.socket = ident, socket
        self.etat = "defi"
        self.nom = ""
        self.ns = secrets.token_hex(16)
        self.nc = ""
        self.droits = dict(DROITS_DEFAUT)
        self.couleur = COULEURS[0]
        self.messages = []  # horodatages des derniers messages (anti-spam)

    @property
    def adresse(self) -> str:
        return _ipv4(self.socket.peerAddress()).toString()


class ServeurSession(QObject):
    demande = Signal(str, str, str)  # id, prénom, adresse
    membres_changes = Signal()
    chat = Signal(dict)
    chat_supprime = Signal(str)
    curseur = Signal(str, str, int)  # membre, fichier, octets
    journal = Signal(str)
    fichier_modifie = Signal(str)

    def __init__(self, projet: str, fichiers: dict[str, str], pseudo: str, portee="local", port=PORT_DEFAUT,
                 parent=None):
        super().__init__(parent)
        self.projet, self.pseudo, self.portee = projet, pseudo, portee
        self.code = generer_code()
        self.docs = {nom: DocPartage(texte) for nom, texte in fichiers.items()}
        self.connexions: dict[str, _Connexion] = {}
        self.historique: list[dict] = []
        self.echecs: dict[str, int] = {}
        self.cert, self.cle, self.empreinte = certificat()
        self.serveur = QWebSocketServer("Cuivre Studio", QWebSocketServer.SslMode.SecureMode, self)
        conf = QSslConfiguration.defaultConfiguration()
        conf.setLocalCertificate(self.cert)
        conf.setPrivateKey(self.cle)
        conf.setPeerVerifyMode(QSslSocket.PeerVerifyMode.VerifyNone)
        conf.setProtocol(QSsl.SslProtocol.TlsV1_2OrLater)
        self.serveur.setSslConfiguration(conf)
        self.serveur.setMaxPendingConnections(8)
        self.serveur.newConnection.connect(self._nouvelle)
        self.port = port
        self.udp = QUdpSocket(self)
        self.annonce = QTimer(self, interval=2000, timeout=self._annoncer)
        self._n = 0

    def demarrer(self) -> bool:
        if not self.serveur.listen(QHostAddress.SpecialAddress.Any, self.port):
            if not self.serveur.listen(QHostAddress.SpecialAddress.Any, 0):
                return False
        self.port = self.serveur.serverPort()
        self.annonce.start()
        self._annoncer()
        return True

    def _annoncer(self):
        if self.portee == "internet" and not self.connexions:
            pass  # l'annonce ne sort de toute façon pas du réseau local
        donnees = json.dumps({"app": "cuivre-studio", "v": 1, "projet": self.projet, "hote": self.pseudo,
                              "port": self.port}).encode()
        self.udp.writeDatagram(donnees, QHostAddress.SpecialAddress.Broadcast, PORT_DECOUVERTE)

    # --- connexions ----------------------------------------------------------
    def _nouvelle(self):
        while self.serveur.hasPendingConnections():
            s = self.serveur.nextPendingConnection()
            adresse = _ipv4(s.peerAddress()).toString()
            if not adresse_autorisee(s.peerAddress(), self.portee) or self.echecs.get(adresse, 0) >= 5 \
                    or len(self.connexions) >= MAX_MEMBRES + 4:
                self.journal.emit(f"Connexion refusée depuis {adresse} (hors de la portée choisie ou trop d'essais).")
                s.abort()
                s.deleteLater()
                continue
            self._n += 1
            c = _Connexion(f"m{self._n}", s)
            c.couleur = COULEURS[(self._n - 1) % len(COULEURS)]
            s.setMaxAllowedIncomingMessageSize(MAX_MESSAGE)
            self.connexions[c.id] = c
            s.textMessageReceived.connect(lambda txt, c=c: self._recu(c, txt))
            s.disconnected.connect(lambda c=c: self._deconnecte(c))
            QTimer.singleShot(20000, lambda c=c: c.etat in ("defi", "preuve") and self._fermer(c, "Délai dépassé."))
            self._envoyer(c, {"t": "defi", "ns": c.ns, "projet": self.projet, "hote": self.pseudo})

    def _envoyer(self, c: _Connexion, msg: dict):
        try:
            c.socket.sendTextMessage(json.dumps(msg))
        except RuntimeError:
            pass

    def _diffuser(self, msg: dict, sauf: str | None = None):
        for c in list(self.connexions.values()):
            if c.etat == "membre" and c.id != sauf:
                self._envoyer(c, msg)

    def _fermer(self, c: _Connexion, raison: str = ""):
        if raison:
            self._envoyer(c, {"t": "fin_connexion", "raison": raison})
        try:
            c.socket.close(QWebSocketProtocol.CloseCode.CloseCodeNormal, raison[:100])
        except RuntimeError:
            pass

    def _deconnecte(self, c: _Connexion):
        etait_membre = c.etat == "membre"
        self.connexions.pop(c.id, None)
        c.socket.deleteLater()
        if etait_membre:
            self.journal.emit(f"{c.nom} a quitté la session.")
            self._diffuser({"t": "curseur", "m": c.id, "f": "", "o": -1})
            self._diffuser_membres()
        elif c.etat == "attente":
            self.membres_changes.emit()

    def _recu(self, c: _Connexion, texte: str):
        try:
            msg = json.loads(texte)
            t = msg.get("t")
        except (ValueError, AttributeError):
            return self._fermer(c, "Message invalide.")
        if c.etat == "defi" and t == "bonjour":
            nom = " ".join(str(msg.get("nom", "")).split())[:24] or "Invité"
            c.nom, c.nc = nom, str(msg.get("nc", ""))[:64]
            c.etat = "preuve"
            self._envoyer(c, {"t": "preuve_hote", "p": preuve(self.code, "hote", self.empreinte, c.ns, c.nc)})
        elif c.etat == "preuve" and t == "preuve":
            attendu = preuve(self.code, "membre", self.empreinte, c.ns, c.nc)
            if not hmac.compare_digest(attendu, str(msg.get("p", ""))):
                self.echecs[c.adresse] = self.echecs.get(c.adresse, 0) + 1
                self.journal.emit(f"Code incorrect depuis {c.adresse}.")
                return self._fermer(c, "Code incorrect.")
            c.etat = "attente"
            self._envoyer(c, {"t": "attente"})
            self.demande.emit(c.id, c.nom, c.adresse)
            self.membres_changes.emit()
        elif c.etat == "membre":
            self._recu_membre(c, t, msg)
        else:
            self._fermer(c, "Étape inattendue.")

    def _recu_membre(self, c: _Connexion, t, msg):
        if t == "maj":
            f = msg.get("f")
            if not c.droits["modifier"] or f not in self.docs:
                return self._envoyer(c, {"t": "erreur", "texte": "Modification refusée : tu es en lecture seule."})
            try:
                maj = _de64(msg.get("u", ""))
                self.docs[f].appliquer(maj)  # les éditeurs liés de l'hôte se mettent à jour d'eux-mêmes
            except Exception:
                return self.journal.emit(f"Modification illisible de {c.nom}, ignorée.")
            if len(self.docs[f].contenu().encode()) > MAX_FICHIER:
                self.journal.emit(f"{f} dépasse la taille autorisée.")
            self._diffuser({"t": "maj", "f": f, "u": msg.get("u")}, sauf=c.id)
            self.fichier_modifie.emit(f)
        elif t == "curseur":
            f, o = msg.get("f"), msg.get("o")
            if f in self.docs and isinstance(o, int):
                self._diffuser({"t": "curseur", "m": c.id, "f": f, "o": o}, sauf=c.id)
                self.curseur.emit(c.id, f, o)
        elif t == "chat":
            if not c.droits["chat"]:
                return self._envoyer(c, {"t": "erreur", "texte": "L'hôte a désactivé le chat pour toi."})
            maintenant = time.monotonic()
            c.messages = [m for m in c.messages if maintenant - m < 5] + [maintenant]
            if len(c.messages) > 6:
                return self._envoyer(c, {"t": "erreur", "texte": "Doucement : trop de messages d'un coup."})
            self._publier(c.id, c.nom, c.couleur, str(msg.get("texte", "")))

    # --- actions de l'hôte -----------------------------------------------------
    def accepter(self, ident: str, droits: dict | None = None):
        c = self.connexions.get(ident)
        if not c or c.etat != "attente":
            return
        c.etat = "membre"
        c.droits = dict(droits or DROITS_DEFAUT)
        self._envoyer(c, {"t": "bienvenue", "id": c.id, "droits": c.droits, "couleur": c.couleur,
                          "projet": self.projet, "hote": self.pseudo,
                          "fichiers": {n: _b64(d.etat()) for n, d in self.docs.items()},
                          "chat": self.historique[-100:]})
        self.journal.emit(f"{c.nom} a rejoint la session.")
        self._diffuser_membres()

    def refuser(self, ident: str):
        c = self.connexions.get(ident)
        if c:
            self._fermer(c, "L'hôte a refusé ta demande.")

    def exclure(self, ident: str):
        c = self.connexions.get(ident)
        if c:
            self._envoyer(c, {"t": "exclu"})
            self._fermer(c, "Tu as été retiré de la session.")

    def definir_droits(self, ident: str, droits: dict):
        c = self.connexions.get(ident)
        if c and c.etat == "membre":
            c.droits = {k: bool(droits.get(k, v)) for k, v in DROITS_DEFAUT.items()}
            self._envoyer(c, {"t": "droits", "droits": c.droits})
            self._diffuser_membres()

    def definir_portee(self, portee: str):
        self.portee = portee
        for c in list(self.connexions.values()):  # portée réduite : on retire ceux qui n'y sont plus
            if not adresse_autorisee(c.socket.peerAddress(), portee):
                self._fermer(c, "La session n'est plus ouverte à ton réseau.")

    def envoyer_chat(self, texte: str):
        self._publier("hote", self.pseudo, "#e8874c", texte)

    def supprimer_message(self, mid: str):
        self.historique = [m for m in self.historique if m["id"] != mid]
        self._diffuser({"t": "chat_suppr", "id": mid})
        self.chat_supprime.emit(mid)

    def _publier(self, de, nom, couleur, texte):
        texte = texte.strip()[:2000]
        if not texte:
            return
        m = {"t": "chat", "id": secrets.token_hex(6), "de": de, "nom": nom, "couleur": couleur, "texte": texte,
             "heure": datetime.datetime.now().strftime("%H:%M")}
        self.historique = (self.historique + [m])[-300:]
        self._diffuser(m)
        self.chat.emit(m)

    def ajouter_fichier(self, f: str, texte: str):
        """Fichier créé par l'hôte pendant la session : partagé avec tout le monde."""
        if f in self.docs:
            return
        self.docs[f] = DocPartage(texte)
        self._diffuser({"t": "fichier", "f": f, "etat": _b64(self.docs[f].etat())})

    def maj_locale(self, f: str, maj: bytes):
        """Modification faite par l'hôte dans son éditeur."""
        self._diffuser({"t": "maj", "f": f, "u": _b64(maj)})
        self.fichier_modifie.emit(f)

    def curseur_local(self, f: str, octets: int):
        self._diffuser({"t": "curseur", "m": "hote", "f": f, "o": octets})

    def membres(self) -> list[dict]:
        return [{"id": "hote", "nom": self.pseudo, "couleur": "#e8874c", "hote": True, "droits": {}}] + [
            {"id": c.id, "nom": c.nom, "couleur": c.couleur, "adresse": c.adresse, "droits": c.droits,
             "etat": c.etat} for c in self.connexions.values() if c.etat in ("membre", "attente")]

    def _diffuser_membres(self):
        self._diffuser({"t": "membres", "liste": [
            {k: v for k, v in m.items() if k != "adresse"} for m in self.membres() if m.get("etat", "membre") == "membre"]})
        self.membres_changes.emit()

    def fermer(self):
        """Fin de session : chacun reçoit (ou non) une copie selon ses droits, puis tout est coupé."""
        self.annonce.stop()
        fichiers = {n: d.contenu() for n, d in self.docs.items()}
        for c in list(self.connexions.values()):
            if c.etat == "membre":
                self._envoyer(c, {"t": "fin", "copie": fichiers if c.droits.get("copie") else None})
            self._fermer(c)
        self.serveur.close()
        self.udp.close()


# --------------------------------------------------------------------------
# Membre
# --------------------------------------------------------------------------
class ClientSession(QObject):
    etat = Signal(str)            # texte d'état à afficher
    bienvenue = Signal(dict)
    droits_changes = Signal(dict)
    membres_changes = Signal(list)
    chat = Signal(dict)
    chat_supprime = Signal(str)
    curseur = Signal(str, str, int)
    termine = Signal(str, object)  # raison, copie (dict ou None)
    fichier_ajoute = Signal(str)
    erreur = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ws = QWebSocket("Cuivre Studio", QWebSocketProtocol.Version.VersionLatest, self)
        self.ws.setMaxAllowedIncomingMessageSize(MAX_MESSAGE)
        self.ws.sslErrors.connect(lambda _: self.ws.ignoreSslErrors())  # vérifié ensuite par la preuve du code
        self.ws.textMessageReceived.connect(self._recu)
        self.ws.disconnected.connect(self._deconnecte)
        self.docs: dict[str, DocPartage] = {}
        self.droits = {}
        self.id = ""
        self.nc = secrets.token_hex(16)
        self._fini = False

    def connecter(self, adresse: str, port: int, code: str, pseudo: str):
        self.code, self.pseudo = normaliser_code(code), pseudo
        hote = f"[{adresse}]" if ":" in adresse else adresse
        self.etat.emit("Connexion…")
        self.ws.open(QUrl(f"wss://{hote}:{port}"))
        QTimer.singleShot(15000, lambda: not self.id and not self._fini and self._finir("L'hôte ne répond pas."))

    def _empreinte(self) -> bytes:
        cert = self.ws.sslConfiguration().peerCertificate()
        return hashlib.sha256(bytes(cert.toDer())).digest()

    def _envoyer(self, msg):
        self.ws.sendTextMessage(json.dumps(msg))

    def _recu(self, texte):
        try:
            msg = json.loads(texte)
            t = msg.get("t")
        except (ValueError, AttributeError):
            return
        if t == "defi":
            self.ns = str(msg.get("ns", ""))
            self.etat.emit(f"Vérification du code pour « {msg.get('projet', '')} »…")
            self._envoyer({"t": "bonjour", "nom": self.pseudo, "nc": self.nc})
        elif t == "preuve_hote":
            attendu = preuve(self.code, "hote", self._empreinte(), self.ns, self.nc)
            if not hmac.compare_digest(attendu, str(msg.get("p", ""))):
                return self._finir("Code incorrect, ou ce PC n'est pas l'hôte attendu.")
            self._envoyer({"t": "preuve", "p": preuve(self.code, "membre", self._empreinte(), self.ns, self.nc)})
        elif t == "attente":
            self.etat.emit("Code bon : en attente de l'accord de l'hôte…")
        elif t == "bienvenue":
            self.id = msg["id"]
            self.droits = msg.get("droits", {})
            self.docs = {n: DocPartage(etat=_de64(e)) for n, e in msg.get("fichiers", {}).items() if nom_sur(n)}
            self.etat.emit("Connecté")
            self.bienvenue.emit(msg)
        elif t == "maj" and msg.get("f") in self.docs:
            try:
                self.docs[msg["f"]].appliquer(_de64(msg.get("u", "")))
            except Exception:
                pass
        elif t == "fichier":
            f = str(msg.get("f", ""))
            if nom_sur(f) and f not in self.docs:
                try:
                    self.docs[f] = DocPartage(etat=_de64(msg.get("etat", "")))
                    self.fichier_ajoute.emit(f)
                except Exception:
                    pass
        elif t == "droits":
            self.droits = msg.get("droits", {})
            self.droits_changes.emit(self.droits)
        elif t == "membres":
            self.membres_changes.emit(msg.get("liste", []))
        elif t == "chat":
            self.chat.emit(msg)
        elif t == "chat_suppr":
            self.chat_supprime.emit(str(msg.get("id")))
        elif t == "curseur":
            self.curseur.emit(str(msg.get("m")), str(msg.get("f")), int(msg.get("o", -1)))
        elif t == "erreur":
            self.erreur.emit(str(msg.get("texte", ""))[:300])
        elif t == "exclu":
            self._finir("L'hôte t'a retiré de la session.")
        elif t == "fin":
            copie = msg.get("copie")
            if isinstance(copie, dict):
                copie = {n: str(t) for n, t in copie.items() if nom_sur(n) and len(str(t)) <= MAX_FICHIER}
            self._finir("L'hôte a fermé la session.", copie if isinstance(copie, dict) else None)
        elif t == "fin_connexion":
            self._finir(str(msg.get("raison", "Connexion fermée.")))

    def _finir(self, raison, copie=None):
        if self._fini:
            return
        self._fini = True
        self.termine.emit(raison, copie)
        self.ws.close()

    def _deconnecte(self):
        self._finir("Connexion avec l'hôte perdue.")

    def maj_locale(self, f: str, maj: bytes):
        if self.droits.get("modifier"):
            self._envoyer({"t": "maj", "f": f, "u": _b64(maj)})

    def curseur_local(self, f: str, octets: int):
        self._envoyer({"t": "curseur", "f": f, "o": octets})

    def envoyer_chat(self, texte: str):
        self._envoyer({"t": "chat", "texte": texte[:2000]})

    def quitter(self):
        self._finir("Tu as quitté la session.")


class Decouverte(QObject):
    """Écoute les annonces des sessions ouvertes sur le réseau local."""
    sessions = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.udp = QUdpSocket(self)
        self.udp.bind(QHostAddress.SpecialAddress.AnyIPv4, PORT_DECOUVERTE,
                      QUdpSocket.BindFlag.ShareAddress | QUdpSocket.BindFlag.ReuseAddressHint)
        self.udp.readyRead.connect(self._lire)
        self.vues: dict[tuple, dict] = {}
        self.minuteur = QTimer(self, interval=1500, timeout=self._publier)
        self.minuteur.start()

    def _lire(self):
        while self.udp.hasPendingDatagrams():
            d = self.udp.receiveDatagram(2048)
            try:
                info = json.loads(bytes(d.data()).decode())
                if info.get("app") != "cuivre-studio":
                    continue
                adresse = _ipv4(d.senderAddress()).toString()
                port = int(info["port"])
                self.vues[(adresse, port)] = {"adresse": adresse, "port": port, "projet": str(info.get("projet"))[:60],
                                              "hote": str(info.get("hote"))[:24], "vu": time.monotonic()}
            except (ValueError, KeyError, TypeError):
                continue
        self._publier()

    def _publier(self):
        maintenant = time.monotonic()
        self.vues = {k: v for k, v in self.vues.items() if maintenant - v["vu"] < 7}
        self.sessions.emit(list(self.vues.values()))

    def arreter(self):
        self.minuteur.stop()
        self.udp.close()
