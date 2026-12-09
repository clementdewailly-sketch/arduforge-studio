"""Moniteur série intégré, avec traceur de courbes."""
import math
import re
from collections import deque
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPen, QTextCursor
from PySide6.QtSerialPort import QSerialPort
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from . import theme as themes
from .broches import _sans_commentaires

VITESSES = [300, 1200, 2400, 4800, 9600, 19200, 38400, 57600, 74880, 115200, 230400, 250000,
            500000, 1000000, 2000000]
FINS = {"Aucune": b"", "LF (\\n)": b"\n", "CR (\\r)": b"\r", "CR+LF": b"\r\n"}


_BEGIN = re.compile(r"\bSerial\s*\.\s*begin\s*\(\s*([A-Za-z_]\w*|\d+)\s*[,)]")


def vitesse_serie(fichiers: dict[str, str]) -> int | None:
    """Vitesse de Serial.begin(…) dans le projet (nombre, #define ou constante), None si absente ou ambiguë."""
    texte = "\n".join(_sans_commentaires(t) for f, t in fichiers.items()
                      if f.endswith((".ino", ".h", ".hpp", ".cpp", ".c")))
    vues = set()
    for m in _BEGIN.finditer(texte):
        v = m.group(1)
        for _ in range(3):  # BAUD -> 115200 (#define BAUD 115200 / const long BAUD = 115200;)
            if v.isdigit():
                break
            d = re.search(rf"#\s*define\s+{v}\s+\(?(\w+)|\b{v}\s*=\s*(\w+)\s*;", texte)
            v = (d.group(1) or d.group(2)) if d else ""
        if not v.isdigit():
            return None
        vues.add(int(v))
    return vues.pop() if len(vues) == 1 else None


_NOMBRE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
PALETTE = ("#60a5fa", "#34d399", "#f472b6", "#facc15", "#a78bfa", "#f87171", "#2dd4bf", "#fb923c")


def couleurs_courbes(t: dict) -> list[QColor]:
    """Accent du thème d'abord, puis des teintes bien distinctes (jamais deux courbes de couleur voisine)."""
    res = [QColor(t["accent"])]
    for c in PALETTE:
        q = QColor(c)
        if all(min(abs(q.hslHue() - r.hslHue()), 360 - abs(q.hslHue() - r.hslHue())) > 28 for r in res):
            res.append(q)
    return res


def valeurs_ligne(ligne: str) -> list[tuple[str | None, float]] | None:
    """Valeurs d'une ligne au format du traceur Arduino : « 12 34 », « 12,34 » ou « temp:21.5 hum:40 ».

    Renvoie None pour une ligne de texte (elle reste dans le moniteur, sans courbe).
    """
    morceaux = [m for m in re.split(r"[,\t; ]+", re.sub(r":\s+", ":", ligne.strip())) if m]
    if not morceaux or len(morceaux) > 8:
        return None
    res = []
    for m in morceaux:
        nom, _, val = m.rpartition(":") if ":" in m else (None, "", m)
        if not _NOMBRE.fullmatch(val) or (nom is not None and not nom):
            return None
        res.append((nom, float(val)))
    return res


_HEURE = re.compile(r"^(\d{2}:\d{2}:\d{2}\.\d{3})  ")


def tableau_csv(texte: str) -> str:
    """Les lignes de nombres du moniteur en tableau « ; » (virgule décimale, comme Excel en français)."""
    lignes, noms = [], []
    for ligne in texte.splitlines():
        if ligne.startswith("── "):
            continue  # messages de l'appli (connexion…)
        m = _HEURE.match(ligne)
        heure = m.group(1) if m else ""
        vals = valeurs_ligne(ligne[m.end():] if m else ligne)
        if not vals:
            continue
        for i, (nom, _) in enumerate(vals):
            if i >= len(noms):
                nom = nom or f"valeur {i + 1}"
                noms.append("'" + nom if nom[0] in "=+-@" else nom)  # jamais pris pour une formule par Excel
        lignes.append([heure] + [f"{v:g}".replace(".", ",") for _, v in vals])
    avec_heure = any(l[0] for l in lignes)
    entete = (["heure"] if avec_heure else []) + noms
    corps = [";".join(l if avec_heure else l[1:]) for l in lignes]
    return "\n".join([";".join(entete)] + corps) + "\n"


