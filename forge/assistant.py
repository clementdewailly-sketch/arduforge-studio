"""Assistant Claude intégré : discussion sur le code du projet, corrections appliquées après relecture."""
import difflib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QFontDatabase, QKeyEvent
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QPlainTextEdit, QPushButton, QTextBrowser, QToolButton,
                               QVBoxLayout, QWidget)

from . import theme as themes
from .surlignage import bloc_html

MODELES = {
    "claude-sonnet-5-5": "Sonnet 5.5 — rapide et précis",
    "claude-opus-5-5": "Opus 5.5 — le plus fort en code",
    "claude-haiku-5-5": "Haiku 5.5 — très rapide, économique",
}
MODELE_DEFAUT = "claude-sonnet-5-5"
SERVICE_CLE = "ArduForge Studio"
MAX_CONTEXTE = 120_000  # caractères de code envoyés au maximum

SYSTEME = """Tu es l'assistant de programmation intégré à Cuivre Studio, un environnement pour cartes \
Arduino / ESP en C++. Tu réponds en français, de façon claire et concise, à un développeur.

Priorité absolue : la sécurité de la carte, du PC et des composants. Signale toujours un risque matériel \
quand tu en vois un (courant max par broche ~20 mA sur AVR, logique 3,3 V contre 5 V, moteur/relais/bobine \
sans transistor ni diode de roue libre, LED sans résistance, alimentation insuffisante, court-circuit possible, \
broches réservées au démarrage sur ESP32…). Ne propose jamais de contourner les vérifications de téléversement.

Format des modifications : quand tu proposes de modifier ou de créer un fichier du projet, donne le fichier \
COMPLET dans un seul bloc ```cpp dont la toute première ligne est exactement `// Fichier: <chemin relatif>` \
(exemples : `// Fichier: Capteur.h`, `// Fichier: src/Ecran.cpp`). Un bloc par fichier. L'utilisateur verra la \
différence et choisira de l'appliquer. Pour un simple extrait d'illustration, n'ajoute pas cette ligne. \
Garde le style et les noms existants (souvent en français) et ne change que ce qui est utile."""

SOURCES = {"auto": "Automatique (compte Claude si connecté)", "claude_code": "Mon compte Claude (Claude Code)",
           "api": "Clé API Anthropic"}

AIDE_INSTALLATION = """**Connecter ton compte Claude, sans clé API**

Il faut un abonnement Claude Pro, Max, Team ou Enterprise, et l'outil officiel **Claude Code** installé sur ce PC :

1. Ouvre **PowerShell** (menu Démarrer → « PowerShell »).
2. Tape cette commande puis Entrée :

```
winget install Anthropic.ClaudeCode
```

   (ou, si winget n'est pas disponible : `irm https://claude.ai/install.ps1 | iex`)
3. Reviens ici et clique sur **Revérifier**, puis sur **Se connecter** : la connexion se fait dans ton navigateur.

Claude Code est lancé par Cuivre Studio **sans aucun outil** : il ne peut ni lire tes fichiers, ni exécuter de commande, \
ni téléverser. Il répond seulement, et chaque modification passe par la différence que tu valides."""

RE_FICHIER = re.compile(r"^\s*//\s*Fichier\s*:\s*(\S+)\s*$")


# --------------------------------------------------------------------------
# Clé API : variable d'environnement, sinon coffre de Windows (keyring)
# --------------------------------------------------------------------------
_cle_session = ""


def lire_cle() -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"]
    try:
        import keyring
        return keyring.get_password(SERVICE_CLE, "anthropic") or _cle_session
    except Exception:
        return _cle_session


