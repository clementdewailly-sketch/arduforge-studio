"""Contrôle des broches avant téléversement : repère les erreurs de câblage logiciel les plus courantes.

Analyse volontairement prudente : une broche dont le numéro dépend du programme (boucle, tableau, calcul)
n'est pas jugée, pour ne jamais crier au loup. Rien n'est modifié dans le code.
"""
import re
from dataclasses import dataclass
from pathlib import Path

_PWM_328 = {3, 5, 6, 9, 10, 11}
_INT_MEGA = {2, 3, 18, 19, 20, 21}
_LEONARDO = dict(nom="Leonardo", max=29, a0=18, nb_a=12, pwm={3, 5, 6, 9, 10, 11, 13}, serie=(0, 1),
                 serie_nom="Serial1", entree_seule=(), interruptions={0, 1, 2, 3, 7}, avr=True)
CARTES = {  # premières parties du FQBN -> description des broches
    "arduino:avr:uno": dict(nom="Uno", max=19, a0=14, nb_a=6, pwm=_PWM_328, serie=(0, 1), entree_seule=(),
                            interruptions={2, 3}, avr=True),
    "arduino:avr:nano": dict(nom="Nano", max=21, a0=14, nb_a=8, pwm=_PWM_328, serie=(0, 1), entree_seule=(20, 21),
                             interruptions={2, 3}, avr=True),
    "arduino:avr:pro": dict(nom="Pro Mini", max=21, a0=14, nb_a=8, pwm=_PWM_328, serie=(0, 1),
                            entree_seule=(20, 21), interruptions={2, 3}, avr=True),
    "arduino:avr:mega": dict(nom="Mega", max=69, a0=54, nb_a=16, pwm=set(range(2, 14)) | {44, 45, 46},
                             serie=(0, 1), entree_seule=(), interruptions=_INT_MEGA, avr=True),
    "arduino:avr:megaADK": dict(nom="Mega ADK", max=69, a0=54, nb_a=16, pwm=set(range(2, 14)) | {44, 45, 46},
                                serie=(0, 1), entree_seule=(), interruptions=_INT_MEGA, avr=True),
    "arduino:avr:leonardo": _LEONARDO,
    "arduino:avr:micro": dict(_LEONARDO, nom="Micro"),
}
# ESP32 « classique » (pas les S2, S3, C3, C6…, décrits plus bas : leurs broches sont différentes)
_ADC2_ESP32 = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}
ESP32 = dict(
    nom="ESP32", max=39, existe=set(range(0, 20)) | {21, 22, 23, 25, 26, 27} | set(range(32, 40)),
    adc={32, 33, 34, 35, 36, 37, 38, 39} | _ADC2_ESP32, adc2=_ADC2_ESP32, pwm=None, serie=(1, 3), serie_nom="Serial",
    entree_seule=(), sans_sortie=set(range(34, 40)), flash=set(range(6, 12)), gpio=True,
    noms={"A0": 36, "A3": 39, "A4": 32, "A5": 33, "A6": 34, "A7": 35, "A10": 4, "A11": 0, "A12": 2, "A13": 15,
          "A14": 13, "A15": 12, "A16": 14, "A17": 27, "A18": 25, "A19": 26},
    interruptions=set(range(0, 40)) - set(range(6, 12)),
    demarrage={0: "doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)",
               2: "doit rester à l'état bas ou libre au démarrage (sinon le téléversement peut échouer)",
               5: "est lue au démarrage : un composant qui la force peut perturber le démarrage",
               12: "doit être à l'état bas au démarrage : à l'état haut, la mémoire flash est alimentée en 1,8 V "
                   "et la carte ne démarre plus",
               15: "est lue au démarrage : un composant qui la force peut perturber le démarrage"})
ESP8266 = dict(
    nom="ESP8266", max=17, a0=17, nb_a=1, adc={17}, pwm=set(range(0, 16)), serie=(1, 3), serie_nom="Serial",
    entree_seule=(), flash=set(range(6, 12)), gpio=True, a0_1v=True,
    noms={"A0": 17, "D0": 16, "D1": 5, "D2": 4, "D3": 0, "D4": 2, "D5": 14, "D6": 12, "D7": 13, "D8": 15,
          "D9": 3, "D10": 1},
    interruptions=set(range(0, 16)) - set(range(6, 12)),
    demarrage={0: "(D3) doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)",
               2: "(D4) doit être à l'état haut au démarrage, sinon la carte ne démarre pas",
               15: "(D8) doit être à l'état bas au démarrage, sinon la carte ne démarre pas"})
