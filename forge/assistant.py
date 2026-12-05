"""Assistant Claude intégré : discussion sur le code du projet, corrections appliquées après relecture."""
import difflib
import html
import os
import re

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

SYSTEME = """Tu es l'assistant de programmation intégré à ArduForge Studio, un environnement pour cartes \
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
        note = QLabel("Le code du projet ouvert est envoyé à l'API Anthropic pour répondre.", objectName="discret")
        note.setWordWrap(True)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 4, 8, 8)
        v.addLayout(haut)
        v.addWidget(self.vue, 1)
        v.addLayout(rapides)
        v.addLayout(bas)
        v.addWidget(note)

        self.minuteur = QTimer(self, singleShot=True, interval=70, timeout=self.rendre)
        self.rendre()

    # --- apparence ---------------------------------------------------------
    def definir_theme(self, t, police=""):
        self.theme = t
        if police:
            self.police = police
        self.vue.setStyleSheet(f"QTextBrowser {{ background:{t['fond']}; color:{t['texte']}; border:none; }}")
        self.rendre()

    def rendre(self):
        t = self.theme
        barre = self.vue.verticalScrollBar()
        en_bas = barre.value() >= barre.maximum() - 30
        self.blocs = []
        if not self.affichage:
            cle = "" if lire_cle() else (f"<p><a href='action:configurer' style='color:{t['accent']}'>"
                                         "→ Configurer ta clé API Anthropic</a></p>")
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
        cle = lire_cle()
        if not cle:
            self.configurer.emit()
            return
        self.saisie.clear()
        self.historique.append({"role": "user", "content": texte})
        self.affichage += [("user", texte), ("assistant", "")]
        systeme = SYSTEME + "\n\n" + self._contexte()
        self.requete = Requete(cle, self.modele.currentData(), systeme, list(self.historique), self)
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
            self.requete.wait(3000)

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
