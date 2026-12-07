"""Contrôle des broches avant téléversement : repère les erreurs de câblage logiciel les plus courantes.

Analyse volontairement prudente : une broche dont le numéro dépend du programme (boucle, tableau, calcul)
n'est pas jugée, pour ne jamais crier au loup. Rien n'est modifié dans le code.
"""
import re
from dataclasses import dataclass
from pathlib import Path

_PWM_328 = {3, 5, 6, 9, 10, 11}
CARTES = {  # premières parties du FQBN -> description des broches
    "arduino:avr:uno": dict(nom="Uno", max=19, a0=14, nb_a=6, pwm=_PWM_328, serie_usb=True, entree_seule=()),
    "arduino:avr:nano": dict(nom="Nano", max=21, a0=14, nb_a=8, pwm=_PWM_328, serie_usb=True, entree_seule=(20, 21)),
    "arduino:avr:pro": dict(nom="Pro Mini", max=21, a0=14, nb_a=8, pwm=_PWM_328, serie_usb=True,
                            entree_seule=(20, 21)),
    "arduino:avr:mega": dict(nom="Mega", max=69, a0=54, nb_a=16, pwm=set(range(2, 14)) | {44, 45, 46},
                             serie_usb=True, entree_seule=()),
    "arduino:avr:megaADK": dict(nom="Mega ADK", max=69, a0=54, nb_a=16, pwm=set(range(2, 14)) | {44, 45, 46},
                                serie_usb=True, entree_seule=()),
}
_TYPES = r"(?:unsigned\s+)?(?:int|byte|uint8_t|int8_t|uint16_t|int16_t|short|long|pin_size_t|size_t)"
_DECL = re.compile(rf"(?:\b(?:static|const|constexpr|volatile)\s+)*\b{_TYPES}\s+(?:const\s+)?([A-Za-z_]\w*)\s*=\s*"
                   r"([A-Za-z_]\w*|\d+)\s*;")
_DEFINE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+\(?([A-Za-z_]\w*|\d+)\)?[ \t]*$", re.M)
_APPEL = re.compile(r"\b(pinMode|digitalWrite|digitalRead|analogWrite|analogRead|tone)\s*\(\s*([^,()]+?)\s*"
                    r"(?:,\s*([A-Za-z_]\w*))?\s*[,)]")


@dataclass
class Alerte:
    fichier: str
    ligne: int
    texte: str
    grave: bool = False  # risque pour la carte ou les composants


def _sans_commentaires(code: str) -> str:
    """Remplace commentaires et chaînes par des espaces (les numéros de ligne restent justes)."""
    def blanc(m):
        return re.sub(r"[^\n]", " ", m.group())
    return re.sub(r'//[^\n]*|/\*.*?(?:\*/|$)|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', blanc, code, flags=re.S)


def carte(fqbn: str) -> dict | None:
    return CARTES.get(":".join((fqbn or "").split(":")[:3]))