def ecrire_cle(cle: str) -> bool:
    """True si stockée dans le gestionnaire d'identifiants Windows, False si gardée pour la session."""
    global _cle_session
    _cle_session = cle
    try:
        import keyring
        if cle:
            keyring.set_password(SERVICE_CLE, "anthropic", cle)
        else:
            keyring.delete_password(SERVICE_CLE, "anthropic")
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# Requête en arrière-plan (streaming)
# --------------------------------------------------------------------------
class Requete(QThread):
    morceau = Signal(str)
    fini = Signal()
    erreur = Signal(str)

    def __init__(self, cle, modele, systeme, messages, parent=None):
        super().__init__(parent)
        self.cle, self.modele, self.systeme, self.messages = cle, modele, systeme, messages

    def run(self):
        try:
            import anthropic
        except ImportError:
            self.erreur.emit("Le module « anthropic » n'est pas installé : pip install anthropic")
            return
        try:
            client = anthropic.Anthropic(api_key=self.cle, timeout=180, max_retries=2)
            with client.messages.stream(model=self.modele, max_tokens=8000, system=self.systeme,
                                        messages=self.messages) as flux:
                for texte in flux.text_stream:
                    if self.isInterruptionRequested():
                        break
                    self.morceau.emit(texte)
            self.fini.emit()
        except anthropic.AuthenticationError:
            self.erreur.emit("Clé API refusée. Vérifie-la dans Outils > Paramètres.")
        except anthropic.APIConnectionError:
            self.erreur.emit("Impossible de joindre l'API : vérifie ta connexion internet.")
        except anthropic.RateLimitError:
            self.erreur.emit("Trop de requêtes pour le moment, réessaie dans un instant.")
        except anthropic.APIStatusError as e:
            self.erreur.emit(f"Erreur de l'API ({e.status_code}).")
        except Exception as e:  # on ne laisse jamais planter l'appli
            self.erreur.emit(f"Erreur : {e}")


# --------------------------------------------------------------------------
# Compte Claude via Claude Code (sans clé API) : on pilote la commande « claude »
# installée sur le PC, en mode non interactif et SANS aucun outil (elle ne peut
# ni lire, ni modifier, ni exécuter quoi que ce soit : elle ne fait que répondre).
# --------------------------------------------------------------------------
INSTALLER_CLAUDE = "winget install Anthropic.ClaudeCode"
_SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def claude_code_autorise(reglages) -> bool:
    """Mode personnel uniquement : Anthropic n'autorise pas une appli distribuée à proposer la connexion
    avec un abonnement Claude. Absent pour tout le monde, sauf sur le PC du développeur qui l'active
    (raccourci caché dans Paramètres, ou variable d'environnement CUIVRE_CLAUDE_CODE=1)."""
    return os.environ.get("CUIVRE_CLAUDE_CODE") == "1" or \
        str(reglages.value("perso/claude_code", False)).lower() == "true"


def trouver_claude() -> str:
    exe = shutil.which("claude")
    if exe:
        return exe
    maison = Path.home()
    for c in (maison / ".local/bin/claude.exe", maison / ".local/bin/claude",
              Path(os.environ.get("APPDATA", maison)) / "npm/claude.cmd"):
        if c.is_file():
            return str(c)
    return ""


def _env_claude() -> dict:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # sinon Claude Code facture la clé au lieu du compte
    return env


def alias_modele(modele: str) -> str:
    return next((a for a in ("opus", "haiku") if a in modele), "sonnet")


class EtatClaudeCode(QThread):
    """Vérifie en arrière-plan si Claude Code est installé et connecté."""
    resultat = Signal(str, str)  # "absent" | "deconnecte" | "connecte", détail

    def run(self):
        exe = trouver_claude()
        if not exe:
            self.resultat.emit("absent", "")
            return
        try:
            r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=20, env=_env_claude(), creationflags=_SANS_FENETRE)
        except (OSError, subprocess.SubprocessError) as e:
            self.resultat.emit("absent", str(e))
            return
        detail = ""
        try:
            info = json.loads(r.stdout)
            detail = info.get("email") or info.get("account", {}).get("email", "") if isinstance(info, dict) else ""
            if isinstance(info, dict) and info.get("loggedIn") is False:
                r.returncode = 1
        except (ValueError, AttributeError):
            pass
        self.resultat.emit("connecte" if r.returncode == 0 else "deconnecte", detail or "")


