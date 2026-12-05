"""Bibliothèque de modules (hors projets), import de fichiers et gestion des projets.

Règles de sécurité communes :
- seuls des fichiers source (.h .hpp .cpp .c .ino) en texte, de taille raisonnable, sont copiés ;
- noms validés (pas de chemin, pas de nom réservé Windows) ;
- rien n'est écrasé sans confirmation, et ce qui est remplacé ou supprimé part dans une corbeille.
"""
import datetime
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .project import (DOSSIER_BUILD, DOSSIER_CORBEILLE, DOSSIER_SAUVEGARDES, EXT_SOURCES, FICHIER_META,
                      ErreurProjet, Projet, nom_valide, H_MODELE, CPP_MODELE)

DOSSIER_MODULES = "_Modules"
FICHIER_MODULE = "module.json"
TAILLE_MAX = 1_000_000  # 1 Mo par fichier source
EXT_MODULE = {".h", ".hpp", ".cpp", ".c"}


def _horodatage():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def _vers_corbeille(chemin: Path, racine: Path):
    corbeille = racine / DOSSIER_CORBEILLE
    corbeille.mkdir(exist_ok=True)
    shutil.move(str(chemin), corbeille / f"{_horodatage()}_{chemin.name}")


def verifier_source(f: Path) -> str:
    """Contenu texte d'un fichier source, ou ErreurProjet avec la raison."""
    f = Path(f)
    if f.suffix.lower() not in EXT_SOURCES:
        raise ErreurProjet(f"{f.name} : extension non prise en charge")
    if not nom_valide(f.stem):
        raise ErreurProjet(f"{f.name} : nom invalide (lettres, chiffres et _ uniquement)")
    if not f.is_file() or f.is_symlink():
        raise ErreurProjet(f"{f.name} : fichier introuvable")
    if f.stat().st_size > TAILLE_MAX:
        raise ErreurProjet(f"{f.name} : fichier trop gros pour du code source")
    data = f.read_bytes()
    if b"\x00" in data:
        raise ErreurProjet(f"{f.name} : ce n'est pas un fichier texte")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def copier_sources(fichiers: list[Path], destination: Path, ecraser=False) -> list[Path]:
    """Copie des fichiers source vérifiés. Sans `ecraser`, refuse s'il y a un conflit.
    Avec `ecraser`, l'ancien fichier part d'abord dans la corbeille du dossier."""
    contenus = {Path(f).name: verifier_source(f) for f in fichiers}
    conflits = [n for n in contenus if (destination / n).exists()]
    if conflits and not ecraser:
        raise FileExistsError(conflits)
    destination.mkdir(parents=True, exist_ok=True)
    copies = []
    for nom, texte in contenus.items():
        cible = destination / nom
        if cible.exists():
            corbeille = destination / DOSSIER_CORBEILLE
            corbeille.mkdir(exist_ok=True)
            shutil.move(str(cible), corbeille / f"{_horodatage()}_{nom}")
        cible.write_text(texte, encoding="utf-8")
        copies.append(cible)
    return copies


# --------------------------------------------------------------------------
# Bibliothèque de modules
# --------------------------------------------------------------------------
@dataclass
class ModuleBiblio:
    chemin: Path
    meta: dict = field(default_factory=dict)

    @property
    def nom(self):
        return self.chemin.name

    def fichiers(self) -> list[Path]:
        return sorted((f for f in self.chemin.iterdir() if f.is_file() and f.suffix in EXT_MODULE),
                      key=lambda f: (f.suffix not in (".h", ".hpp"), f.name.lower()))

    @property
    def entete(self) -> Path | None:
        return next((f for f in self.fichiers() if f.suffix in (".h", ".hpp")), None)


def dossier_modules(racine) -> Path:
    d = Path(racine) / DOSSIER_MODULES
    d.mkdir(parents=True, exist_ok=True)
    return d