def analyser(fichiers: dict[str, str], fqbn: str = "", racine: Path | None = None) -> list[Alerte]:
    c = carte(fqbn)
    textes = {f: _sans_commentaires(t) for f, t in fichiers.items() if Path(f).suffix in (".ino", ".h", ".hpp", ".cpp", ".c")}
    tout = "\n".join(textes.values())

    # noms de broches : #define LED 13, const int LED = 13, int led = 13 (jamais réaffecté)
    valeurs: dict[str, set[str]] = {}
    for m in _DEFINE.finditer(tout):
        valeurs.setdefault(m.group(1), set()).add(m.group(2))
    for m in _DECL.finditer(tout):
        valeurs.setdefault(m.group(1), set()).add(m.group(2))
    for nom in list(valeurs):  # variable modifiée ailleurs dans le programme : on ne sait pas
        if len(re.findall(rf"\b{nom}\s*(?:=(?!=)|\+\+|--|[-+*/|&]=)", tout)) > 1 or \
                re.search(rf"(?:\+\+|--)\s*{nom}\b", tout):
            valeurs[nom] = set()

    def numero(expr: str, prof=0) -> int | None:
        expr = expr.strip()
        if expr.isdigit():
            return int(expr)
        if c and re.fullmatch(r"A\d{1,2}", expr) and int(expr[1:]) < c["nb_a"]:
            return c["a0"] + int(expr[1:])
        if c and expr == "LED_BUILTIN":
            return 13
        v = valeurs.get(expr)
        if v and len(v) == 1 and prof < 4:
            return numero(next(iter(v)), prof + 1)
        return None

    def nom_broche(n: int) -> str:
        if c and c["a0"] <= n < c["a0"] + c["nb_a"]:
            return f"{n} (A{n - c['a0']})"
        return str(n)

    appels = []  # (fichier, ligne, fonction, argument, numéro, mode)
    for f, t in textes.items():
        for m in _APPEL.finditer(t):
            ligne = t.count("\n", 0, m.start()) + 1
            appels.append((f, ligne, m.group(1), m.group(2), numero(m.group(2)), m.group(3) or ""))

    alertes: list[Alerte] = []
    vus: dict = {}

    def alerter(f, ligne, texte, grave=False, cle=None):
        cle = cle or texte
        if cle in vus:  # une seule fois par problème (la plus grave l'emporte)
            vus[cle].grave |= grave
            return
        nom = str(Path(f).relative_to(racine)) if racine and Path(f).is_relative_to(racine) else Path(f).name
        vus[cle] = Alerte(nom, ligne, texte, grave)
        alertes.append(vus[cle])

    modes = [(a[4], a[3], a[5]) for a in appels if a[2] == "pinMode"]
    sorties_inconnues = any(n is None and mode == "OUTPUT" for n, _, mode in modes)
    sorties = {n for n, _, mode in modes if mode == "OUTPUT" and n is not None} | \
              {arg for n, arg, mode in modes if mode == "OUTPUT"}
    serie = re.search(r"\bSerial\s*\.\s*begin\s*\(", tout)

    for f, ligne, fn, arg, n, mode in appels:
        if c and n is not None and n > c["max"]:
            nom = arg if arg == str(n) else f"{arg} ({n})"
            alerter(f, ligne, f"La broche {nom} n'existe pas sur la {c['nom']} (broches 0 à {c['max']}).")
            continue
        if fn == "digitalWrite" and not sorties_inconnues and n is not None and n not in sorties and arg not in sorties:
            alerter(f, ligne, f"digitalWrite({arg}) sans pinMode({arg}, OUTPUT) : la broche n'est pas configurée en "
                              "sortie et ne fournit presque pas de courant (LED très faible, relais qui ne colle pas).")
        if n is None or not c:
            continue
        if fn == "analogRead":
            if not (n < c["nb_a"] or c["a0"] <= n < c["a0"] + c["nb_a"]):
                alerter(f, ligne, f"analogRead({arg}) : la broche {n} n'est pas une entrée analogique sur la "
                                  f"{c['nom']} (A0 à A{c['nb_a'] - 1}).")
            continue
        if fn in ("analogWrite",) and n not in c["pwm"]:
            alerter(f, ligne, f"analogWrite({arg}) : la broche {nom_broche(n)} n'a pas de PWM sur la {c['nom']} "
                              f"(PWM : {', '.join(map(str, sorted(c['pwm'])))}). Elle sera seulement allumée ou "
                              "éteinte.")
        if n in c["entree_seule"] and fn != "analogRead":
            alerter(f, ligne, f"{fn}({arg}) : A6 et A7 de la {c['nom']} sont uniquement des entrées analogiques "
                              "(analogRead).", grave=fn in ("digitalWrite", "analogWrite") or mode == "OUTPUT",
                    cle=("entree_seule", n))
        if serie and c["serie_usb"] and n in (0, 1) and fn != "analogRead":
            alerter(f, ligne, f"{fn}({arg}) utilise la broche {n}, qui sert à la liaison USB (Serial) : le "
                              "téléversement et le moniteur série peuvent échouer. Préfère une autre broche.",
                    grave=mode == "OUTPUT" or fn in ("digitalWrite", "analogWrite"), cle=("serie", n))

    # deux noms pour la même broche (ex. LED et BUZZER sur 9) : souvent une erreur de copier-coller
    par_broche: dict[int, set[str]] = {}
    for _, _, fn, arg, n, _ in appels:
        if n is not None and re.fullmatch(r"[A-Za-z_]\w*", arg) and arg not in ("LED_BUILTIN",) \
                and not re.fullmatch(r"A\d{1,2}", arg):
            par_broche.setdefault(n, set()).add(arg)
    for n, noms in par_broche.items():
        if len(noms) > 1:
            f, ligne = next((a[0], a[1]) for a in appels if a[4] == n)
            alerter(f, ligne, f"{' et '.join(sorted(noms))} désignent la même broche ({nom_broche(n) if c else n}). "
                              "Si ce sont deux composants différents, l'un des deux est mal numéroté : deux sorties "
                              "reliées ensemble peuvent se court-circuiter.", grave=True)
    return alertes
