"""Gestion des projets (sketches Arduino) : création, fichiers .h/.cpp, sauvegardes."""
import datetime
import json
import re
import shutil
import zipfile
from pathlib import Path

NOM_VALIDE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,62}$")
EXT_SOURCES = {".ino", ".h", ".hpp", ".cpp", ".c"}
FICHIER_META = "projet.json"
DOSSIER_BUILD = ".build"
DOSSIER_SAUVEGARDES = ".sauvegardes"
DOSSIER_CORBEILLE = ".corbeille"
MAX_SAUVEGARDES = 20

INO_MODELE = """// {nom}.ino — créé le {date}

void setup() {{
  Serial.begin(9600);
}}

void loop() {{
}}
"""

H_MODELE = """#ifndef {garde}
#define {garde}

#include <Arduino.h>

// Déclarations de {nom}

#endif // {garde}
"""

CPP_MODELE = """#include "{nom}.h"

// Implémentation de {nom}
"""


class ErreurProjet(Exception):
    pass


RESERVES_WINDOWS = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)),
                    *(f"LPT{i}" for i in range(10))}


def nom_valide(nom: str) -> bool:
    return bool(NOM_VALIDE.match(nom or "")) and nom.upper() not in RESERVES_WINDOWS


def _verifier_nom(nom: str):
    if not nom_valide(nom):
        raise ErreurProjet(
            "Nom invalide : lettres, chiffres et _ uniquement, "
            "doit commencer par une lettre (63 caractères max)."
        )


class Projet:
    def __init__(self, chemin):
        self.chemin = Path(chemin).resolve()
        if not self.fichier_principal.exists():
            raise ErreurProjet(f"{self.fichier_principal.name} introuvable")
        self.meta = self._charger_meta()

    # --- propriétés -------------------------------------------------------
    @property
    def nom(self) -> str:
        return self.chemin.name

    @property
    def fichier_principal(self) -> Path:
        # Arduino impose : dossier MonProjet/ -> MonProjet.ino
        return self.chemin / f"{self.chemin.name}.ino"

    @property
    def dossier_build(self) -> Path:
        return self.chemin / DOSSIER_BUILD

    # --- métadonnées ------------------------------------------------------
    def _charger_meta(self) -> dict:
        f = self.chemin / FICHIER_META
        meta = {"description": "", "fqbn": "", "port": "", "notes": ""}
        if f.exists():
            try:
                meta.update(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                pass  # fichier abîmé : on garde les valeurs par défaut
        return meta

    def sauver_meta(self):
        f = self.chemin / FICHIER_META
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.meta, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)  # écriture atomique

    # --- création ---------------------------------------------------------
    @classmethod
    def creer(cls, racine, nom: str, description: str = "") -> "Projet":
        _verifier_nom(nom)
        chemin = Path(racine).resolve() / nom
        if chemin.exists():
            raise ErreurProjet(f"Le projet « {nom} » existe déjà.")
        chemin.mkdir(parents=True)
        date = datetime.date.today().strftime("%d/%m/%Y")
        (chemin / f"{nom}.ino").write_text(INO_MODELE.format(nom=nom, date=date), encoding="utf-8")
        p = cls(chemin)
        p.meta["description"] = description
        p.meta["cree_le"] = date
        p.sauver_meta()
        return p

    # --- fichiers ---------------------------------------------------------
    def fichiers(self) -> list[Path]:
        """Fichiers source compilés par Arduino : racine du sketch + src/ (récursif)."""
        res = [f for f in self.chemin.iterdir() if f.is_file() and f.suffix in EXT_SOURCES]
        src = self.chemin / "src"
        if src.is_dir():
            res += [f for f in src.rglob("*") if f.is_file() and f.suffix in EXT_SOURCES]
        principal = self.fichier_principal
        return sorted(res, key=lambda f: (f != principal, f.suffix != ".ino",
                                          str(f.relative_to(self.chemin)).lower()))

    def chemin_sur(self, relatif: str) -> Path:
        """Résout un chemin relatif en refusant toute sortie du dossier projet."""
        p = (self.chemin / relatif).resolve()
        if p != self.chemin and self.chemin not in p.parents:
            raise ErreurProjet("Chemin hors du projet refusé.")
        return p

    def ajouter_entete(self, nom: str, avec_cpp: bool = True, dans_src: bool = False) -> list[Path]:
        _verifier_nom(nom)
        dossier = self.chemin / "src" if dans_src else self.chemin
        h = dossier / f"{nom}.h"
        cpp = dossier / f"{nom}.cpp"
        if h.exists() or (avec_cpp and cpp.exists()):
            raise ErreurProjet(f"« {nom} » existe déjà dans le projet.")
        dossier.mkdir(exist_ok=True)
        garde = f"{nom.upper()}_H"
        h.write_text(H_MODELE.format(garde=garde, nom=nom), encoding="utf-8")
        crees = [h]
        if avec_cpp:
            cpp.write_text(CPP_MODELE.format(nom=nom), encoding="utf-8")
            crees.append(cpp)
        return crees

    def ajouter_fichier(self, nom_fichier: str) -> Path:
        base, ext = Path(nom_fichier).stem, Path(nom_fichier).suffix
        _verifier_nom(base)
        if ext not in EXT_SOURCES:
            raise ErreurProjet(f"Extension non autorisée : {ext or '(aucune)'}")
        f = self.chemin / f"{base}{ext}"
        if f.exists():
            raise ErreurProjet(f"{f.name} existe déjà.")
        f.write_text("", encoding="utf-8")
        return f

    def supprimer_fichier(self, fichier: Path):
        """Jamais d'effacement définitif : le fichier part dans .corbeille/."""
        fichier = Path(fichier).resolve()
        self.chemin_sur(str(fichier.relative_to(self.chemin)))
        if fichier == self.fichier_principal:
            raise ErreurProjet("Le fichier principal .ino ne peut pas être supprimé.")
        corbeille = self.chemin / DOSSIER_CORBEILLE
        corbeille.mkdir(exist_ok=True)
        horo = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.move(str(fichier), corbeille / f"{horo}_{fichier.name}")

    # --- sauvegardes ------------------------------------------------------
    def sauvegarder(self) -> Path:
        dossier = self.chemin / DOSSIER_SAUVEGARDES
        dossier.mkdir(exist_ok=True)
        horo = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        archive = dossier / f"{horo}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for f in self.fichiers():
                z.write(f, f.relative_to(self.chemin))
            meta = self.chemin / FICHIER_META
            if meta.exists():
                z.write(meta, FICHIER_META)
        anciennes = sorted(dossier.glob("*.zip"))
        for vieille in anciennes[:-MAX_SAUVEGARDES]:
            vieille.unlink()
        return archive


def lister_projets(racine) -> list[Projet]:
    racine = Path(racine)
    if not racine.is_dir():
        return []
    projets = []
    for d in sorted(racine.iterdir(), key=lambda d: d.name.lower()):
        if d.is_dir() and not d.name.startswith(".") and (d / f"{d.name}.ino").exists():
            try:
                projets.append(Projet(d))
            except ErreurProjet:
                pass
    return projets
