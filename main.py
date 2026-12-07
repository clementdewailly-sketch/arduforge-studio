"""Cuivre Studio — point d'entrée."""
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTimer, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from forge import NOM, animations
from forge.main_window import FenetrePrincipale
from forge.mise_a_jour import dossier_ressources


def auto_test(app):
    """Vérification utilisée par la construction automatique de l'installateur."""
    import anthropic, keyring, qrcode  # noqa: F401  (modules embarqués dans l'.exe)
    QTimer.singleShot(3000, app.quit)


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
    app.setWindowIcon(QIcon(str(dossier_ressources() / "cuivre.ico")))
    if "--auto-test" in sys.argv:
        auto_test(app)
    fenetre = FenetrePrincipale()
    fenetre.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