class Traceur(QWidget):
    """Courbes en direct des nombres envoyés par Serial.println (jusqu'à 8 courbes, 600 derniers points)."""

    POINTS = 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.t = themes.get(themes.DEFAUT)
        self.courbes: dict[str, deque] = {}
        self.fige = False
        self.setMinimumHeight(120)

    def effacer(self):
        self.courbes.clear()
        self.update()

    def ajouter(self, valeurs: list[tuple[str | None, float]]):
        if self.fige:
            return
        for i, (nom, v) in enumerate(valeurs):
            cle = nom or f"Valeur {i + 1}"
            if cle not in self.courbes and len(self.courbes) >= 8:
                continue
            d = self.courbes.setdefault(cle, deque(maxlen=self.POINTS))
            if math.isfinite(v):
                d.append(v)
        self.update()

    @staticmethod
    def _graduations(bas: float, haut: float, n: int = 5) -> list[float]:
        brut = (haut - bas) / max(1, n)
        if brut <= 0:
            return [bas]
        puiss = 10 ** math.floor(math.log10(brut))
        pas = min((1, 2, 2.5, 5, 10), key=lambda k: abs(k * puiss - brut)) * puiss
        debut = math.ceil(bas / pas) * pas
        return [debut + i * pas for i in range(int((haut - debut) / pas) + 1)]

    def paintEvent(self, _):
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(t["editeur"]))
        tout = [v for d in self.courbes.values() for v in d]
        if not tout:
            p.setPen(QColor(t["texte3"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Envoie des nombres avec Serial.println pour les voir en courbes.\n"
                       "Exemples : « 512 »  ·  « 12,34 »  ·  « temp:21.5 hum:40 »")
            p.end()
            return
        bas, haut = min(tout), max(tout)
        marge = (haut - bas) * 0.08 or max(1.0, abs(haut) * 0.1)
        bas, haut = bas - marge, haut + marge
        fm = p.fontMetrics()
        grad = self._graduations(bas, haut)
        etiq = [f"{g:g}" for g in grad]
        gauche = max(fm.horizontalAdvance(e) for e in etiq) + 12
        zone = QRectF(gauche, 10, self.width() - gauche - 10, self.height() - 20 - fm.height() - 6)
        if zone.width() < 20 or zone.height() < 20:
            p.end()
            return

        def y(v):
            return zone.bottom() - (v - bas) / (haut - bas) * zone.height()

        for g, e in zip(grad, etiq):  # grille horizontale discrète
            p.setPen(QPen(QColor(t["bordure"]), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(zone.left(), y(g)), QPointF(zone.right(), y(g)))
            p.setPen(QColor(t["texte3"]))
            p.drawText(QRectF(0, y(g) - fm.height() / 2, gauche - 6, fm.height()),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, e)
        pas_x = zone.width() / max(1, self.POINTS - 1)
        couleurs = couleurs_courbes(t)
        x_legende = zone.left()
        for i, (nom, d) in enumerate(self.courbes.items()):
            couleur = couleurs[i % len(couleurs)]
            if len(d) > 1:
                chemin = QPainterPath()
                depart = zone.right() - (len(d) - 1) * pas_x  # les points récents arrivent par la droite
                for j, v in enumerate(d):
                    pt = QPointF(depart + j * pas_x, y(v))
                    chemin.moveTo(pt) if j == 0 else chemin.lineTo(pt)
                p.setPen(QPen(couleur, 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(chemin)
            # légende : pastille, nom et dernière valeur
            texte = f"{nom} = {d[-1]:g}" if d else nom
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(couleur)
            yl = zone.bottom() + 6 + fm.height() / 2
            p.drawEllipse(QPointF(x_legende + 4, yl), 4, 4)
            p.setPen(QColor(t["texte2"]))
            p.drawText(QPointF(x_legende + 12, yl + fm.ascent() / 2 - 1), texte)
            x_legende += 12 + fm.horizontalAdvance(texte) + 18
        p.end()


class MoniteurSerie(QWidget):
    etat_change = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port_nom = ""
        self.lire_vitesse_code = None  # fonction fournie par la fenêtre : vitesse de Serial.begin du projet
        self.vitesse_code = None
        self.serie = QSerialPort(self)
        self.serie.readyRead.connect(self._lire)
        self.serie.errorOccurred.connect(self._erreur)

        self.lbl_port = QLabel("Port : —")
        self.vitesse = QComboBox()
        self.vitesse.addItems([str(v) for v in VITESSES])
        self.vitesse.setCurrentText("9600")
        self.vitesse.currentTextChanged.connect(lambda _: self._montrer_ecart())
        self.lbl_ecart = QLabel()
        self.lbl_ecart.setStyleSheet("color: #f59e0b;")
        self.lbl_ecart.hide()
        self.btn = QPushButton("Connecter")
        self.btn.setCheckable(True)
        self.btn.toggled.connect(self._basculer)
        self.defil = QCheckBox("Défilement auto")
        self.defil.setChecked(True)
        self.defil.setToolTip("Décoché : le texte et les courbes se figent pour que tu puisses les lire")
        self.defil.toggled.connect(lambda on: setattr(self.traceur, "fige", not on))
        self.horo = QCheckBox("Heure")
        self.horo.setToolTip("Affiche l'heure de réception devant chaque ligne (ex. 14:32:05.120)")
        btn_eff = QPushButton("Effacer")
        btn_enr = QPushButton("Enregistrer…")
        btn_enr.setToolTip("Garde le contenu du moniteur dans un fichier :\n"
                           "texte (.txt) tel qu'affiché, ou tableau (.csv) des nombres reçus pour Excel")
        btn_enr.clicked.connect(self.enregistrer)
        self.btn_traceur = QPushButton("📈 Traceur", checkable=True)
        self.btn_traceur.setToolTip("Courbes des nombres envoyés par Serial.println\n"
                                    "Une ligne = un instant : « 512 », « 12,34 » ou « temp:21.5 hum:40 »")

        self.zone = QPlainTextEdit(readOnly=True)
        self.zone.setMaximumBlockCount(5000)  # limite la mémoire
        self.zone.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.traceur = Traceur()
        self._reste = ""  # fin de ligne pas encore reçue
        self._nouvelle_ligne = True  # le prochain caractère reçu commence une ligne (pour l'heure)
        self.pile = QStackedWidget()
        self.pile.addWidget(self.zone)
        self.pile.addWidget(self.traceur)
        self.btn_traceur.toggled.connect(lambda on: self.pile.setCurrentWidget(self.traceur if on else self.zone))
        btn_eff.clicked.connect(lambda: (self.zone.clear(), self.traceur.effacer(),
                                         setattr(self, "_nouvelle_ligne", True)))

        self.saisie = QLineEdit(placeholderText="Message à envoyer…")
        self.saisie.returnPressed.connect(self._envoyer)
        self.fin = QComboBox()
        self.fin.addItems(FINS)
        self.fin.setCurrentText("LF (\\n)")
        btn_env = QPushButton("Envoyer")
        btn_env.clicked.connect(self._envoyer)

        haut = QHBoxLayout()
        for w in (self.lbl_port, QLabel("Baud :"), self.vitesse, self.lbl_ecart, self.btn, self.defil, self.horo):
            haut.addWidget(w)
        haut.addStretch()
        haut.addWidget(self.btn_traceur)
        haut.addWidget(btn_enr)
        haut.addWidget(btn_eff)
        bas = QHBoxLayout()
        bas.addWidget(self.saisie, 1)
        bas.addWidget(self.fin)
        bas.addWidget(btn_env)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addLayout(haut)
        lay.addWidget(self.pile, 1)
        lay.addLayout(bas)

    @property
    def connecte(self):
        return self.serie.isOpen()

    def definir_port(self, port: str):
        if self.connecte and port != self.port_nom:
            self.fermer()
        self.port_nom = port
        self.lbl_port.setText(f"Port : {port or '—'}")

    def caler_vitesse(self):
        """Prend la vitesse de Serial.begin quand elle change dans le code ; signale un écart sinon."""
        v = self.lire_vitesse_code() if self.lire_vitesse_code else None
        if v and v != self.vitesse_code and not self.connecte:
            if self.vitesse.findText(str(v)) < 0:
                self.vitesse.addItem(str(v))
            self.vitesse.setCurrentText(str(v))
        self.vitesse_code = v
        self._montrer_ecart()

    def _montrer_ecart(self):
        ecart = bool(self.vitesse_code) and self.vitesse.currentText() != str(self.vitesse_code)
        if ecart:
            self.lbl_ecart.setText(f"⚠ code : {self.vitesse_code}")
            self.lbl_ecart.setToolTip(f"Ton programme utilise Serial.begin({self.vitesse_code}). Avec une autre "
                                      "vitesse, le moniteur affiche des caractères illisibles.")
        self.lbl_ecart.setVisible(ecart)

    def fermer(self):
        if self.serie.isOpen():
            self.serie.close()
            self._info("Déconnecté.")
        self.btn.blockSignals(True)
        self.btn.setChecked(False)
        self.btn.setText("Connecter")
        self.btn.blockSignals(False)
        self.etat_change.emit(False)

    def _basculer(self, on):
        if not on:
            self.fermer()
            return
        if not self.port_nom:
            self._info("Aucun port sélectionné.")
            self.fermer()
            return
        self.caler_vitesse()
        self.serie.setPortName(self.port_nom)
        self.serie.setBaudRate(int(self.vitesse.currentText()))
        if self.serie.open(QIODevice.OpenModeFlag.ReadWrite):
            self.btn.setText("Déconnecter")
            self._info(f"Connecté à {self.port_nom} ({self.vitesse.currentText()} bauds).")
            if self.lbl_ecart.isVisible():
                self._info(f"⚠ Ton code utilise Serial.begin({self.vitesse_code}) : choisis {self.vitesse_code} "
                           "bauds, sinon le texte sera illisible.")
            self.etat_change.emit(True)
        else:
            self._info(f"Échec d'ouverture : {self.serie.errorString()}")
            self.fermer()

    def definir_theme(self, t: dict):
        self.traceur.t = t
        self.traceur.update()

    def _lire(self):
        txt = bytes(self.serie.readAll()).decode("utf-8", "replace").replace("\r\n", "\n")
        self._tracer(txt)
        c = self.zone.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        c.insertText(self._horodater(txt))
        if self.defil.isChecked():
            self.zone.moveCursor(QTextCursor.MoveOperation.End)

    def _horodater(self, txt: str) -> str:
        """Ajoute l'heure de réception au début de chaque nouvelle ligne (case « Heure » cochée)."""
        if not txt:
            return txt
        if self.horo.isChecked():
            heure = datetime.now().strftime("%H:%M:%S.%f")[:-3] + "  "
            lignes = txt.split("\n")
            for i, ligne in enumerate(lignes):
                if ligne and (i > 0 or self._nouvelle_ligne):
                    lignes[i] = heure + ligne
            txt = "\n".join(lignes)
        self._nouvelle_ligne = txt.endswith("\n")
        return txt

    def enregistrer(self):
        """Enregistre le moniteur en .txt (tel qu'affiché) ou en .csv (nombres reçus, une colonne par valeur)."""
        nom = f"moniteur_{datetime.now():%Y-%m-%d_%Hh%M}"
        chemin, filtre = QFileDialog.getSaveFileName(self, "Enregistrer le moniteur série", str(Path.home() / nom),
                                                     "Texte (*.txt);;Tableau pour Excel (*.csv)")
        if not chemin:
            return
        texte = self.zone.toPlainText()
        if chemin.lower().endswith(".csv") or (filtre.startswith("Tableau") and not chemin.lower().endswith(".txt")):
            chemin = chemin if chemin.lower().endswith(".csv") else chemin + ".csv"
            contenu = tableau_csv(texte)
        else:
            chemin = chemin if chemin.lower().endswith(".txt") else chemin + ".txt"
            contenu = texte + "\n"
        try:
            Path(chemin).write_text(contenu, encoding="utf-8-sig")  # -sig : accents lisibles dans Excel
        except OSError as e:
            self._info(f"Échec de l'enregistrement : {e}")
            return
        self._info(f"Enregistré dans {chemin}")

    def _tracer(self, txt: str):
        lignes = (self._reste + txt.replace("\r", "\n")).split("\n")
        self._reste = lignes.pop()[-500:]  # ligne incomplète gardée pour le prochain envoi
        for ligne in lignes:
            vals = valeurs_ligne(ligne)
            if vals:
                self.traceur.ajouter(vals)

    def _envoyer(self):
        if not self.connecte:
            self._info("Pas connecté.")
            return
        self.serie.write(self.saisie.text().encode("utf-8") + FINS[self.fin.currentText()])
        self.saisie.clear()

    def _erreur(self, err):
        if err == QSerialPort.SerialPortError.ResourceError:  # carte débranchée
            self._info("Carte déconnectée.")
            self.fermer()

    def _info(self, msg):
        self.zone.appendPlainText(f"── {msg}")
        self._nouvelle_ligne = True