# ESP32-S3 : GPIO 26 à 32 reliés à la flash (33 à 37 aussi sur les modules à PSRAM octale), USB natif sur 19/20
_ADC2_S3 = set(range(11, 21))
ESP32S3 = dict(
    nom="ESP32-S3", max=48, existe=set(range(0, 22)) | set(range(26, 49)),
    adc=set(range(1, 11)) | _ADC2_S3, adc2=_ADC2_S3, adc1_txt="GPIO 1 à 10", pwm=None, serie=(), entree_seule=(),
    flash=set(range(26, 33)), gpio=True,
    psram={n: "est relié à la PSRAM sur les modules à PSRAM octale (N8R8, N16R8…) : sur ces modules, l'utiliser "
              "fait planter la carte" for n in range(33, 38)},
    usb={19: "D-", 20: "D+"},
    noms={f"A{i}": i + 1 for i in range(20)},
    interruptions=(set(range(0, 22)) | set(range(26, 49))) - set(range(26, 33)),
    demarrage={0: "doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)",
               3: "est lue au démarrage (choix du JTAG) : un composant qui la force peut perturber le démarrage",
               45: "doit être à l'état bas au démarrage : à l'état haut, la mémoire flash est alimentée en 1,8 V "
                   "et la carte ne démarre plus",
               46: "doit être à l'état bas au démarrage, sinon le téléversement peut échouer"})
# ESP32-C3 : GPIO 12 à 17 reliés à la flash, USB natif sur 18/19, ADC2 (GPIO 5) inutilisable avec le Wi-Fi
ESP32C3 = dict(
    nom="ESP32-C3", max=21, existe=set(range(0, 22)),
    adc=set(range(0, 6)), adc2={5}, adc1_txt="GPIO 0 à 4", pwm=None, serie=(), entree_seule=(),
    flash=set(range(12, 18)), gpio=True, usb={18: "D-", 19: "D+"},
    noms={f"A{i}": i for i in range(6)},
    interruptions=set(range(0, 22)) - set(range(12, 18)),
    demarrage={2: "est lue au démarrage : elle doit rester à l'état haut ou libre, sinon la carte peut ne pas "
                  "démarrer",
               8: "doit être à l'état haut au démarrage, sinon le téléversement échoue",
               9: "doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)"})
# ESP32-S2 : comme le S3 pour la flash (26 à 32) et l'USB natif (19/20) ; GPIO 46 en entrée seulement
_ADC2_S2 = set(range(11, 21))
ESP32S2 = dict(
    nom="ESP32-S2", max=46, existe=set(range(0, 22)) | set(range(26, 47)),
    adc=set(range(1, 11)) | _ADC2_S2, adc2=_ADC2_S2, adc1_txt="GPIO 1 à 10", pwm=None, serie=(), entree_seule=(),
    sans_sortie={46}, flash=set(range(26, 33)), gpio=True, usb={19: "D-", 20: "D+"},
    noms={f"A{i}": i + 1 for i in range(20)},
    interruptions=(set(range(0, 22)) | set(range(26, 47))) - set(range(26, 33)),
    demarrage={0: "doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)",
               45: "doit être à l'état bas au démarrage : à l'état haut, la mémoire flash est alimentée en 1,8 V "
                   "et la carte ne démarre plus",
               46: "doit être à l'état bas au démarrage, sinon le téléversement peut échouer"})
# ESP32-C6 : GPIO 24 à 30 reliés à la flash, USB natif sur 12/13, un seul ADC (GPIO 0 à 6, sans souci de Wi-Fi)
ESP32C6 = dict(
    nom="ESP32-C6", max=30, existe=set(range(0, 31)),
    adc=set(range(0, 7)), adc2=set(), pwm=None, serie=(), entree_seule=(),
    flash=set(range(24, 31)), gpio=True, usb={12: "D-", 13: "D+"},
    noms={f"A{i}": i for i in range(7)},
    interruptions=set(range(0, 31)) - set(range(24, 31)),
    demarrage={8: "doit être à l'état haut au démarrage, sinon le téléversement échoue",
               9: "doit être à l'état haut au démarrage (à l'état bas, la carte attend un téléversement)",
               15: "est lue au démarrage (choix du JTAG) : un composant qui la force peut perturber le démarrage"})
_VARIANTES_ESP32 = re.compile(r"s2|s3|c[2-6]|h2|p4", re.I)
# minuteries partagées (AVR) : tone() et la bibliothèque Servo coupent le PWM de certaines broches
_MINUTERIES_328 = dict(tone={3, 11}, servo={9, 10})
for _c in ("arduino:avr:uno", "arduino:avr:nano", "arduino:avr:pro"):
    CARTES[_c]["minuteries"] = _MINUTERIES_328
for _c in ("arduino:avr:mega", "arduino:avr:megaADK"):
    CARTES[_c]["minuteries"] = dict(tone={9, 10}, servo={44, 45, 46})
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
    parties = (fqbn or "").split(":")
    if ":".join(parties[:3]) in CARTES:
        return CARTES[":".join(parties[:3])]
    if parties[:2] == ["esp32", "esp32"] and len(parties) > 2:
        variante = _VARIANTES_ESP32.findall(parties[2])
        if not variante:
            return ESP32
        if {v.lower() for v in variante} == {"s3"}:
            return ESP32S3
        if {v.lower() for v in variante} == {"c3"}:
            return ESP32C3
        if {v.lower() for v in variante} == {"s2"}:
            return ESP32S2
        if {v.lower() for v in variante} == {"c6"}:
            return ESP32C6
        return None  # H2, P4… : pas de jugement
    if parties[:2] == ["esp8266", "esp8266"]:
        return ESP8266
    return None


