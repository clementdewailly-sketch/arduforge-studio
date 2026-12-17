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
    circ2 = {"version": 1, "composants": []}  # buzzer actif (30 mA) directement sur une broche d'ESP8266
    circuit.ajouter(circ2, composants.PAR_ID["buzzer_actif"])
    cc2 = circuit.carte_circuit("esp8266:esp8266:nodemcuv2")
    lec2 = circuit.lire_code({"a.ino": "#define BUZZER 5"}, circ2, cc2)
    if not any(r.niveau == "grave" and "mA" in r.texte for r in circuit.verifier(circ2, lec2, cc2)):
        sys.exit(7)
    circ3 = {"version": 1, "composants": [], "ext_tension": 12.0}  # servo MG996R sur une alim externe de 12 V
    circuit.ajouter(circ3, composants.PAR_ID["mg996r"])
    cc3 = circuit.carte_circuit("arduino:avr:uno")
    lec3 = circuit.lire_code({"a.ino": "#define SERVO 9"}, circ3, cc3)
    if not any(r.niveau == "grave" and "12 V" in r.texte for r in circuit.verifier(circ3, lec3, cc3)):
        sys.exit(9)
    circ4 = {"version": 1, "composants": []}  # 6 buzzers actifs sur D5 à D10 d'un Uno : groupe B/D5–D7 dépassé
    for n in range(5, 11):
        circuit.ajouter(circ4, composants.PAR_ID["buzzer_actif"])["liaisons"]["+"] = n
    lec4 = circuit.lire_code({"a.ino": ""}, circ4, cc3)
    if not any(r.niveau == "grave" and "groupe" in r.texte for r in circuit.verifier(circ4, lec4, cc3)):
        sys.exit(10)
    from forge.serial_monitor import diagnostic  # redémarrages expliqués dans le moniteur série
    if (diagnostic("Brownout detector was triggered") or ("",))[0] != "alim" or diagnostic("rst:0x1 (POWERON_RESET)"):
        sys.exit(11)
    from forge.circuit_ui import DialogueSchema  # schéma enregistré en image (PNG)
    from forge import theme
    from PySide6.QtCore import QBuffer
    tampon = QBuffer()
    tampon.open(QBuffer.OpenModeFlag.WriteOnly)
    dlg = DialogueSchema(circuit.vers_montage(circ, lec, cc), theme.get(theme.DEFAUT))
    if not dlg.image(True).save(tampon, "PNG"):
        sys.exit(8)
    r = dlg.schema._calcul["ids"].get("c1")  # schéma interactif : le composant est trouvé sous la souris
    dlg.schema.resize(int(dlg.schema._calcul["largeur"]), int(dlg.schema._calcul["hauteur"]))
    if r is None or dlg.schema.composant_en(r.center()) != "c1":
        sys.exit(12)
    circ5 = {"version": 1, "composants": [], "carte_alim": {"mode": "vin", "tension": 24.0}}  # Uno à 24 V sur Vin
    circuit.ajouter(circ5, composants.PAR_ID["led"])
    lec5 = circuit.lire_code({"a.ino": "#define LED 6"}, circ5, cc3)
    if not any(r.niveau == "grave" and "24 V" in r.texte for r in circuit.verifier(circ5, lec5, cc3)):
        sys.exit(13)
    circ6 = {"version": 1, "composants": []}  # TIP120 qui commande une pompe : diode de roue libre attendue
    circuit.ajouter(circ6, composants.PAR_ID["tip120"])
    lec6 = circuit.lire_code({"a.ino": "#define POMPE 5"}, circ6, cc3)
    if not any("1N4007" in r.texte for r in circuit.verifier(circ6, lec6, cc3)) or \
            not any(a == "Diode 1N4007" for _, a, _ in circuit.materiel(circ6, lec6, cc3)):
        sys.exit(14)
    from forge.accueil import Accueil  # miniature du circuit sur l'Accueil
    acc = Accueil(app.windowIcon())
    acc._circuits["x"] = (None, (1, "ok"), circuit.vers_montage(circ, lec, cc, compact=True))
    if acc.apercu("x", 2.0) is None or acc.apercu("x", 2.0).isNull():
        sys.exit(15)
    from forge import broches  # EEPROM.write à chaque tour de loop() : usure signalée en grave
    if not any(a.grave and "EEPROM.write" in a.texte for a in broches.analyser(
            {"a.ino": "#include <EEPROM.h>\nvoid loop() {\n  EEPROM.write(0, analogRead(A0) / 4);\n}"},
            "arduino:avr:uno")):
        sys.exit(16)
    circ7 = {"version": 1, "composants": []}  # bouton lu en INPUT sans résistance de tirage : entrée flottante
    circuit.ajouter(circ7, composants.PAR_ID["bouton"])
    lec7 = circuit.lire_code({"a.ino": "#define BOUTON 2\nvoid setup() { pinMode(BOUTON, INPUT); }"}, circ7, cc3)
    if not any("flotte" in r.texte for r in circuit.verifier(circ7, lec7, cc3)):
        sys.exit(17)
    circ8 = {"version": 1, "composants": []}  # 4 buzzers actifs sur A0–A3 d'un Leonardo : groupe F dépassé
    for n in range(18, 22):
        circuit.ajouter(circ8, composants.PAR_ID["buzzer_actif"])["liaisons"]["+"] = n
    cc8 = circuit.carte_circuit("arduino:avr:leonardo")
    lec8 = circuit.lire_code({"a.ino": ""}, circ8, cc8)
    if not any(r.niveau == "grave" and "groupe" in r.texte for r in circuit.verifier(circ8, lec8, cc8)):
        sys.exit(18)
    from forge import editor  # accolade correspondante, hors commentaires et chaînes
    if editor.paire_appariee(editor.masque_code('f("}") { x; } // }'), 7) != (7, 12):
        sys.exit(19)
    circ9 = {"version": 1, "composants": []}  # nRF24L01 sur le 5V : détruit ; condensateur dans le matériel
    circuit.ajouter(circ9, composants.PAR_ID["nrf24"])["liaisons"]["VCC"] = "5V"
    lec9 = circuit.lire_code({"a.ino": "RF24 radio(7, 8);"}, circ9, cc3)
    if not any(r.niveau == "grave" and "VCC" in r.texte for r in circuit.verifier(circ9, lec9, cc3)) or \
            not any(a == "Condensateur 10 µF" for _, a, _ in circuit.materiel(circ9, lec9, cc3)):
        sys.exit(20)
    if not any(a.grave and "enregistrer()" in a.texte for a in broches.analyser(  # écriture dans une fonction
            {"a.ino": "void enregistrer() { EEPROM.write(0, 1); }\nvoid loop() {\n  enregistrer();\n}"},
            "arduino:avr:uno")):
        sys.exit(21)
    if editor.lignes_modifiees(["a", "b", "c"], ["a", "B", "c", "d"]) != ({1: "modif", 3: "ajout"}, set()):
        sys.exit(22)  # marques de modification dans la marge
    if not any(a.grave and "AREF" in a.texte for a in broches.analyser(  # analogRead avant EXTERNAL
            {"a.ino": "void setup() {\n  analogRead(A0);\n  analogReference(EXTERNAL);\n}\nvoid loop() {}"},
            "arduino:avr:uno")):
        sys.exit(23)
    circ10 = {"version": 1, "composants": []}  # accu LiPo (4,2 V) sur la broche 3,3 V d'un ESP32
    circuit.ajouter(circ10, composants.PAR_ID["lipo"])["liaisons"]["+"] = "3V3"
    cc10 = circuit.carte_circuit("esp32:esp32:esp32")
    lec10 = circuit.lire_code({"a.ino": ""}, circ10, cc10)
    if not any(r.niveau == "grave" and "4,2 V" in r.texte for r in circuit.verifier(circ10, lec10, cc10)):
        sys.exit(24)
    import tempfile  # copie de secours : écrite, retrouvée, effacée
    from pathlib import Path
    from forge import secours
    with tempfile.TemporaryDirectory() as d:
        secours.DOSSIER = Path(d)
        secours.ecrire(Path(d) / "a.ino", "é😀")
        trouve = secours.lister()
        secours.effacer(Path(d) / "a.ino")
        if len(trouve) != 1 or trouve[0]["texte"] != "é😀" or secours.lister():
            sys.exit(25)
        secours.DOSSIER = None
    from forge.cli import Avancement  # pourcentage du téléversement (avrdude)
    av = Avancement()
    for morceau in ("Writing | ", "#" * 25):
        av.lire(morceau)
    if av.fraction != 0.5 or "50 %" not in av.texte():
        sys.exit(26)
    from PySide6.QtWidgets import QWidget  # bande de progression dessinée sans erreur
    hote = QWidget()
    hote.resize(400, 50)
    bande = animations.BandeProgression(hote)
    bande.setGeometry(0, 0, 400, bande.HAUTEUR)
    bande.demarrer()
    bande.avancer(0.4)
    if bande.grab().isNull():
        sys.exit(27)
    bande.terminer(True)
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