def lister_modules(racine) -> list[ModuleBiblio]:
    res = []
    for d in sorted(dossier_modules(racine).iterdir(), key=lambda d: d.name.lower()):
        if d.is_dir() and nom_valide(d.name):
            meta = {}
            try:
                meta = json.loads((d / FICHIER_MODULE).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
            m = ModuleBiblio(d, meta if isinstance(meta, dict) else {})
            if m.fichiers():
                res.append(m)
    return res


def _ecrire_meta(dossier: Path, meta: dict):
    (dossier / FICHIER_MODULE).write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def creer_module(racine, nom: str, description="", avec_cpp=True) -> ModuleBiblio:
    if not nom_valide(nom):
        raise ErreurProjet("Nom invalide : lettres, chiffres et _ uniquement, commence par une lettre.")
    d = dossier_modules(racine) / nom
    if d.exists():
        raise ErreurProjet(f"Le module « {nom} » existe déjà dans la bibliothèque.")
    d.mkdir()
    garde = f"{nom.upper()}_H"
    (d / f"{nom}.h").write_text(H_MODELE.format(garde=garde, nom=nom), encoding="utf-8")
    if avec_cpp:
        (d / f"{nom}.cpp").write_text(CPP_MODELE.format(nom=nom), encoding="utf-8")
    _ecrire_meta(d, {"description": description, "cree_le": datetime.date.today().isoformat()})
    return ModuleBiblio(d, {"description": description})


def module_vers_bibliotheque(racine, fichiers: list[Path], nom: str, description="", origine="",
                             ecraser=False) -> ModuleBiblio:
    """Crée (ou met à jour) un module de la bibliothèque à partir de fichiers (d'un projet ou du PC)."""
    if not nom_valide(nom):
        raise ErreurProjet("Nom de module invalide.")
    fichiers = [Path(f) for f in fichiers if Path(f).suffix in EXT_MODULE]
    if not fichiers:
        raise ErreurProjet("Aucun fichier .h / .cpp à ajouter.")
    d = dossier_modules(racine) / nom
    if d.exists() and not ecraser:
        raise FileExistsError([nom])
    copier_sources(fichiers, d, ecraser=True)
    _ecrire_meta(d, {"description": description, "origine": origine,
                     "mis_a_jour": datetime.date.today().isoformat()})
    return ModuleBiblio(d, {"description": description})


def supprimer_module(racine, module: ModuleBiblio):
    _vers_corbeille(module.chemin, Path(racine))


# --------------------------------------------------------------------------
# Import dans un projet
# --------------------------------------------------------------------------
def importer_dans_projet(projet: Projet, fichiers: list[Path], dans_src=False, ecraser=False) -> list[Path]:
    """Copie des fichiers .h/.cpp dans le projet (sauvegarde zip du projet faite avant)."""
    fichiers = [Path(f) for f in fichiers]
    if any(f.suffix == ".ino" for f in fichiers):
        raise ErreurProjet("Un .ino ne s'importe pas comme module (ouvre plutôt le projet d'origine).")
    projet.sauvegarder()
    return copier_sources(fichiers, projet.chemin / "src" if dans_src else projet.chemin, ecraser)


def ajouter_include(texte: str, entete: str) -> str:
    """Ajoute #include "entete" après les #include existants (s'il n'y est pas déjà)."""
    ligne = f'#include "{entete}"'
    lignes = texte.split("\n")
    if any(l.strip() == ligne for l in lignes):
        return texte
    derniers = [i for i, l in enumerate(lignes) if l.lstrip().startswith("#include")]
    if derniers:
        lignes.insert(derniers[-1] + 1, ligne)
    else:  # avant la première ligne de code (après le commentaire d'en-tête et les lignes vides)
        pos = 0
        while pos < len(lignes) and (lignes[pos].lstrip().startswith("//") or not lignes[pos].strip()):
            pos += 1
        lignes[pos:pos] = [ligne, ""]
    return "\n".join(lignes)


# --------------------------------------------------------------------------
# Gestion des projets
# --------------------------------------------------------------------------
_EXCLUS = {DOSSIER_BUILD, DOSSIER_SAUVEGARDES, DOSSIER_CORBEILLE}


def renommer_projet(projet: Projet, nouveau: str) -> Projet:
    """Renomme dossier + .ino principal (règle Arduino : mêmes noms)."""
    if not nom_valide(nouveau):
        raise ErreurProjet("Nom invalide : lettres, chiffres et _ uniquement, commence par une lettre.")
    cible = projet.chemin.parent / nouveau
    if cible.exists():
        raise ErreurProjet(f"Un projet « {nouveau} » existe déjà.")
    ancien_ino = projet.fichier_principal
    projet.chemin.rename(cible)
    (cible / ancien_ino.name).rename(cible / f"{nouveau}.ino")
    shutil.rmtree(cible / DOSSIER_BUILD, ignore_errors=True)  # compilation à refaire avec le nouveau nom
    return Projet(cible)


def dupliquer_projet(projet: Projet, nouveau: str) -> Projet:
    if not nom_valide(nouveau):
        raise ErreurProjet("Nom invalide : lettres, chiffres et _ uniquement, commence par une lettre.")
    cible = projet.chemin.parent / nouveau
    if cible.exists():
        raise ErreurProjet(f"Un projet « {nouveau} » existe déjà.")
    shutil.copytree(projet.chemin, cible, ignore=lambda d, noms: [n for n in noms if n in _EXCLUS],
                    symlinks=False)
    (cible / projet.fichier_principal.name).rename(cible / f"{nouveau}.ino")
    copie = Projet(cible)
    copie.meta["description"] = f"Copie de {projet.nom}. " + copie.meta.get("description", "")
    for cle in ("derniere_compilation", "dernier_televersement"):
        copie.meta.pop(cle, None)
    copie.sauver_meta()
    return copie


def supprimer_projet(projet: Projet):
    """Jamais d'effacement : le projet part dans la corbeille du dossier des projets."""
    _vers_corbeille(projet.chemin, projet.chemin.parent)


def importer_projet(racine, source: Path) -> Projet:
    """Copie un dossier de sketch Arduino (contenant un .ino) dans le dossier des projets."""
    source = Path(source)
    inos = sorted(source.glob("*.ino"))
    if not inos:
        raise ErreurProjet("Ce dossier ne contient pas de fichier .ino.")
    principal = source / f"{source.name}.ino"
    if not principal.exists():
        if len(inos) > 1:
            raise ErreurProjet("Plusieurs .ino et aucun ne porte le nom du dossier : projet ambigu.")
        principal = inos[0]
    nom = principal.stem if nom_valide(principal.stem) else ""
    if not nom:
        raise ErreurProjet(f"« {principal.stem} » n'est pas un nom de projet valide : renomme-le d'abord.")
    cible = Path(racine) / nom
    if cible.exists():
        raise ErreurProjet(f"Un projet « {nom} » existe déjà.")
    fichiers = [f for f in source.iterdir() if f.is_file() and f.suffix in EXT_SOURCES]
    src = source / "src"
    try:
        copier_sources(fichiers, cible)
        if src.is_dir():
            for d in [src, *[p for p in src.rglob("*") if p.is_dir()]]:
                fs = [f for f in d.iterdir() if f.is_file() and f.suffix in EXT_SOURCES]
                if fs:
                    copier_sources(fs, cible / d.relative_to(source))
    except (ErreurProjet, FileExistsError):
        shutil.rmtree(cible, ignore_errors=True)
        raise
    if principal.name != f"{nom}.ino":
        (cible / principal.name).rename(cible / f"{nom}.ino")
    meta = source / FICHIER_META
    p = Projet(cible)
    if meta.exists():
        try:
            p.meta.update({k: v for k, v in json.loads(meta.read_text(encoding="utf-8")).items()
                           if k in ("description", "fqbn", "notes")})
        except (OSError, json.JSONDecodeError):
            pass
    p.meta.setdefault("description", f"Importé depuis {source}")
    p.sauver_meta()
    return p