def nom_carte(fqbn: str, noms: dict | None = None) -> str:
    """Nom lisible d'une carte : celui d'arduino-cli s'il est connu, sinon déduit du FQBN."""
    base = ":".join((fqbn or "").split(":")[:3])
    if noms and (noms.get(fqbn) or noms.get(base)):
        return noms.get(fqbn) or noms[base]
    c = carte(fqbn)
    if c:
        return f"Arduino {c['nom']}" if c.get("avr") or c["nom"] in ("Leonardo", "Micro") else c["nom"]
    parties = base.split(":")
    return parties[2] if len(parties) == 3 and parties[2] else (fqbn or "")


def constantes(tout: str) -> dict[str, set[str]]:
    """Noms de broches : #define LED 13, const int LED = 13, int led = 13 (jamais réaffecté).

    Un nom modifié ailleurs dans le programme reçoit un ensemble vide : sa valeur est inconnue.
    """
    valeurs: dict[str, set[str]] = {}
    for m in _DEFINE.finditer(tout):
        valeurs.setdefault(m.group(1), set()).add(m.group(2))
    for m in _DECL.finditer(tout):
        valeurs.setdefault(m.group(1), set()).add(m.group(2))
    for nom in list(valeurs):
        if len(re.findall(rf"\b{nom}\s*(?:=(?!=)|\+\+|--|[-+*/|&]=)", tout)) > 1 or \
                re.search(rf"(?:\+\+|--)\s*{nom}\b", tout):
            valeurs[nom] = set()
    return valeurs


def resoudre(expr: str, valeurs: dict, c: dict | None, prof: int = 0) -> int | None:
    """Numéro de broche d'une expression (13, A0, D5, LED_BUILTIN, nom constant) ; None si inconnu."""
    expr = expr.strip()
    if expr.isdigit():
        return int(expr)
    if c and expr in c.get("noms", {}):
        return c["noms"][expr]
    if c and "a0" in c and re.fullmatch(r"A\d{1,2}", expr) and int(expr[1:]) < c["nb_a"]:
        return c["a0"] + int(expr[1:])
    if c and c.get("avr") and expr == "LED_BUILTIN":
        return 13
    v = valeurs.get(expr)
    if v and len(v) == 1 and prof < 4:
        return resoudre(next(iter(v)), valeurs, c, prof + 1)
    return None


