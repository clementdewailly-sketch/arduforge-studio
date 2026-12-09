"""Cuivre Studio — point d'entrée."""
import sys

from PySide6.QtCore import QSettings, QLibraryInfo, QLocale, QTimer, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from forge import NOM, animations, polices
from forge.main_window import FenetrePrincipale
from forge.mise_a_jour import dossier_ressources


def auto_test(app):
    """Vérification utilisée par la construction automatique de l'installateur."""
    import anthropic, keyring, qrcode  # noqa: F401  (modules embarqués dans l'.exe)
    from forge import session
    cert, cle, _ = session.certificat()  # sessions : chiffrement (cryptography + TLS de Qt) et CRDT (pycrdt)
    doc = session.DocPartage("é😀")
    if cert.isNull() or cle.isNull() or doc.contenu() != "é😀":
        sys.exit(3)
    from forge import circuit, composants  # circuit du projet : catalogue embarqué et contrôles
    circ = {"version": 1, "composants": []}
    circuit.ajouter(circ, composants.PAR_ID["hcsr04"])
    cc = circuit.carte_circuit("esp32:esp32:esp32")
    lec = circuit.lire_code({"a.ino": "#define ECHO 18\n#define TRIG 5"}, circ, cc)
    if not any(r.niveau == "grave" for r in circuit.verifier(circ, lec, cc)):  # écho 5 V sur ESP32
        sys.exit(6)
    # vraie poignée de main TLS en local : vérifie le moteur TLS de Qt embarqué sous Windows
    srv = session.ServeurSession("test", {"test.ino": ""}, "test", port=0, parent=app)
    cli = session.ClientSession(app)
    etapes = []
    cli.etat.connect(etapes.append)
    if not srv.demarrer():
        sys.exit(4)
    cli.connecter("127.0.0.1", srv.port, srv.code, "test")
    QTimer.singleShot(6000, lambda: (srv.fermer(), app.exit(0 if any("attente" in e for e in etapes) else 5)))


def main():
    app = QApplication(sys.argv)
    # noms internes conservés : ils fixent l'emplacement des réglages et des thèmes perso des utilisateurs
    app.setApplicationName("ArduForge Studio")
    app.setOrganizationName("ArduForge")
    app.setApplicationDisplayName(NOM)
    traduction = QTranslator(app)  # boutons standard de Qt en français (Annuler, Oui…)
    if traduction.load(QLocale("fr_FR"), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(traduction)
    animations.installer(app)  # survols animés, infobulles plus réactives, fondus
    polices.charger()  # polices libres embarquées (code et interface)
    reglages = QSettings("ArduForge", "ArduForge")
    polices.LIGATURES = str(reglages.value("ligatures", True)).lower() != "false"
    polices.appliquer_interface(app, reglages.value("police_interface", ""))
    app.setWindowIcon(QIcon(str(dossier_ressources() / "cuivre.ico")))
    if "--auto-test" in sys.argv:
        auto_test(app)
    fenetre = FenetrePrincipale()
    fenetre.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
