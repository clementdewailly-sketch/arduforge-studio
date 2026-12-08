"""Gestionnaire de bibliothèques Arduino (via arduino-cli) : recherche, installation, mise à jour, désinstallation.

Sécurité : les noms viennent de l'index officiel d'arduino-cli et sont passés tels quels en arguments (pas de
shell) ; jamais d'installation depuis un fichier zip ou une adresse git ; seules les bibliothèques installées par
l'utilisateur peuvent être désinstallées (pas celles fournies avec les cartes).
"""
import html
import json
import re
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

MAX_RESULTATS = 200


@dataclass
class Lib:
    nom: str
    version: str = ""          # version installée (liste) ou dernière version (recherche)
    derniere: str = ""         # dernière version disponible
    auteur: str = ""
    phrase: str = ""
    details: str = ""
    site: str = ""
    utilisateur: bool = True   # installée par l'utilisateur (désinstallable)


def _json(texte: str):
    try:
        return json.loads(texte or "null")
    except ValueError:
        return None


def nom_sur(nom: str) -> bool:
    """Nom de bibliothèque acceptable comme argument (jamais une option ni un chemin)."""
    return bool(nom) and not nom.startswith("-") and len(nom) < 200 and not re.search(r"[\\/:*?\"<>|\x00-\x1f]", nom)


def _version_cle(v: str):
    return [int(x) if x.isdigit() else -1 for x in re.split(r"[.\-+]", v or "")]


def analyser_recherche(texte: str) -> list[Lib]:
    """Sortie de « arduino-cli lib search --format json » (anciens et nouveaux formats)."""
    donnees = _json(texte)
    libs = donnees.get("libraries") if isinstance(donnees, dict) else None
    res = []
    for d in libs or []:
        if not isinstance(d, dict) or not nom_sur(d.get("name", "")):
            continue
        derniere = d.get("latest") or {}
        if not derniere and isinstance(d.get("releases"), dict) and d["releases"]:
            derniere = d["releases"][max(d["releases"], key=_version_cle)]
        res.append(Lib(d["name"], derniere.get("version", ""), derniere.get("version", ""),
                       derniere.get("author", ""), derniere.get("sentence", ""), derniere.get("paragraph", ""),
                       derniere.get("website", "")))
    return res[:MAX_RESULTATS]


def analyser_liste(texte: str) -> list[Lib]:
    """Sortie de « arduino-cli lib list --format json » (anciens et nouveaux formats)."""
    donnees = _json(texte)
    if isinstance(donnees, dict):
        donnees = donnees.get("installed_libraries")
    res = []
    for d in donnees or []:
        lib = (d or {}).get("library") or {}
        if not nom_sur(lib.get("name", "")):
            continue
        dispo = ((d or {}).get("release") or {}).get("version", "")
        lieu = str(lib.get("location", "user")).lower()
        res.append(Lib(lib["name"], lib.get("version", ""), dispo, lib.get("author", ""), lib.get("sentence", ""),
                       lib.get("paragraph", ""), lib.get("website", ""), utilisateur="user" in lieu))
    return sorted(res, key=lambda x: x.nom.lower())