def analyser(fichiers: dict[str, str], fqbn: str = "", racine: Path | None = None) -> list[Alerte]:
    c = carte(fqbn)
    textes = {f: _sans_commentaires(t) for f, t in fichiers.items() if Path(f).suffix in (".ino", ".h", ".hpp", ".cpp", ".c")}
    tout = "\n".join(textes.values())

    valeurs = constantes(tout)

    def numero(expr: str) -> int | None:
        return resoudre(expr, valeurs, c)

    def nom_broche(n: int) -> str:
        if c and c.get("gpio"):
            return f"GPIO {n}"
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
    serie = c and re.search(rf"\b{c.get('serie_nom', 'Serial')}\s*\.\s*begin\s*\(", tout)
    wifi = re.search(r"\b(?:WiFi\s*\.\s*(?:begin|softAP|mode)|esp_now_init|esp_wifi_start)\s*\(", tout)

    for f, ligne, fn, arg, n, mode in appels:
        if c and n is not None and (n > c["max"] or ("existe" in c and n not in c["existe"])):
            nom = arg if arg == str(n) else f"{arg} ({n})"
            if c.get("gpio"):
                alerter(f, ligne, f"Le GPIO {nom} n'existe pas sur l'{c['nom']}.")
            else:
                alerter(f, ligne, f"La broche {nom} n'existe pas sur la {c['nom']} (broches 0 à {c['max']}).")
            continue
        if fn == "digitalWrite" and not sorties_inconnues and n is not None and n not in sorties and arg not in sorties:
            alerter(f, ligne, f"digitalWrite({arg}) sans pinMode({arg}, OUTPUT) : la broche n'est pas configurée en "
                              "sortie et ne fournit presque pas de courant (LED très faible, relais qui ne colle pas).")
        if n is None or not c:
            continue
        sortie = fn in ("digitalWrite", "analogWrite", "tone") or mode == "OUTPUT"
        if n in c.get("flash", ()):
            alerter(f, ligne, f"{fn}({arg}) : le {nom_broche(n)} est relié à la mémoire flash de l'{c['nom']}. "
                              "L'utiliser fait planter la carte (redémarrages en boucle). Choisis une autre broche.",
                    grave=True, cle=("flash", n))
            continue
        if n in c.get("psram", {}) and fn != "analogRead":
            alerter(f, ligne, f"{fn}({arg}) : le {nom_broche(n)} {c['psram'][n]}. Vérifie la référence de ton module "
                              "ou choisis une autre broche.", cle=("psram", n))
        if n in c.get("usb", {}):
            alerter(f, ligne, f"{fn}({arg}) : le {nom_broche(n)} est la ligne USB {c['usb'][n]} de l'{c['nom']}. "
                              "L'utiliser coupe le port USB intégré : le moniteur série et le téléversement par ce "
                              "port ne marchent plus (il faudra appuyer sur BOOT en branchant la carte). Choisis une "
                              "autre broche.", grave=True, cle=("usb", n))
        if n in c.get("sans_sortie", ()) and (sortie or mode == "INPUT_PULLUP"):
            if mode == "INPUT_PULLUP":
                alerter(f, ligne, f"pinMode({arg}, INPUT_PULLUP) : le {nom_broche(n)} n'a pas de résistance de "
                                  "tirage interne. Ajoute une résistance externe (10 kΩ vers 3,3 V), sinon la "
                                  "lecture flotte au hasard.", cle=("pullup", n))
            else:
                alerter(f, ligne, f"{fn}({arg}) : sur l'{c['nom']}, le {nom_broche(n)} est uniquement une entrée. "
                                  "Il ne peut rien commander : choisis une autre broche pour cette sortie.",
                        cle=("sans_sortie", n))
        if n in c.get("demarrage", {}) and fn != "analogRead":
            alerter(f, ligne, f"{fn}({arg}) : le {nom_broche(n)} {c['demarrage'][n]}. Vérifie que ton montage ne "
                              "force pas cette broche au mauvais niveau, ou choisis-en une autre.", cle=("demarrage", n))
        if fn == "analogRead":
            if "adc" in c:
                if n not in c["adc"]:
                    alerter(f, ligne, f"analogRead({arg}) : le {nom_broche(n)} n'est pas une entrée analogique sur "
                                      f"l'{c['nom']}" + (" (seulement A0)." if c.get("a0_1v") else "."))
                elif wifi and n in c.get("adc2", ()):
                    alerter(f, ligne, f"analogRead({arg}) : le {nom_broche(n)} fait partie de l'ADC2, qui ne "
                                      "fonctionne plus quand le Wi-Fi est actif. Utilise plutôt les "
                                      f"{c.get('adc1_txt', 'GPIO 32 à 39')} (ADC1).", cle=("adc2", n))
                elif c.get("a0_1v"):
                    alerter(f, ligne, "analogRead(A0) : sur un module ESP8266 nu (ESP-12), A0 accepte 1 V au "
                                      "maximum ; sur une NodeMCU ou une Wemos D1 mini, 3,3 V au maximum. Ne la "
                                      "relie jamais au 5 V : utilise un pont diviseur.", cle="a0_1v")
            elif not (n < c["nb_a"] or c["a0"] <= n < c["a0"] + c["nb_a"]):
                alerter(f, ligne, f"analogRead({arg}) : la broche {n} n'est pas une entrée analogique sur la "
                                  f"{c['nom']} (A0 à A{c['nb_a'] - 1}).")
            continue
        if fn in ("analogWrite",) and c["pwm"] is not None and n not in c["pwm"]:
            if c.get("gpio"):
                alerter(f, ligne, f"analogWrite({arg}) : le {nom_broche(n)} n'a pas de PWM sur l'{c['nom']}. "
                                  "Il sera seulement allumé ou éteint.")
            else:
                alerter(f, ligne, f"analogWrite({arg}) : la broche {nom_broche(n)} n'a pas de PWM sur la {c['nom']} "
                                  f"(PWM : {', '.join(map(str, sorted(c['pwm'])))}). Elle sera seulement allumée ou "
                                  "éteinte.")
        if n in c["entree_seule"] and fn != "analogRead":
            alerter(f, ligne, f"{fn}({arg}) : A6 et A7 de la {c['nom']} sont uniquement des entrées analogiques "
                              "(analogRead).", grave=fn in ("digitalWrite", "analogWrite") or mode == "OUTPUT",
                    cle=("entree_seule", n))
        if serie and n in c["serie"]:
            if c.get("serie_nom", "Serial") == "Serial":
                lien = "qui sert à la liaison USB (Serial) : le téléversement et le moniteur série peuvent échouer"
            else:
                lien = f"qui sert à {c['serie_nom']} (RX/TX) : la liaison série avec ton module sera perturbée"
            alerter(f, ligne, f"{fn}({arg}) utilise la broche {n}, {lien}. Préfère une autre broche.",
                    grave=mode == "OUTPUT" or fn in ("digitalWrite", "analogWrite"), cle=("serie", n))

    # deux noms pour la même broche (ex. LED et BUZZER sur 9) : souvent une erreur de copier-coller
    par_broche: dict[int, set[str]] = {}
    for _, _, fn, arg, n, _ in appels:
        if n is not None and re.fullmatch(r"[A-Za-z_]\w*", arg) and arg not in ("LED_BUILTIN",) \
                and not re.fullmatch(r"A\d{1,2}", arg) and not (c and arg in c.get("noms", {})):
            par_broche.setdefault(n, set()).add(arg)
    for n, noms in par_broche.items():
        if len(noms) > 1:
            f, ligne = next((a[0], a[1]) for a in appels if a[4] == n)
            alerter(f, ligne, f"{' et '.join(sorted(noms))} désignent la même broche ({nom_broche(n) if c else n}). "
                              "Si ce sont deux composants différents, l'un des deux est mal numéroté : deux sorties "
                              "reliées ensemble peuvent se court-circuiter.", grave=True)

    _minuteries(c, tout, appels, alerter)
    _interruptions(textes, c, numero, alerter)
    _usure_memoire(textes, c, alerter)
    _reference_analogique(textes, c, alerter)
    return alertes


