"""Moniteur série intégré."""
from PySide6.QtCore import QIODevice, Signal
from PySide6.QtGui import QFontDatabase, QTextCursor
from PySide6.QtSerialPort import QSerialPort
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

VITESSES = [300, 1200, 2400, 4800, 9600, 19200, 38400, 57600, 74880, 115200, 230400, 250000,
            500000, 1000000, 2000000]
FINS = {"Aucune": b"", "LF (\\n)": b"\n", "CR (\\r)": b"\r", "CR+LF": b"\r\n"}


class MoniteurSerie(QWidget):
    etat_change = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port_nom = ""
        self.serie = QSerialPort(self)
        self.serie.readyRead.connect(self._lire)
        self.serie.errorOccurred.connect(self._erreur)

        self.lbl_port = QLabel("Port : —")
        self.vitesse = QComboBox()
        self.vitesse.addItems([str(v) for v in VITESSES])
        self.vitesse.setCurrentText("9600")
        self.btn = QPushButton("Connecter")
        self.btn.setCheckable(True)
        self.btn.toggled.connect(self._basculer)
        self.defil = QCheckBox("Défilement auto")
        self.defil.setChecked(True)
        btn_eff = QPushButton("Effacer")

        self.zone = QPlainTextEdit(readOnly=True)
        self.zone.setMaximumBlockCount(5000)  # limite la mémoire
        self.zone.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        btn_eff.clicked.connect(self.zone.clear)

        self.saisie = QLineEdit(placeholderText="Message à envoyer…")
        self.saisie.returnPressed.connect(self._envoyer)
        self.fin = QComboBox()
        self.fin.addItems(FINS)
        self.fin.setCurrentText("LF (\\n)")
        btn_env = QPushButton("Envoyer")
        btn_env.clicked.connect(self._envoyer)

        haut = QHBoxLayout()
        for w in (self.lbl_port, QLabel("Baud :"), self.vitesse, self.btn, self.defil):
            haut.addWidget(w)
        haut.addStretch()
        haut.addWidget(btn_eff)
        bas = QHBoxLayout()
        bas.addWidget(self.saisie, 1)
        bas.addWidget(self.fin)
        bas.addWidget(btn_env)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addLayout(haut)
        lay.addWidget(self.zone, 1)
        lay.addLayout(bas)

    @property
    def connecte(self):
        return self.serie.isOpen()

    def definir_port(self, port: str):
        if self.connecte and port != self.port_nom:
            self.fermer()
        self.port_nom = port
        self.lbl_port.setText(f"Port : {port or '—'}")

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
        self.serie.setPortName(self.port_nom)
        self.serie.setBaudRate(int(self.vitesse.currentText()))
        if self.serie.open(QIODevice.OpenModeFlag.ReadWrite):
            self.btn.setText("Déconnecter")
            self._info(f"Connecté à {self.port_nom} ({self.vitesse.currentText()} bauds).")
            self.etat_change.emit(True)
        else:
            self._info(f"Échec d'ouverture : {self.serie.errorString()}")
            self.fermer()

    def _lire(self):
        txt = bytes(self.serie.readAll()).decode("utf-8", "replace").replace("\r\n", "\n")
        c = self.zone.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        c.insertText(txt)
        if self.defil.isChecked():
            self.zone.moveCursor(QTextCursor.MoveOperation.End)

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