class DialogueBibliotheques(QDialog):
    """Fenêtre non modale : Rechercher / Installées."""

    def __init__(self, cli, parent=None):
        super().__init__(parent)
        self.cli = cli
        self.setWindowTitle("Bibliothèques")
        self.resize(820, 560)
        self.installees: dict[str, Lib] = {}
        self.resultats: list[Lib] = []
        self._index_essaye = False

        self.recherche = QLineEdit(placeholderText="Nom ou sujet (ex : servo, DHT22, écran OLED, NeoPixel)…")
        self.recherche.returnPressed.connect(self.chercher)
        b_chercher = QPushButton("Rechercher")
        b_chercher.clicked.connect(self.chercher)
        self.liste_r = QListWidget()
        haut = QHBoxLayout()
        haut.addWidget(self.recherche, 1)
        haut.addWidget(b_chercher)
        page_r = QWidget()
        v = QVBoxLayout(page_r)
        v.addLayout(haut)
        v.addWidget(self.liste_r, 1)

        self.liste_i = QListWidget()
        page_i = QWidget()
        v = QVBoxLayout(page_i)
        v.addWidget(self.liste_i, 1)

        self.onglets = QTabWidget()
        self.onglets.addTab(page_r, "Rechercher")
        self.onglets.addTab(page_i, "Installées")
        self.fiche = QTextBrowser(openExternalLinks=True)
        self.fiche.setMinimumWidth(300)
        self.b_installer = QPushButton("Installer")
        self.b_maj = QPushButton("Mettre à jour")
        self.b_desinstaller = QPushButton("Désinstaller")
        self.b_installer.clicked.connect(self.installer)
        self.b_maj.clicked.connect(self.mettre_a_jour)
        self.b_desinstaller.clicked.connect(self.desinstaller)
        self.etat = QLabel(objectName="discret", wordWrap=True)

        droite = QVBoxLayout()
        droite.addWidget(self.fiche, 1)
        boutons = QHBoxLayout()
        for b in (self.b_installer, self.b_maj, self.b_desinstaller):
            boutons.addWidget(b)
        droite.addLayout(boutons)
        corps = QHBoxLayout()
        corps.addWidget(self.onglets, 3)
        corps.addLayout(droite, 2)
        lay = QVBoxLayout(self)
        lay.addLayout(corps, 1)
        lay.addWidget(self.etat)

        self.liste_r.currentItemChanged.connect(lambda *_: self._montrer())
        self.liste_i.currentItemChanged.connect(lambda *_: self._montrer())
        self.onglets.currentChanged.connect(lambda _: self._montrer())
        self.cli.occupe.connect(lambda _: self._montrer())
        self._montrer()

    # --- données ----------------------------------------------------------
    def actualiser(self):
        """Liste des bibliothèques installées (au premier affichage et après chaque changement)."""
        if self.cli.est_occupe:
            return
        self.etat.setText("Lecture des bibliothèques installées…")
        self.cli.lancer(["lib", "list", "--format", "json"], self._liste_recue, diffuser=False)

    def _liste_recue(self, ok, sortie):
        libs = analyser_liste(sortie) if ok else []
        self.installees = {lib.nom: lib for lib in libs}
        self.liste_i.clear()
        for lib in libs:
            maj = lib.derniere and _version_cle(lib.derniere) > _version_cle(lib.version)
            it = QListWidgetItem(f"{lib.nom}  {lib.version}" + (f"   ⬆ {lib.derniere}" if maj else "")
                                 + ("" if lib.utilisateur else "   (fournie avec la carte)"))
            it.setData(Qt.ItemDataRole.UserRole, lib)
            self.liste_i.addItem(it)
        nb_maj = sum(1 for lib in libs if lib.derniere and _version_cle(lib.derniere) > _version_cle(lib.version))
        self.etat.setText(f"{len(libs)} bibliothèque(s) installée(s)" + (f", {nb_maj} mise(s) à jour disponible(s)."
                                                                          if nb_maj else ".") if ok else
                          "Impossible de lire les bibliothèques installées (arduino-cli est-il configuré ?).")
        self._remplir_resultats()

    def chercher(self):
        termes = self.recherche.text().strip()
        if len(termes) < 2:
            self.etat.setText("Tape au moins 2 caractères.")
            return
        if self.cli.est_occupe:
            self.etat.setText("Une opération est en cours (compilation, téléversement…), patiente.")
            return
        self.etat.setText(f"Recherche de « {termes} »…")
        self.cli.lancer(["lib", "search", *termes.split(), "--format", "json"],
                        lambda ok, out: self._resultats_recus(ok, out, termes), diffuser=False, delai_ms=120_000)

    def _resultats_recus(self, ok, sortie, termes):
        if not ok and not self._index_essaye:  # index absent ou trop vieux : on le télécharge une fois
            self._index_essaye = True
            self.etat.setText("Téléchargement de la liste des bibliothèques…")
            def apres_index(ok2, _):
                if ok2:
                    self.chercher()
                else:
                    self.etat.setText("Liste des bibliothèques indisponible (connexion Internet ?).")
            self.cli.lancer(["lib", "update-index"], apres_index, diffuser=False, delai_ms=self.cli.DELAIS["lib"])
            return
        self.resultats = analyser_recherche(sortie) if ok else []
        self._remplir_resultats()
        self.etat.setText(f"{len(self.resultats)} résultat(s) pour « {termes} »"
                          + (f" (les {MAX_RESULTATS} premiers)." if len(self.resultats) >= MAX_RESULTATS else ".")
                          if ok else "La recherche a échoué.")
        self.onglets.setCurrentIndex(0)

    def _remplir_resultats(self):
        self.liste_r.clear()
        for lib in self.resultats:
            inst = self.installees.get(lib.nom)
            it = QListWidgetItem(f"{lib.nom}  {lib.derniere}" + (f"   ✔ installée ({inst.version})" if inst else ""))
            it.setToolTip(lib.phrase)
            it.setData(Qt.ItemDataRole.UserRole, lib)
            self.liste_r.addItem(it)

    # --- affichage -------------------------------------------------------
    def _choisie(self) -> Lib | None:
        liste = self.liste_r if self.onglets.currentIndex() == 0 else self.liste_i
        it = liste.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _montrer(self):
        lib = self._choisie()
        inst = self.installees.get(lib.nom) if lib else None
        libre = not self.cli.est_occupe
        self.b_installer.setEnabled(bool(libre and lib and not inst))
        self.b_maj.setEnabled(bool(libre and inst and inst.derniere
                                   and _version_cle(inst.derniere) > _version_cle(inst.version)))
        self.b_desinstaller.setEnabled(bool(libre and inst and inst.utilisateur))
        if not lib:
            self.fiche.setHtml("<p>Cherche une bibliothèque par son nom ou par le composant (servo, DHT22, OLED…), "
                               "puis choisis-la pour voir sa fiche.</p><p>Les bibliothèques viennent de l'index "
                               "officiel Arduino. Préfère celles d'un auteur connu (Adafruit, Arduino…) et "
                               "régulièrement mises à jour.</p>")
            return
        e = html.escape
        lignes = [f"<h3>{e(lib.nom)}</h3>",
                  f"<p><b>Auteur :</b> {e(lib.auteur) or '—'}<br><b>Dernière version :</b> {e(lib.derniere) or '—'}"]
        if inst:
            lignes.append(f"<br><b>Installée :</b> {e(inst.version)}"
                          + ("" if inst.utilisateur else " (fournie avec le support de la carte)"))
        lignes.append("</p>")
        if lib.phrase:
            lignes.append(f"<p>{e(lib.phrase)}</p>")
        if lib.details and lib.details != lib.phrase:
            lignes.append(f"<p>{e(lib.details)}</p>")
        if lib.site.startswith(("https://", "http://")):
            lignes.append(f'<p><a href="{e(lib.site, True)}">{e(lib.site)}</a></p>')
        if inst:
            lignes.append("<p>Pour l'utiliser, ajoute en haut de ton programme le <code>#include</code> indiqué dans "
                          "sa documentation ou ses exemples.</p>")
        self.fiche.setHtml("".join(lignes))

    # --- actions -----------------------------------------------------------
    def _lancer(self, args, message, fini):
        lib = self._choisie()
        if not lib or self.cli.est_occupe:
            return
        self.etat.setText(message.format(lib.nom))
        self.cli.lancer(args(lib), lambda ok, _: (self.etat.setText(fini.format(lib.nom) if ok else
                                                                     f"Échec pour {lib.nom} (voir la Sortie)."),
                                                   self.actualiser()), delai_ms=self.cli.DELAIS["lib"])

    def installer(self):
        lib = self._choisie()
        if lib and nom_sur(lib.nom):
            self._lancer(lambda x: ["lib", "install", f"{x.nom}@{x.derniere}" if x.derniere else x.nom],
                         "Installation de {} (et des bibliothèques dont elle a besoin)…", "{} installée.")

    def mettre_a_jour(self):
        lib = self._choisie()
        if lib and nom_sur(lib.nom):
            self._lancer(lambda x: ["lib", "upgrade", x.nom], "Mise à jour de {}…", "{} mise à jour.")

    def desinstaller(self):
        lib = self._choisie()
        inst = self.installees.get(lib.nom) if lib else None
        if not inst or not inst.utilisateur or not nom_sur(inst.nom):
            return
        if QMessageBox.question(self, "Désinstaller", f"Désinstaller {inst.nom} {inst.version} ?\n\n"
                                "Les projets qui l'utilisent ne compileront plus tant qu'elle n'est pas "
                                "réinstallée.") != QMessageBox.StandardButton.Yes:
            return
        self._lancer(lambda x: ["lib", "uninstall", x.nom], "Désinstallation de {}…", "{} désinstallée.")