# ---------------------------------------------------------------------------- référence analogique (AREF)
_REF = re.compile(r"\banalogReference\s*\(\s*([A-Za-z_]\w*)\s*\)")
_SETUP = re.compile(r"\bvoid\s+setup\s*\(\s*(?:void)?\s*\)\s*\{")
_REFS_AVR = {"Uno": {"DEFAULT", "INTERNAL", "EXTERNAL"}, "Mega": {"DEFAULT", "INTERNAL1V1", "INTERNAL2V56", "EXTERNAL"}}


def _reference_analogique(textes: dict[str, str], c, alerter):
    """analogReference() : EXTERNAL choisie trop tard ou mélangée avec une autre référence = court-circuit interne.

    Avec une tension sur AREF, la référence par défaut relie AREF au 5V à l'intérieur de la puce : le premier
    analogRead() fait avant analogReference(EXTERNAL) peut la détruire.
    """
    refs = []  # (fichier, texte, position, constante)
    for f, t in textes.items():
        refs += [(f, t, m.start(), m.group(1)) for m in _REF.finditer(t)]
    if not refs:
        return

    def ligne(t, pos):
        return t.count("\n", 0, pos) + 1

    if c and c.get("gpio"):
        f, t, pos, _ = refs[0]
        alerter(f, ligne(t, pos), f"analogReference() n'existe pas sur l'{c['nom']} : la compilation échouera. "
                                  "Sur ESP32, règle la plage de mesure avec analogSetAttenuation() ; ne dépasse "
                                  "jamais 3,3 V sur une entrée analogique.", cle="ref_esp")
        return
    if c and c.get("avr"):
        valides = _REFS_AVR["Mega" if c["nom"].startswith("Mega") else "Uno"]
        for f, t, pos, nom in refs:
            if nom not in valides and re.fullmatch(r"DEFAULT|EXTERNAL|INTERNAL\w*", nom):
                alerter(f, ligne(t, pos), f"analogReference({nom}) n'existe pas sur la {c['nom']} "
                                          f"(possibles : {', '.join(sorted(valides))}). La compilation échouera.",
                        cle=("ref_nom", nom))
    externes = [r for r in refs if r[3] == "EXTERNAL"]
    if not externes:
        return
    f, t, pos, _ = externes[0]
    autres = sorted({r[3] for r in refs if r[3] != "EXTERNAL"})
    if autres:
        fa, ta, pa, _ = next(r for r in refs if r[3] != "EXTERNAL")
        alerter(fa, ligne(ta, pa), f"analogReference({autres[0]}) alors que le code choisit aussi EXTERNAL : si une "
                                   "tension arrive sur la broche AREF, toute autre référence la relie au 5V (ou à "
                                   "la référence interne) à l'intérieur de la puce. C'est un court-circuit qui peut "
                                   "détruire le convertisseur analogique. Garde EXTERNAL tout le temps, ou débranche "
                                   "AREF.", grave=True, cle="ref_melange")
        return
    # EXTERNAL doit être choisie avant le premier analogRead() (ordre d'exécution : setup() puis loop())
    lire = re.compile(r"\banalogRead\s*\(")

    def corps_de(motif):
        for fc, tc in textes.items():
            if (m := motif.search(tc)):
                return fc, tc, m.end() - 1, _fin_bloc(tc, m.end() - 1)
        return None

    def ref_dans(bloc):
        return bloc and next((r[2] for r in externes if r[0] == bloc[0] and bloc[2] <= r[2] < bloc[3]), None)

    setup, loop = corps_de(_SETUP), corps_de(_LOOP)
    tot, lecture = None, None
    if (ref := ref_dans(setup)) is not None:  # lecture dans setup() avant le choix d'EXTERNAL
        lecture, bloc = lire.search(setup[1], setup[2], ref), setup
    elif (ref := ref_dans(loop)) is not None:  # EXTERNAL choisie seulement dans loop() : setup() a pu lire avant
        lecture, bloc = (lire.search(setup[1], setup[2], setup[3]), setup) if setup else (None, None)
        if not lecture:
            lecture, bloc = lire.search(loop[1], loop[2], ref), loop
    if lecture:  # sinon : EXTERNAL choisie dans une autre fonction, l'ordre n'est pas jugé
        tot = (bloc[0], bloc[1], lecture.start())
    if tot:
        alerter(tot[0], ligne(tot[1], tot[2]),
                "analogRead() est appelé avant analogReference(EXTERNAL) : jusque-là, la broche AREF est reliée au "
                "5V à l'intérieur de la puce. Si une tension arrive déjà sur AREF, c'est un court-circuit qui peut "
                "détruire le convertisseur analogique. Appelle analogReference(EXTERNAL) en tout premier dans "
                "setup().", grave=True, cle="ref_tard")
    else:
        alerter(f, ligne(t, pos), "analogReference(EXTERNAL) : la tension sur AREF doit rester entre 0 V et la "
                                  "tension de la carte (5 V sur Uno, 3,3 V sur Pro Mini 3,3 V), et ne jamais dépasser "
                                  "celle des entrées mesurées. Une résistance de 5 kΩ en série avec AREF protège la "
                                  "puce en cas d'erreur de référence.", cle="ref_rappel")


