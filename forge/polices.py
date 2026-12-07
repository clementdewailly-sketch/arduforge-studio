"""Polices d'écriture : polices libres embarquées (licence OFL, voir assets/polices) et polices de Windows."""
from PySide6.QtGui import QFont, QFontDatabase

from .mise_a_jour import dossier_ressources

# (famille, description) — "" = choix par défaut
POLICES_CODE = [
    ("", "Par défaut (Consolas)"),
    ("Cascadia Code", "Cascadia Code — celle du Terminal Windows, ligatures"),
    ("JetBrains Mono", "JetBrains Mono — très lisible, ligatures"),
    ("Fira Code", "Fira Code — ronde, ligatures"),
    ("IBM Plex Mono", "IBM Plex Mono — élégante"),
    ("Consolas", "Consolas — celle de VS Code"),
]
POLICES_INTERFACE = [
    ("", "Par défaut (Windows)"),
    ("Inter", "Inter — moderne et nette"),
    ("IBM Plex Sans", "IBM Plex Sans — technique, chaleureuse"),
    ("Segoe UI Variable Text", "Segoe UI Variable — Windows 11"),
]
LIGATURES = True  # réglage Apparence > Éditeur
_chargees: set[str] = set()


def charger():
    """Rend les polices embarquées disponibles à l'appli (sans les installer dans Windows)."""
    for f in sorted((dossier_ressources() / "polices").glob("*.ttf")):
        ident = QFontDatabase.addApplicationFont(str(f))
        if ident >= 0:
            _chargees.update(QFontDatabase.applicationFontFamilies(ident))


def disponible(famille: str) -> bool:
    return not famille or famille in _chargees or famille in QFontDatabase.families()


def code(famille: str = "") -> str:
    """Famille réellement utilisée pour le code."""
    if famille and disponible(famille):
        return famille
    for f in ("Consolas", "Cascadia Code", "JetBrains Mono"):
        if disponible(f):
            return f
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()


def regler(police: QFont) -> QFont:
    """Ligatures (≠, →, ≥…) activées ou non selon le réglage."""
    for tag in ("liga", "calt"):
        t = QFont.Tag.fromString(tag)
        if LIGATURES:
            police.unsetFeature(t)
        else:
            police.setFeature(t, 0)
    return police


def appliquer_interface(app, famille: str):
    f = QFont(app.font())
    if not hasattr(app, "_police_systeme"):
        app._police_systeme = f.family()
    f.setFamily(famille if famille and disponible(famille) else app._police_systeme)
    app.setFont(f)