def connecter_claude_code() -> bool:
    """Ouvre la connexion au compte Claude dans une fenêtre à part (navigateur) : rien n'est saisi par l'appli."""
    exe = trouver_claude()
    if not exe:
        return False
    try:
        if sys.platform == "win32":
            subprocess.Popen([exe, "auth", "login"], env=_env_claude(),
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            subprocess.Popen([exe, "auth", "login"], env=_env_claude())
        return True
    except OSError:
        return False


class RequeteClaudeCode(QThread):
    """Même interface que Requete, mais via « claude -p » et l'abonnement Claude."""
    morceau = Signal(str)
    fini = Signal()
    erreur = Signal(str)

    def __init__(self, modele, systeme, messages, parent=None):
        super().__init__(parent)
        self.modele, self.systeme, self.messages = modele, systeme, messages
        self.proc: subprocess.Popen | None = None

    def _invite(self) -> str:
        *avant, dernier = self.messages
        if not avant:
            return dernier["content"]
        hist = "\n\n".join(f"<{m['role']}>\n{m['content']}\n</{m['role']}>" for m in avant)
        return f"<historique_de_la_discussion>\n{hist}\n</historique_de_la_discussion>\n\n{dernier['content']}"

    def tuer(self):
        p = self.proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    def run(self):
        exe = trouver_claude()
        if not exe:
            self.erreur.emit("Claude Code n'est pas installé sur ce PC.")
            return
        dossier = tempfile.mkdtemp(prefix="arduforge_claude_")  # dossier vide : aucun fichier du PC exposé
        systeme = Path(dossier) / "systeme.txt"
        journal = Path(dossier) / "erreurs.txt"
        try:
            systeme.write_text(self.systeme, encoding="utf-8")
            with open(journal, "w", encoding="utf-8") as err:
                self.proc = subprocess.Popen(
                    [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
                     "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                     "--model", alias_modele(self.modele), "--append-system-prompt-file", str(systeme)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, cwd=dossier,
                    env=_env_claude(), creationflags=_SANS_FENETRE, text=True, encoding="utf-8", errors="replace")
                self.proc.stdin.write(self._invite())
                self.proc.stdin.close()
                recu, resultat = False, None
                for ligne in self.proc.stdout:
                    if self.isInterruptionRequested():
                        self.tuer()
                        break
                    try:
                        m = json.loads(ligne)
                    except ValueError:
                        continue
                    if m.get("type") == "stream_event":
                        d = m.get("event", {}).get("delta", {})
                        if d.get("type") == "text_delta" and d.get("text"):
                            recu = True
                            self.morceau.emit(d["text"])
                    elif m.get("type") == "result":
                        resultat = m
                self.proc.wait(timeout=10)
            if self.isInterruptionRequested():
                self.fini.emit()
            elif resultat and resultat.get("is_error"):
                self.erreur.emit(self._message(str(resultat.get("result", ""))))
            elif resultat:
                if not recu and resultat.get("result"):
                    self.morceau.emit(str(resultat["result"]))
                self.fini.emit()
            else:
                self.erreur.emit(self._message(journal.read_text(encoding="utf-8", errors="replace")))
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            self.tuer()
            self.erreur.emit(f"Claude Code n'a pas pu répondre : {e}")
        finally:
            shutil.rmtree(dossier, ignore_errors=True)

    @staticmethod
    def _message(txt: str) -> str:
        bas = txt.lower()
        if any(m in bas for m in ("log in", "login", "not logged", "authenticat", "/login")):
            return "Ton compte Claude n'est pas connecté : clique sur « Se connecter » en haut du panneau."
        if "limit" in bas:
            return "Limite d'utilisation de ton abonnement atteinte pour le moment, réessaie plus tard."
        return "Claude Code a renvoyé une erreur : " + (txt.strip().splitlines() or ["inconnue"])[-1][:300]


# --------------------------------------------------------------------------
# Rendu Markdown -> HTML (sous-ensemble utile), avec blocs de code colorés
# --------------------------------------------------------------------------
def _en_ligne(txt: str, t: dict) -> str:
    txt = html.escape(txt)
    txt = re.sub(r"`([^`]+)`", lambda m: f'<code style="background:{t["surface2"]};color:{t["texte"]}">'
                 f"&nbsp;{m.group(1)}&nbsp;</code>", txt)
    txt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", txt)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", txt)


def _texte(md: str, t: dict) -> str:
    out, liste = [], None
    for ligne in md.split("\n"):
        s = ligne.strip()
        m_titre = re.match(r"(#{1,4})\s+(.*)", s)
        m_puce = re.match(r"([-*•]|\d+[.)])\s+(.*)", s)
        if m_puce:
            balise = "ol" if m_puce.group(1)[0].isdigit() else "ul"
            if liste != balise:
                out.append(f"</{liste}>" if liste else "")
                out.append(f"<{balise} style='margin-top:2px;margin-bottom:2px'>")
                liste = balise
            out.append(f"<li>{_en_ligne(m_puce.group(2), t)}</li>")
            continue
        if liste:
            out.append(f"</{liste}>")
            liste = None
        if m_titre:
            out.append(f'<p style="margin-top:8px"><b style="color:{t["texte"]}">{_en_ligne(m_titre.group(2), t)}</b></p>')
        elif s:
            out.append(f"<p style='margin-top:3px;margin-bottom:3px'>{_en_ligne(s, t)}</p>")
    if liste:
        out.append(f"</{liste}>")
    return "".join(out)


def rendre(md: str, t: dict, police: str, blocs: list, en_cours=False) -> str:
    """Convertit une réponse en HTML ; ajoute chaque bloc de code à `blocs` (fichier, code)."""
    parties = re.split(r"```[\w+-]*[ \t]*\n?", md)
    out = []
    for i, partie in enumerate(parties):
        if i % 2 == 0:
            out.append(_texte(partie, t))
            continue
        code = partie.rstrip("\n")
        premiere = code.split("\n", 1)[0]
        m = RE_FICHIER.match(premiere)
        fichier = m.group(1) if m else None
        idx = len(blocs)
        blocs.append((fichier, code))
        ferme = i < len(parties) - 1 or not en_cours
        entete = (f'<tr><td style="color:{t["texte2"]};font-size:11px">📄 {html.escape(fichier)}</td></tr>'
                  if fichier else "")
        liens = ""
        if ferme:
            a = f'style="color:{t["accent"]};text-decoration:none"'
            actions = ([f'<a href="action:appliquer:{idx}" {a}><b>▶ Appliquer à {html.escape(fichier)}</b></a>']
                       if fichier else [f'<a href="action:inserer:{idx}" {a}>↳ Insérer au curseur</a>'])
            actions.append(f'<a href="action:copier:{idx}" {a}>⧉ Copier</a>')
            liens = f'<tr><td style="padding-top:4px">{"&nbsp;&nbsp;&nbsp;".join(actions)}</td></tr>'
        out.append(f'<table width="100%" cellspacing="0" cellpadding="0" style="margin:6px 0">{entete}'
                   f'<tr><td bgcolor="{t["editeur"]}" style="padding:10px;border:1px solid {t["bordure"]}">'
                   f'<span style="font-family:\'{police}\';font-size:12px;color:{t["texte"]}">'
                   f"{bloc_html(code, t)}</span></td></tr>{liens}</table>")
    return "".join(out)


def diff_html(ancien: str, nouveau: str, t: dict, police: str) -> tuple[str, int, int]:
    plus = moins = 0
    lignes = []
    for l in difflib.unified_diff(ancien.splitlines(), nouveau.splitlines(), "avant", "après", n=3, lineterm=""):
        if l.startswith(("---", "+++")):
            continue
        if l.startswith("@@"):
            lignes.append(f'<span style="color:{t["info"]}">{html.escape(l)}</span>')
            continue
        couleur, fond = t["texte2"], None
        if l.startswith("+"):
            plus += 1
            couleur, fond = t["succes"], themes._rgba(t["succes"], 0.12)
        elif l.startswith("-"):
            moins += 1
            couleur, fond = t["erreur"], themes._rgba(t["erreur"], 0.12)
        style = f"color:{couleur}" + (f";background-color:{fond}" if fond else "")
        lignes.append(f'<span style="{style}">{html.escape(l).replace(" ", "&nbsp;") or "&nbsp;"}</span>')
    return (f'<div style="font-family:\'{police}\';font-size:12px">{"<br>".join(lignes)}</div>', plus, moins)


class DialogueDiff(QDialog):
    def __init__(self, rel, ancien, nouveau, t, police, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Modifications proposées — {rel}")
        self.resize(820, 600)
        contenu, plus, moins = diff_html(ancien, nouveau, t, police)
        titre = QLabel(f"<b>{html.escape(rel)}</b> &nbsp; <span style='color:{t['succes']}'>+{plus}</span> "
                       f"<span style='color:{t['erreur']}'>−{moins}</span> lignes"
                       + ("" if ancien else " &nbsp;(nouveau fichier)"))
        vue = QTextBrowser()
        vue.setHtml(contenu)
        info = QLabel("Une sauvegarde du projet est faite avant. Après application : Ctrl+Z pour annuler, "
                      "Ctrl+S pour enregistrer. Rien n'est téléversé automatiquement.", objectName="discret",
                      wordWrap=True)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        b.button(QDialogButtonBox.StandardButton.Ok).setText("Appliquer")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addWidget(titre)
        v.addWidget(vue, 1)
        v.addWidget(info)
        v.addWidget(b)


# --------------------------------------------------------------------------
# Panneau de discussion
# --------------------------------------------------------------------------
class _Saisie(QPlainTextEdit):
    envoyer = Signal()

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.envoyer.emit()
            return
        super().keyPressEvent(e)


class PanneauAssistant(QWidget):
    appliquer = Signal(str, str)  # chemin relatif, contenu complet
    inserer = Signal(str)
    configurer = Signal()

    RAPIDES = [
        ("Expliquer", "Explique simplement ce que fait le fichier ouvert, puis comment il s'articule avec le reste du projet."),
        ("Corriger les erreurs", "Analyse la dernière sortie de compilation et corrige les erreurs. Donne les fichiers corrigés."),
        ("Relire", "Relis le fichier ouvert : bugs, risques pour le matériel, et améliorations simples. Propose le fichier corrigé si besoin."),
        ("Commenter", "Ajoute des commentaires clairs en français au fichier ouvert, sans changer le comportement."),
    ]

    def __init__(self, contexte_fn, reglages, parent=None):
        super().__init__(parent)
        self.contexte_fn = contexte_fn
        self.r = reglages
        self.theme = themes.get(themes.DEFAUT)
        self.historique: list[dict] = []  # envoyé à l'API
        self.affichage: list[tuple[str, str]] = []  # (role, texte) ; role : user | assistant | erreur
        self.blocs: list = []
        self.requete: Requete | None = None
        self.police = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()

        self.modele = QComboBox()
        for cle, nom in MODELES.items():
            self.modele.addItem(nom, cle)
        self.modele.setCurrentIndex(max(0, self.modele.findData(reglages.value("modele", MODELE_DEFAUT))))
        self.modele.currentIndexChanged.connect(lambda _: reglages.setValue("modele", self.modele.currentData()))
        nouveau = QToolButton(text="Nouvelle discussion", objectName="lien")
        nouveau.clicked.connect(self.effacer)
        haut = QHBoxLayout()
        haut.addWidget(self.modele, 1)
        haut.addWidget(nouveau)

        # d'où viennent les réponses : compte Claude (Claude Code) ou clé API
        self.source = QComboBox()
        for cle, nom in SOURCES.items():
            self.source.addItem(nom, cle)
        self.source.setCurrentIndex(max(0, self.source.findData(reglages.value("source_ia", "auto"))))
        self.source.currentIndexChanged.connect(self._source_changee)
        self.etat_cc = QLabel(objectName="discret", textFormat=Qt.TextFormat.RichText)
        self.etat_cc.linkActivated.connect(self._action_cc)
        self.bloc_source = QWidget()
        ligne_source = QHBoxLayout(self.bloc_source)
        ligne_source.setContentsMargins(0, 0, 0, 0)
        ligne_source.addWidget(QLabel("Réponses via"))
        ligne_source.addWidget(self.source, 1)
        self.perso = claude_code_autorise(reglages)
        self.claude_code = "inconnu"
        self._verif: EtatClaudeCode | None = None
        self.relance_verif = QTimer(self, interval=4000, timeout=self.verifier_claude_code)
        self._essais_verif = 0

        self.vue = QTextBrowser(openLinks=False)
        self.vue.anchorClicked.connect(self._lien)

        rapides = QHBoxLayout()
        rapides.setSpacing(4)
        for nom, invite in self.RAPIDES:
            b = QPushButton(nom)
            b.clicked.connect(lambda _=False, i=invite: self.envoyer(i))
            rapides.addWidget(b)

        self.saisie = _Saisie(placeholderText="Pose ta question sur le code…  (Entrée pour envoyer, Maj+Entrée = nouvelle ligne)")
        self.saisie.setFixedHeight(72)
        self.saisie.envoyer.connect(lambda: self.envoyer(self.saisie.toPlainText()))
        self.bouton = QPushButton("Envoyer")
        self.bouton.setDefault(True)
        self.bouton.clicked.connect(self._bouton)
        bas = QHBoxLayout()
        bas.addWidget(self.saisie, 1)
        bas.addWidget(self.bouton, 0, Qt.AlignmentFlag.AlignBottom)
        self.note = note = QLabel(objectName="discret")
        note.setWordWrap(True)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 4, 8, 8)
        v.addLayout(haut)
        v.addWidget(self.bloc_source)
        v.addWidget(self.etat_cc)
        v.addWidget(self.vue, 1)
        v.addLayout(rapides)
        v.addLayout(bas)
        v.addWidget(note)

        self.minuteur = QTimer(self, singleShot=True, interval=70, timeout=self.rendre)
        self.definir_mode_perso(self.perso)

    # --- source des réponses -------------------------------------------------
    def definir_mode_perso(self, actif: bool):
        """Affiche (ou retire) le choix « Mon compte Claude » ; sans lui, seule la clé API est utilisée."""
        self.perso = bool(actif)
        self.bloc_source.setVisible(self.perso)
        self.etat_cc.setVisible(self.perso)
        if self.perso:
            QTimer.singleShot(400, self.verifier_claude_code)
        else:
            self.relance_verif.stop()
        self._maj_etat_cc()
        if not self.affichage:
            self.rendre()

    def verifier_claude_code(self):
        if self._verif and self._verif.isRunning():
            return
        self._verif = EtatClaudeCode(self)
        self._verif.resultat.connect(self._etat_recu)
        self._verif.start()

    def _etat_recu(self, etat, detail):
        self.claude_code = etat
        self.detail_cc = detail
        if etat == "connecte" or self._essais_verif <= 0:
            self.relance_verif.stop()
        self._essais_verif -= 1
        self._maj_etat_cc()
        if not self.affichage:
            self.rendre()

    def _source_changee(self):
        self.r.setValue("source_ia", self.source.currentData())
        self._maj_etat_cc()
        if not self.affichage:
            self.rendre()

    def backend(self) -> str:
        """« claude_code », « api » ou « » (rien de configuré)."""
        if not self.perso:
            return "api" if lire_cle() else ""
        choix = self.source.currentData()
        if choix == "claude_code":
            return "claude_code"
        if choix == "api":
            return "api" if lire_cle() else ""
        if self.claude_code == "connecte":
            return "claude_code"
        return "api" if lire_cle() else ""

    def _maj_etat_cc(self):
        t = self.theme
        lien = f"color:{t['accent']}"
        choix = self.source.currentData()
        if choix == "api":
            txt = "Clé API : " + ("enregistrée ✓" if lire_cle() else f"<a href='configurer' style='{lien}'>à configurer</a>")
        elif self.claude_code == "connecte":
            txt = "● Compte Claude connecté" + (f" ({html.escape(self.detail_cc)})" if getattr(self, "detail_cc", "") else "") \
                + f" · <a href='deconnexion' style='{lien}'>aide</a>"
        elif self.claude_code == "deconnecte":
            txt = f"○ Claude Code installé, compte non connecté · <a href='connexion' style='{lien}'>Se connecter</a>"
        elif self.claude_code == "absent":
            txt = (f"○ Claude Code n'est pas installé · <a href='installer' style='{lien}'>Comment l'installer</a>"
                   f" · <a href='verifier' style='{lien}'>Revérifier</a>")
        else:
            txt = "Recherche de Claude Code…"
        self.etat_cc.setText(f"<span style='color:{t['texte2']}'>{txt}</span>")
        self.note.setText("Le code du projet ouvert est envoyé à Claude (ton compte, via Claude Code, sans aucun "
                          "accès à tes fichiers)." if self.backend() == "claude_code"
                          else "Le code du projet ouvert est envoyé à l'API Anthropic pour répondre.")

    def _action_cc(self, action):
        if action == "configurer":
            self.configurer.emit()
        elif action == "verifier":
            self.verifier_claude_code()
        elif action == "connexion":
            if connecter_claude_code():
                self.affichage.append(("info", "Une fenêtre s'est ouverte : connecte-toi à ton compte Claude dans "
                                               "le navigateur (c'est toi qui saisis tes identifiants, jamais l'appli). "
                                               "Le panneau se met à jour tout seul."))
                self.rendre()
                self._essais_verif = 30
                self.relance_verif.start()
        elif action == "installer":
            self.affichage.append(("info", AIDE_INSTALLATION))
            self.rendre()
        elif action == "deconnexion":
            self.affichage.append(("info", "Les réponses utilisent ton abonnement Claude (Pro, Max, Team ou "
                                           "Enterprise) via Claude Code, sans clé API. Pour changer de compte : "
                                           "ouvre un terminal et tape `claude auth logout`, puis reconnecte-toi ici."))
            self.rendre()

    # --- apparence ---------------------------------------------------------
    def definir_theme(self, t, police=""):
        self.theme = t
        if police:
            self.police = police
        if hasattr(self, "etat_cc"):
            self._maj_etat_cc()
        self.vue.setStyleSheet(f"QTextBrowser {{ background:{t['fond']}; color:{t['texte']}; border:none; }}")
        self.rendre()

    def rendre(self):
        t = self.theme
        barre = self.vue.verticalScrollBar()
        en_bas = barre.value() >= barre.maximum() - 30
        self.blocs = []
        if not self.affichage:
            cle = "" if self.backend() else (
                f"<p>Pour commencer, connecte ton <b>compte Claude</b> (via Claude Code, sans clé) "
                f"ou <a href='action:configurer' style='color:{t['accent']}'>configure une clé API Anthropic</a>.</p>"
                if self.perso else
                f"<p>Pour commencer, <a href='action:configurer' style='color:{t['accent']}'>configure ta clé API "
                f"Anthropic</a> (console.anthropic.com). Elle reste rangée dans le coffre de Windows.</p>")
            corps = (f"<div style='color:{t['texte2']}'><p style='font-size:15px;color:{t['texte']}'><b>✦ Assistant Claude</b></p>"
                     "<p>Je vois le fichier ouvert, les autres fichiers du projet et la dernière compilation.</p>"
                     "<p>Demande-moi d'expliquer, de corriger ou d'améliorer ton code : chaque modification "
                     "s'affiche d'abord en différence, et tu choisis de l'appliquer.</p>"
                     f"<p>Astuce : sélectionne du code puis clic droit → « Demander à Claude ».</p>{cle}</div>")
        else:
            morceaux = []
            for i, (role, texte) in enumerate(self.affichage):
                en_cours = self.requete is not None and i == len(self.affichage) - 1
                if role == "user":
                    morceaux.append(
                        f"<table width='100%' cellpadding='10' style='margin-top:10px'><tr><td bgcolor='{t['surface2']}'>"
                        f"<span style='color:{t['texte3']};font-size:10px'><b>TOI</b></span><br>"
                        f"{html.escape(texte).replace(chr(10), '<br>')}</td></tr></table>")
                elif role == "erreur":
                    morceaux.append(f"<p style='color:{t['erreur']}'>⚠ {html.escape(texte)}</p>")
                elif role == "info":
                    morceaux.append(f"<div style='color:{t['texte2']};margin-top:10px'>{rendre(texte, t, self.police, self.blocs)}</div>")
                else:
                    curseur = f"<span style='color:{t['accent']}'> ▍</span>" if en_cours else ""
                    morceaux.append(f"<p style='margin-top:12px;color:{t['accent']};font-size:10px'><b>✦ CLAUDE</b></p>"
                                    + rendre(texte or "…", t, self.police, self.blocs, en_cours) + curseur)
            corps = "".join(morceaux)
        self.vue.setHtml(f"<div style='color:{t['texte']}'>{corps}</div>")
        if en_bas or self.requete:
            barre.setValue(barre.maximum())

    # --- envoi -------------------------------------------------------------
    def envoyer(self, texte: str):
        texte = texte.strip()
        if not texte or self.requete:
            return
        if self.perso and self.claude_code == "inconnu" and self._verif and self.source.currentData() != "api":
            self._verif.wait(5000)  # vérification du démarrage pas encore terminée
            QApplication.processEvents()
        source = self.backend()
        if not source:
            if self.perso and (self.source.currentData() == "claude_code" or self.claude_code in ("deconnecte", "absent")):
                self._action_cc("connexion" if self.claude_code == "deconnecte" else "installer")
            else:
                self.configurer.emit()
            return
        self.saisie.clear()
        self.historique.append({"role": "user", "content": texte})
        self.affichage += [("user", texte), ("assistant", "")]
        systeme = SYSTEME + "\n\n" + self._contexte()
        if source == "claude_code":
            self.requete = RequeteClaudeCode(self.modele.currentData(), systeme, list(self.historique), self)
        else:
            self.requete = Requete(lire_cle(), self.modele.currentData(), systeme, list(self.historique), self)
        self.requete.morceau.connect(self._morceau)
        self.requete.fini.connect(self._fini)
        self.requete.erreur.connect(self._erreur)
        self.bouton.setText("Arrêter")
        self.requete.start()
        self.rendre()

    def demander(self, consigne: str, extrait: str = ""):
        """Depuis l'éditeur : question sur une sélection."""
        self.envoyer(consigne + (f"\n\n```cpp\n{extrait}\n```" if extrait else ""))

    def _contexte(self) -> str:
        c = self.contexte_fn()
        projet = c.get("projet")
        if not projet:
            return "Aucun projet n'est ouvert."
        parts = [f"<projet nom=\"{projet.nom}\" carte=\"{c.get('fqbn') or 'non choisie'}\">",
                 "Fichiers : " + ", ".join(c["fichiers"])]
        total = 0
        # fichier ouvert en premier, puis les autres (version de l'éditeur, même non enregistrée)
        for rel, code in sorted(c["contenus"].items(), key=lambda kv: kv[0] != c.get("courant")):
            if total + len(code) > MAX_CONTEXTE:
                parts.append(f"<fichier chemin=\"{rel}\">(trop long, non inclus)</fichier>")
                continue
            total += len(code)
            marque = " ouvert=\"oui\"" if rel == c.get("courant") else ""
            parts.append(f"<fichier chemin=\"{rel}\"{marque}>\n{code}\n</fichier>")
        if c.get("circuit"):
            parts.append(f"<circuit_du_projet>\n{c['circuit']}\n</circuit_du_projet>")
        if c.get("console"):
            parts.append(f"<derniere_sortie_compilation>\n{c['console']}\n</derniere_sortie_compilation>")
        parts.append("</projet>")
        return "\n".join(parts)

    def _morceau(self, txt):
        role, texte = self.affichage[-1]
        self.affichage[-1] = (role, texte + txt)
        if not self.minuteur.isActive():
            self.minuteur.start()

    def _fini(self):
        texte = self.affichage[-1][1]
        if texte:
            self.historique.append({"role": "assistant", "content": texte})
        else:
            self.historique.pop()
            self.affichage.pop()
        self._terminer()

    def _erreur(self, msg):
        if self.affichage and self.affichage[-1] == ("assistant", ""):
            self.affichage.pop()
        if self.historique and self.historique[-1]["role"] == "user":
            self.historique.pop()  # l'API exige l'alternance user/assistant
        self.affichage.append(("erreur", msg))
        self._terminer()

    def _terminer(self):
        if self.requete:
            self.requete.wait(2000)
            self.requete.deleteLater()
        self.requete = None
        self.bouton.setText("Envoyer")
        self.rendre()

    def _bouton(self):
        if self.requete:
            self.requete.requestInterruption()
            if isinstance(self.requete, RequeteClaudeCode):
                self.requete.tuer()
        else:
            self.envoyer(self.saisie.toPlainText())

    def effacer(self):
        if self.requete:
            return
        self.historique.clear()
        self.affichage.clear()
        self.rendre()

    def arreter(self):
        if self.requete:
            self.requete.requestInterruption()
            if isinstance(self.requete, RequeteClaudeCode):
                self.requete.tuer()
            self.requete.wait(3000)
        if self._verif:
            self._verif.wait(3000)

    def _lien(self, url):
        morceaux = url.toString().split(":")
        if morceaux[:2] == ["action", "configurer"]:
            self.configurer.emit()
            return
        if len(morceaux) != 3 or morceaux[0] != "action":
            return
        try:
            fichier, code = self.blocs[int(morceaux[2])]
        except (ValueError, IndexError):
            return
        if morceaux[1] == "copier":
            QApplication.clipboard().setText(code)
        elif morceaux[1] == "inserer":
            self.inserer.emit(code)
        elif morceaux[1] == "appliquer" and fichier:
            corps = code.split("\n", 1)[1] if "\n" in code else ""  # retire la ligne « // Fichier: »
            self.appliquer.emit(fichier, corps.rstrip("\n") + "\n")