# ---------------------------------------------------------------------------- usure de l'EEPROM / de la flash
_LOOP = re.compile(r"\bvoid\s+loop\s*\(\s*(?:void)?\s*\)\s*\{")
_ECRITURES = re.compile(r"\bEEPROM\s*\.\s*(write|update|put|commit)\s*\(|"
                        r"\b([A-Za-z_]\w*)\s*\.\s*(put(?:U?Char|U?Short|U?Int|U?Long(?:64)?|Float|Double|Bool|String"
                        r"|Bytes))\s*\(")
_CONDITION = re.compile(r"\b(?:if|else|while|switch|case|default)\b|\?")


def _sans_condition(corps: str, pos: int) -> bool:
    """Vrai si l'instruction en `pos` s'exécute à chaque tour (aucun if, else, while, switch au-dessus d'elle)."""
    debut = max(corps.rfind(";", 0, pos), corps.rfind("{", 0, pos), corps.rfind("}", 0, pos))
    if _CONDITION.search(corps[debut + 1:pos]):  # if (…) EEPROM.write(…); sans accolades
        return False
    pile = []  # accolades ouvertes au-dessus de pos
    for i in range(1, pos):  # corps[0] est l'accolade de loop()
        if corps[i] == "{":
            pile.append(i)
        elif corps[i] == "}" and pile:
            pile.pop()
    for i in pile:
        avant = max(corps.rfind(";", 0, i), corps.rfind("{", 0, i), corps.rfind("}", 0, i))
        if _CONDITION.search(corps[avant + 1:i]):
            return False
    return True


_FONCTION = re.compile(r"\b[A-Za-z_][\w:<>]*[\s*&]+([A-Za-z_]\w*)\s*\([^;{}()]*\)\s*(?:const\s*)?\{")
_PAS_FONCTIONS = {"if", "for", "while", "switch", "catch", "return", "loop", "setup", "else", "do"}


def _usure_memoire(textes: dict[str, str], c, alerter):
    """Écriture en EEPROM ou en flash à chaque tour de loop() : la mémoire s'use pour toujours.

    Les écritures faites dans une fonction appelée sans condition depuis loop() sont aussi repérées (un niveau).
    """
    tout = "\n".join(textes.values())
    # ESP : EEPROM émulée en RAM, écrite en flash par commit() (carte inconnue : d'après le code)
    esp = bool(c.get("gpio")) if c else bool(re.search(r"\bEEPROM\s*\.\s*(?:commit|begin\s*\(\s*\w)", tout))
    prefs = set(re.findall(r"\bPreferences\s+([A-Za-z_]\w*)\s*;", tout))
    fonctions = {}  # nom -> (fichier, texte, position de l'accolade, corps)
    for f, t in textes.items():
        for m in _FONCTION.finditer(t):
            if m.group(1) not in _PAS_FONCTIONS and m.group(1) not in fonctions:
                debut = m.end() - 1
                fonctions[m.group(1)] = (f, t, debut, t[debut:_fin_bloc(t, debut)])

    def examiner(f, t, debut, corps, appel=""):
        for e in _ECRITURES.finditer(corps):
            fn = e.group(1)
            if e.group(2) and e.group(2) not in prefs:
                continue  # .putInt(…) d'un autre objet que Preferences
            if not _sans_condition(corps, e.start()):
                continue
            ligne = t.count("\n", 0, debut + e.start()) + 1
            ou = appel or "à chaque tour de loop()"
            if fn == "write" and not esp:
                alerter(f, ligne, f"EEPROM.write() {ou} : chaque case de l'EEPROM supporte environ "
                                  "100 000 écritures, et write() la réécrit même si la valeur n'a pas changé. Elle "
                                  "peut être usée pour toujours en quelques minutes. Écris seulement quand c'est "
                                  "utile (dans un if), et préfère EEPROM.update() ou EEPROM.put(), qui n'écrivent "
                                  "que les octets modifiés.", grave=True, cle=("usure", f, ligne))
            elif fn in ("update", "put") and not esp:
                alerter(f, ligne, f"EEPROM.{fn}() {ou} : chaque fois que la valeur change (mesure, "
                                  "compteur…), une case de l'EEPROM s'use (environ 100 000 écritures). Enregistre "
                                  "seulement de temps en temps ou quand c'est nécessaire (dans un if).",
                        cle=("usure", f, ligne))
            elif fn == "commit" or e.group(3):
                quoi = "EEPROM.commit()" if fn == "commit" else f"{e.group(2)}.{e.group(3)}()"
                alerter(f, ligne, f"{quoi} {ou} : chaque enregistrement qui change la valeur "
                                  "efface et réécrit la mémoire flash, qui ne supporte qu'environ 10 000 à 100 000 "
                                  "effacements. Enregistre seulement quand c'est nécessaire (dans un if), par exemple "
                                  "quand la valeur a changé et au plus toutes les quelques minutes.",
                        cle=("usure", f, ligne))

    for f, t in textes.items():
        m = _LOOP.search(t)
        if not m:
            continue
        debut = m.end() - 1
        corps = t[debut:_fin_bloc(t, debut)]
        examiner(f, t, debut, corps)
        vues = set()
        for a in re.finditer(r"(?<![\w.>:])([A-Za-z_]\w*)\s*\(", corps):
            nom = a.group(1)
            if nom not in fonctions or nom in vues or not _sans_condition(corps, a.start()):
                continue
            vues.add(nom)
            ligne_appel = t.count("\n", 0, debut + a.start()) + 1
            fa, ta, da, ca = fonctions[nom]
            lieu = f"ligne {ligne_appel}" + ("" if fa == f else f" de {Path(f).name}")
            examiner(fa, ta, da, ca, f"dans {nom}(), appelée à chaque tour de loop() ({lieu})")


