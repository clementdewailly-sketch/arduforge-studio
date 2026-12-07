"""Mises à jour : vérifie la dernière version publiée sur GitHub, télécharge et vérifie l'installateur.

Sécurité :
- uniquement en HTTPS, depuis le dépôt public des versions et les serveurs de fichiers de GitHub ;
- empreinte SHA-256 vérifiée avant toute exécution ;
- rien ne s'installe sans l'accord de l'utilisateur, ni pendant un téléversement.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QThread, Signal

from . import __version__

DEPOT_VERSIONS = "clementdewailly-sketch/arduforge-releases"
API = f"https://api.github.com/repos/{DEPOT_VERSIONS}/releases/latest"
PAGE = f"https://github.com/{DEPOT_VERSIONS}/releases/latest"
PREFIXE = f"https://github.com/{DEPOT_VERSIONS}/releases/download/"
HOTES = {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
TAILLE_MAX = 400 * 1024 * 1024
# CuivreStudio-Setup-x.y.z.exe ; ArduForge-Setup-… reste publié en copie pour les anciennes versions de l'appli
RE_INSTALLATEUR = re.compile(r"^(?:CuivreStudio|ArduForge)-Setup-(\d+\.\d+\.\d+)\.exe$")


def version_tuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def est_installee() -> bool:
    """True pour l'appli installée (.exe), False quand on lance python main.py."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def _ouvrir(url: str, delai=20):
    if not url.startswith("https://"):
        raise ValueError("adresse non sécurisée")
    req = urllib.request.Request(url, headers={"User-Agent": f"CuivreStudio/{__version__}",
                                               "Accept": "application/vnd.github+json"})
    rep = urllib.request.urlopen(req, timeout=delai)
    hote = urlparse(rep.geturl()).hostname or ""
    if urlparse(rep.geturl()).scheme != "https" or hote not in HOTES | {"api.github.com"}:
        rep.close()
        raise ValueError(f"redirection vers un hôte non autorisé : {hote}")
    return rep


class Verification(QThread):
    """Émet `disponible` avec {version, notes, url, url_sha} si une version plus récente existe."""
    disponible = Signal(dict)
    a_jour = Signal()
    erreur = Signal(str)

    def run(self):
        try:
            with _ouvrir(API, 15) as rep:
                data = json.loads(rep.read(2_000_000))
            version = str(data.get("tag_name", "")).lstrip("v")
            if not version or version_tuple(version) <= version_tuple(__version__):
                self.a_jour.emit()
                return
            fichiers = {a.get("name"): a.get("browser_download_url", "") for a in data.get("assets", [])}
            noms = sorted((n for n in fichiers if n and RE_INSTALLATEUR.match(n)
                           and RE_INSTALLATEUR.match(n).group(1) == version),
                          key=lambda n: not n.startswith("CuivreStudio"))  # le nouveau nom d'abord
            nom = noms[0] if noms else None
            if not nom or f"{nom}.sha256" not in fichiers:
                self.erreur.emit("La version publiée est incomplète.")
                return
            self.disponible.emit({"version": version, "notes": str(data.get("body") or "")[:5000],
                                  "url": fichiers[nom], "url_sha": fichiers[f"{nom}.sha256"], "nom": nom})
        except Exception as e:  # hors ligne, GitHub indisponible… : jamais bloquant
            self.erreur.emit(str(e))


class Telechargement(QThread):
    progression = Signal(int)  # 0-100
    fini = Signal(str)  # chemin de l'installateur vérifié
    erreur = Signal(str)

    def __init__(self, info: dict, parent=None):
        super().__init__(parent)
        self.info = info

    def run(self):
        try:
            url, url_sha, nom = self.info["url"], self.info["url_sha"], self.info["nom"]
            if not (url.startswith(PREFIXE) and url_sha.startswith(PREFIXE) and RE_INSTALLATEUR.match(nom)):
                raise ValueError("adresse de téléchargement inattendue")
            with _ouvrir(url_sha) as rep:
                attendu = rep.read(200).decode("ascii", "replace").strip().split()[0].lower()
            if not re.fullmatch(r"[0-9a-f]{64}", attendu):
                raise ValueError("empreinte SHA-256 illisible")

            dossier = Path(tempfile.gettempdir()) / "CuivreStudio-maj"
            dossier.mkdir(exist_ok=True)
            partiel = dossier / (nom + ".partiel")
            h, recu = hashlib.sha256(), 0
            with _ouvrir(url, 60) as rep, open(partiel, "wb") as f:
                total = int(rep.headers.get("Content-Length") or 0)
                if total > TAILLE_MAX:
                    raise ValueError("fichier anormalement gros")
                while bloc := rep.read(256 * 1024):
                    if self.isInterruptionRequested():
                        raise ValueError("téléchargement annulé")
                    recu += len(bloc)
                    if recu > TAILLE_MAX:
                        raise ValueError("fichier anormalement gros")
                    h.update(bloc)
                    f.write(bloc)
                    if total:
                        self.progression.emit(int(recu * 100 / total))
            if h.hexdigest() != attendu:
                partiel.unlink(missing_ok=True)
                raise ValueError("l'empreinte ne correspond pas : fichier corrompu ou modifié, rien n'est installé")
            final = dossier / nom
            final.unlink(missing_ok=True)
            partiel.replace(final)
            self.fini.emit(str(final))
        except Exception as e:
            self.erreur.emit(str(e))


def lancer_installation(chemin: str):
    """Lance l'installateur vérifié (mode silencieux) ; il relance l'appli une fois terminé."""
    chemin = Path(chemin)
    if not (chemin.is_file() and RE_INSTALLATEUR.match(chemin.name)
            and chemin.parent == Path(tempfile.gettempdir()) / "CuivreStudio-maj"):
        raise ValueError("installateur introuvable")
    options = {}
    if sys.platform == "win32":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(chemin), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     close_fds=True, **options)


def dossier_ressources() -> Path:
    """Dossier des ressources (icône…), dans l'appli installée comme en développement."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"


def nettoyer_anciens():
    """Supprime les installateurs déjà utilisés (au démarrage suivant)."""
    dossier = Path(tempfile.gettempdir()) / "CuivreStudio-maj"
    if dossier.is_dir():
        for f in dossier.iterdir():
            if f.is_file() and (RE_INSTALLATEUR.match(f.name) or f.name.endswith(".partiel")):
                try:
                    f.unlink()
                except OSError:
                    pass

