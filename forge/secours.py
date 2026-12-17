"""Copie de secours des fichiers modifiés mais pas encore enregistrés.

Toutes les 30 s, le texte de chaque onglet modifié est copié dans le dossier de l'appli (jamais dans le projet).
Enregistrer le fichier ou fermer l'onglet efface sa copie : après un plantage ou une coupure de courant, les copies
restantes sont proposées au prochain lancement. Rien n'est jamais écrit dans un fichier du projet sans que tu
l'enregistres toi-même.
"""
import hashlib
import json
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths

DOSSIER: Path | None = None  # remplacé par les tests


def dossier() -> Path:
    if DOSSIER:
        return DOSSIER
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    return Path(base) / "secours"


def _fichier(chemin) -> Path:
    return dossier() / (hashlib.sha1(str(chemin).encode("utf-8")).hexdigest()[:20] + ".json")


def ecrire(chemin, texte: str):
    """Écriture atomique : une coupure pendant l'écriture ne laisse jamais une copie à moitié écrite."""
    dossier().mkdir(parents=True, exist_ok=True)
    f = _fichier(chemin)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"chemin": str(chemin), "texte": texte, "date": time.time()}, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(f)


def effacer(chemin):
    try:
        _fichier(chemin).unlink(missing_ok=True)
    except OSError:
        pass


def lister() -> list[dict]:
    """Copies restantes [{chemin, texte, date, change}], les plus récentes d'abord.

    change : le fichier a été modifié sur le disque après la copie (par un autre programme).
    """
    res = []
    for f in dossier().glob("*.json") if dossier().is_dir() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            chemin, texte, date = Path(d["chemin"]), d["texte"], float(d["date"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not isinstance(texte, str):
            continue
        try:
            change = chemin.stat().st_mtime > date + 1
        except OSError:
            change = False
        res.append({"chemin": chemin, "texte": texte, "date": date, "change": change})
    return sorted(res, key=lambda x: -x["date"])