def _minuteries(c, tout: str, appels: list, alerter):
    """tone() et Servo utilisent une minuterie de la carte : le PWM de certaines broches s'arrête."""
    m = c and c.get("minuteries")
    if not m:
        return
    avec_tone = any(a[2] == "tone" for a in appels)
    avec_servo = re.search(r"\bServo\s+[A-Za-z_]\w*\s*(?:\[[^\]]*\]\s*)?[;,=]", tout)  # objet Servo déclaré
    for f, ligne, fn, arg, n, _ in appels:
        if fn != "analogWrite" or n is None:
            continue
        if avec_tone and n in m["tone"]:
            alerter(f, ligne, f"analogWrite({arg}) : sur la {c['nom']}, tone() utilise la même minuterie que les "
                              f"broches {' et '.join(map(str, sorted(m['tone'])))}. Pendant un son, leur PWM s'arrête "
                              "(LED ou moteur à pleine puissance ou éteint). Choisis une autre broche PWM.",
                    cle=("tone_pwm", n))
        if avec_servo and n in m["servo"]:
            alerter(f, ligne, f"analogWrite({arg}) : sur la {c['nom']}, la bibliothèque Servo coupe le PWM des "
                              f"broches {', '.join(map(str, sorted(m['servo'])))}, même sans servo branché dessus. "
                              "Choisis une autre broche PWM pour ce composant.", cle=("servo_pwm", n))


# ---------------------------------------------------------------------------- interruptions
_ATTACH = re.compile(r"\battachInterrupt\s*\(\s*((?:[^(),]|\([^()]*\))+?)\s*,\s*&?\s*([A-Za-z_]\w*)\s*,")
_TYPES_VAR = r"(?:bool|boolean|char|byte|int|long|short|float|double|unsigned|signed|size_t|u?int\d+_t|String)"


def _la(c: dict) -> str:
    return f"l'{c['nom']}" if c.get("gpio") else f"la {c['nom']}"


def _fin_bloc(t: str, i: int) -> int:
    """Position juste après l'accolade qui ferme celle en t[i]."""
    prof = 0
    for j in range(i, len(t)):
        if t[j] == "{":
            prof += 1
        elif t[j] == "}":
            prof -= 1
            if prof == 0:
                return j + 1
    return len(t)


def _niveau_zero(t: str) -> str:
    """Le texte hors des accolades (déclarations globales), le reste remplacé par des espaces."""
    out, prof = [], 0
    for ch in t:
        if ch == "}":
            prof -= 1
        out.append(ch if prof <= 0 or ch == "\n" else " ")
        if ch == "{":
            prof += 1
    return "".join(out)


def _interruptions(textes: dict[str, str], c, numero, alerter):
    """Fonctions d'interruption : delay ou Serial qui bloquent, variables partagées sans volatile, mauvaise broche."""
    attaches = []  # (fichier, ligne, broche, fonction)
    for f, t in textes.items():
        for m in _ATTACH.finditer(t):
            attaches.append((f, t.count("\n", 0, m.start()) + 1, m.group(1).strip(), m.group(2)))
    if not attaches:
        return
    globales = {f: _niveau_zero(t) for f, t in textes.items()}

    for f, ligne, broche, fonction in attaches:
        m = re.fullmatch(r"digitalPinToInterrupt\s*\(\s*(.+?)\s*\)", broche)
        if c and m:
            n = numero(m.group(1))
            if n is not None and n not in c["interruptions"]:
                liste = ", ".join(map(str, sorted(c["interruptions"]))) if len(c["interruptions"]) < 10 else ""
                alerter(f, ligne, f"attachInterrupt : la broche {m.group(1)} n'a pas d'interruption sur "
                                  f"{_la(c)}" + (f" (broches possibles : {liste})." if liste else ".")
                                  + " La fonction ne sera jamais appelée.", cle=("int_broche", n))
        elif c and c.get("avr") and broche.isdigit():
            ex = sorted(c["interruptions"])[int(broche)] if int(broche) < len(c["interruptions"]) else None
            alerter(f, ligne, f"attachInterrupt({broche}, …) : {broche} est un numéro d'interruption, pas une broche"
                              + (f" (ici la broche {ex})" if ex is not None and c["nom"] in ("Uno", "Nano", "Pro Mini")
                                 else "") + ". Écris plutôt attachInterrupt(digitalPinToInterrupt(broche), …) "
                              "pour éviter de te tromper de broche.", cle=("int_numero", broche))

        # corps de la fonction d'interruption
        for fc, t in textes.items():
            d = re.search(rf"\bvoid\s+(?:IRAM_ATTR\s+|ICACHE_RAM_ATTR\s+)?{fonction}\s*\(\s*(?:void)?\s*\)\s*"
                          rf"(?:IRAM_ATTR\s*)?\{{", t)
            if not d:
                continue
            debut = d.end() - 1
            corps = t[debut:_fin_bloc(t, debut)]
            lc = t.count("\n", 0, d.start()) + 1

            def ligne_de(pos):
                return t.count("\n", 0, debut + pos) + 1

            if (b := re.search(r"\bdelay\s*\(", corps)):
                alerter(fc, ligne_de(b.start()), f"delay() dans la fonction d'interruption {fonction} : le temps ne "
                                                 "s'écoule pas pendant une interruption, la carte se bloque ou "
                                                 "redémarre. Note l'événement dans une variable volatile et "
                                                 "traite-le dans loop().", cle=("isr_delay", fonction))
            if (b := re.search(r"\bwhile\s*\([^)]*\b(?:millis|micros)\s*\(", corps)):
                alerter(fc, ligne_de(b.start()), f"Attente sur millis()/micros() dans {fonction} : pendant une "
                                                 "interruption, millis() n'avance pas. La boucle ne se termine "
                                                 "jamais.", cle=("isr_millis", fonction))
            if (b := re.search(r"\bSerial\d?\s*\.\s*(?:print|println|printf|write|flush)\s*\(", corps)):
                alerter(fc, ligne_de(b.start()), f"Serial dans la fonction d'interruption {fonction} : si le tampon "
                                                 "d'envoi est plein, la carte se bloque. Note la valeur dans une "
                                                 "variable volatile et affiche-la dans loop().",
                        cle=("isr_serial", fonction))
            if c and c["nom"].startswith("ESP32") and "IRAM_ATTR" not in t[d.start():debut + 1]:
                alerter(fc, lc, f"Sur {c['nom']}, écris void IRAM_ATTR {fonction}() : sans IRAM_ATTR, la carte peut "
                                "planter (« Guru Meditation ») si l'interruption arrive pendant une écriture en "
                                "mémoire flash.", cle=("isr_iram", fonction))

            # variables globales modifiées dans l'interruption et lues ailleurs : volatile obligatoire
            modifiees = set(re.findall(r"(?<![.\w>])([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)?(?:=(?!=)|\+\+|--|[-+*/|&^]=)",
                                       corps)) | set(re.findall(r"(?:\+\+|--)\s*([A-Za-z_]\w*)", corps))
            for nom in sorted(modifiees):
                if re.search(rf"\b{_TYPES_VAR}\s+[*]?{nom}\b", corps):
                    continue  # variable locale
                for fg, g in globales.items():
                    decl = re.search(rf"(?:^|[;}}])\s*([^;{{}}()#]*\b{_TYPES_VAR}\b[^;{{}}()#=]*?)\b{nom}\s*"
                                     rf"(?:\[[^\]]*\]\s*)?(?:=[^;]*)?;", g, re.M)
                    if not decl:
                        continue
                    if "volatile" not in decl.group(1) and "const" not in decl.group(1).split():
                        ailleurs = "\n".join(textes.values()).replace(corps, "", 1)
                        if len(re.findall(rf"\b{nom}\b", ailleurs)) > 1:  # déclaration + au moins un usage
                            alerter(fg, g.count("\n", 0, decl.start(1)) + 1,
                                    f"{nom} est modifiée dans l'interruption {fonction} et lue ailleurs : déclare-la "
                                    f"volatile (ex. volatile {decl.group(1).split()[-1]} {nom}), sinon loop() peut "
                                    "ne jamais voir le changement.", cle=("volatile", nom))
                    break
