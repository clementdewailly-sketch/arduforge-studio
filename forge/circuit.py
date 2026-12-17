"""Circuit du projet : composants importés, liaisons avec la carte (lues dans le code ou choisies à la main)
et contrôles avant de brancher (tensions, niveaux logiques, conflits, adresses I2C, consommation).

Le circuit est rangé dans circuit.json, à côté du code. Rien n'est jamais modifié dans le code.
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import broches
from .composants import BUS, PAR_ID, ROLES, SIGNAUX, VERS_CARTE, VERS_COMPOSANT, valider_fiche

FICHIER = "circuit.json"
RAILS = {"5V": 5.0, "3V3": 3.3, "EXT+": None}
MASSES = ("GND", "EXT-")
LIB_RAILS = {"5V": "5V", "3V3": "3,3 V", "GND": "GND", "EXT+": "Alim externe +", "EXT-": "Alim externe −"}
BUDGET_5V = 450   # mA disponibles sur le 5V quand la carte est sur USB (500 mA moins la carte elle-même)
SORTIES_COMPOSANT = {"entree", "analogique", "miso", "tx"}  # broches où seul le composant impose la tension

# Bus par défaut de chaque carte (numéros de broche) : (SDA, SCL), (MOSI, MISO, SCK)
_BUS = {
    "Uno": ((18, 19), (11, 12, 13)), "Nano": ((18, 19), (11, 12, 13)), "Pro Mini": ((18, 19), (11, 12, 13)),
    "Mega": ((20, 21), (51, 50, 52)), "Mega ADK": ((20, 21), (51, 50, 52)),
    "Leonardo": ((2, 3), (16, 14, 15)), "Micro": ((2, 3), (16, 14, 15)),
    "ESP32": ((21, 22), (23, 19, 18)), "ESP8266": ((4, 5), (13, 12, 14)),
    "ESP32-S3": ((8, 9), (11, 13, 12)), "ESP32-C3": ((8, 9), (6, 5, 4)),
    "ESP32-S2": ((8, 9), (35, 37, 36)), "ESP32-C6": ((23, 22), (19, 20, 21)),
}
_RAIL_3V3_MAX = {"Uno": 50, "Nano": 50, "Mega": 50, "Mega ADK": 50, "Leonardo": 50, "Micro": 50}
# Courant qu'une broche peut fournir (mA) : conseillé, maximum absolu, total de toutes les broches (None = pas de
# limite simple à contrôler). Fiches techniques ATmega328P / 2560 / 32U4, ESP32, ESP8266.
_AVR_COURANT = (20, 40, 200)
_ESP_COURANT = (20, 40, None)
COURANT_BROCHES = {
    "Uno": _AVR_COURANT, "Nano": _AVR_COURANT, "Pro Mini": _AVR_COURANT, "Mega": _AVR_COURANT,
    "Mega ADK": _AVR_COURANT, "Leonardo": _AVR_COURANT, "Micro": _AVR_COURANT,
    "ESP32": _ESP_COURANT, "ESP32-S2": _ESP_COURANT, "ESP32-S3": _ESP_COURANT, "ESP32-C3": _ESP_COURANT,
    "ESP32-C6": _ESP_COURANT, "ESP8266": (12, 12, None),
}
# Groupes de broches de la puce dont la somme des courants fournis (IOH) est limitée (fiches techniques
# ATmega328P et ATmega2560, notes des caractéristiques DC) : [(broches, mA max, ports)].
_GROUPES_328P = [(set(range(14, 20)) | set(range(0, 5)), 150, "C0–C5 et D0–D4"),
                 (set(range(5, 14)), 150, "B0–B5 et D5–D7")]
_GROUPES_2560 = [({14, 15, 39} | set(range(22, 30)), 200, "J, A et G2"),
                 (set(range(30, 38)) | {18, 19, 20, 21, 38, 40, 41} | set(range(42, 50)), 200, "C, D, L, G0 et G1"),
                 ({6, 7, 8, 9, 10, 11, 12, 13, 16, 17, 50, 51, 52, 53}, 200, "B, H, G3 et G4"),
                 ({0, 1, 2, 3, 4, 5}, 100, "E et G5"),
                 (set(range(54, 70)), 100, "F et K")]
# ATmega32U4 (Leonardo, Micro) : 100 mA par groupe (fiche technique 7766, § 29.2, note 4). Broches Arduino :
# PC6 = 5, PC7 = 13 ; port D = 0–4, 6, 12 (A6 = 24, A7 = 25, A11 = 29) ; port B = 8–11, 14–17 (A8–A10 = 26–28)
# et PE6 = 7 ; port F = A0–A5 (18–23).
_GROUPES_32U4 = [({5, 13}, 100, "C6 et C7"),
                 ({0, 1, 2, 3, 4, 6, 12, 24, 25, 29}, 100, "D0–D7"),
                 ({7, 8, 9, 10, 11, 14, 15, 16, 17, 26, 27, 28}, 100, "B0–B7 et E6"),
                 (set(range(18, 24)), 100, "F0, F1 et F4–F7")]
GROUPES_BROCHES = {"Uno": _GROUPES_328P, "Nano": _GROUPES_328P, "Pro Mini": _GROUPES_328P,
                   "Mega": _GROUPES_2560, "Mega ADK": _GROUPES_2560,
                   "Leonardo": _GROUPES_32U4, "Micro": _GROUPES_32U4}
TENSION_EXT = (1.0, 60.0)  # tensions acceptées pour l'alimentation externe (V)

# Alimentation de la carte elle-même. Tensions : (conseillé min, conseillé max, maximum) en V.
# Cartes Arduino : « Input voltage recommended 7-12 V, limits 6-20 V » ; Pro Mini : RAW 5–12 V (3,35–12 V en
# 3,3 V) ; cartes de développement ESP : 5 V sur VIN (le régulateur 3,3 V et la puce USB sont sur cette ligne).
ALIM_CARTE = {"usb": "Port USB", "vin": "Jack ou Vin", "5v": "Broche 5V (5 V déjà régulés)",
              "ext": "Alim externe du circuit, sur Vin"}
_VIN_AVR = (7.0, 12.0, 20.0)
_VIN_ESP = (4.75, 5.25, 6.0)
VIN_CARTES = {"Uno": _VIN_AVR, "Mega": _VIN_AVR, "Mega ADK": _VIN_AVR, "Leonardo": _VIN_AVR, "Nano": _VIN_AVR,
              "Micro": _VIN_AVR, "Pro Mini": (5.0, 12.0, 12.0), "ESP32": _VIN_ESP, "ESP32-S2": _VIN_ESP,
              "ESP32-S3": _VIN_ESP, "ESP32-C3": _VIN_ESP, "ESP32-C6": _VIN_ESP, "ESP8266": _VIN_ESP}
_NOM_VIN = {"Uno": "jack ou Vin", "Mega": "jack ou Vin", "Mega ADK": "jack ou Vin", "Leonardo": "jack ou Vin",
            "Pro Mini": "RAW"}
# Charges à bobine (moteur, pompe, relais…) : une diode de roue libre protège le transistor qui les commande.
_BOBINE = ["MOTEUR", "MOTOR", "POMPE", "PUMP", "RELAIS", "RELAY", "VANNE", "VALVE", "SOLENO", "ELECTRO", "VENTIL",
           "FAN", "BOBINE", "COIL"]


# ==========================================================================
# La carte vue par le circuit
# ==========================================================================
def carte_circuit(fqbn: str) -> dict:
    c = broches.carte(fqbn)
    if not c:
        return {"c": None, "nom": "", "logique": None, "i2c": None, "spi": None, "pins": list(range(0, 40))}
    logique = 3.3 if c.get("gpio") or "8mhz" in (fqbn or "").lower() else 5.0
    i2c, spi = _BUS.get(c["nom"], (None, None))
    if c.get("existe"):
        pins = sorted(c["existe"])
    elif c.get("noms") and c.get("gpio"):
        pins = sorted(set(c["noms"].values()))
    else:
        pins = list(range(0, c["max"] + 1))
    return {"c": c, "nom": c["nom"], "logique": logique, "i2c": i2c, "spi": spi, "pins": pins}


def libelle(n, cc: dict) -> str:
    """Nom d'une broche tel qu'il est écrit sur la carte."""
    if isinstance(n, str):
        return LIB_RAILS.get(n, n)
    c = cc["c"]
    if not c:
        return f"Broche {n}"
    if c.get("gpio"):
        d = next((k for k, v in (c.get("noms") or {}).items() if v == n and k.startswith("D")), None)
        return f"{d} (GPIO {n})" if d else f"GPIO {n}"
    if c["a0"] <= n < c["a0"] + c["nb_a"]:
        return f"A{n - c['a0']}"
    return f"D{n}"


def peut_pwm(n: int, cc) -> bool:
    c = cc["c"]
    return True if not c or c.get("pwm") is None else n in c["pwm"]


def peut_analogique(n: int, cc) -> bool:
    c = cc["c"]
    if not c:
        return True
    if "adc" in c:
        return n in c["adc"]
    return c["a0"] <= n < c["a0"] + c["nb_a"]


# ==========================================================================
# Fichier circuit.json
# ==========================================================================
def charger(dossier) -> dict:
    try:
        d = json.loads((Path(dossier) / FICHIER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "composants": []}
    comps = []
    for x in d.get("composants", []) if isinstance(d, dict) else []:
        if not isinstance(x, dict) or not isinstance(x.get("uid"), str):
            continue
        if x.get("fiche"):  # fiche générée : on la repasse au filtre à chaque chargement
            try:
                x["fiche"] = valider_fiche(x["fiche"])
            except ValueError:
                continue
        elif x.get("type") not in PAR_ID:
            continue
        x["liaisons"] = {str(k): v for k, v in (x.get("liaisons") or {}).items()
                         if v is None or isinstance(v, int) or v in (*RAILS, *MASSES, "")}
        x["nom"] = str(x.get("nom") or fiche_de(x)["court"])[:60]
        if x.get("charge") not in ("bobine", "autre"):
            x.pop("charge", None)
        x["diode"] = x.get("diode") is True
        x["regle"] = x.get("regle") is True
        comps.append(x)
    res = {"version": 1, "composants": comps}
    t = d.get("ext_tension") if isinstance(d, dict) else None
    if isinstance(t, (int, float)) and not isinstance(t, bool) and TENSION_EXT[0] <= t <= TENSION_EXT[1]:
        res["ext_tension"] = float(t)
    a = d.get("carte_alim") if isinstance(d, dict) else None
    if isinstance(a, dict) and a.get("mode") in ALIM_CARTE and a["mode"] != "usb":
        res["carte_alim"] = {"mode": a["mode"]}
        t = a.get("tension")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and TENSION_EXT[0] <= t <= TENSION_EXT[1]:
            res["carte_alim"]["tension"] = float(t)
    return res


def enregistrer(dossier, circuit: dict):
    (Path(dossier) / FICHIER).write_text(json.dumps(circuit, ensure_ascii=False, indent=2), encoding="utf-8")


def fiche_de(comp: dict) -> dict:
    return comp.get("fiche") or PAR_ID[comp["type"]]


def ajouter(circuit: dict, fiche: dict) -> dict:
    n = 1
    uids = {c["uid"] for c in circuit["composants"]}
    while f"c{n}" in uids:
        n += 1
    meme = sum(1 for c in circuit["composants"] if fiche_de(c)["id"] == fiche["id"])
    comp = {"uid": f"c{n}", "type": fiche["id"], "nom": fiche["court"] + (f" {meme + 1}" if meme else ""),
            "liaisons": {}}
    if fiche.get("source") == "claude":
        comp["fiche"] = fiche
        comp["verifie"] = False
    circuit["composants"].append(comp)
    return comp


# ==========================================================================
# Liaisons lues dans le code
# ==========================================================================
def _jetons(nom: str) -> set[str]:
    morceaux = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", nom).upper().split("_")
    return {m for m in morceaux if m}


def _correspond(nom: str, mots: list[str]) -> bool:
    j, haut = _jetons(nom), nom.upper()
    return any(m in j or (len(m) >= 4 and m in haut) for m in mots)


@dataclass
class Lecture:
    """Ce que le code dit des broches."""
    auto: dict          # {uid: {broche du composant: numéro}}
    utilisees: dict     # {numéro: [fonctions]} : broches employées par le code
    tout: str


def lire_code(fichiers: dict[str, str], circuit: dict, cc: dict) -> Lecture:
    c = cc["c"]
    textes = [broches._sans_commentaires(t) for f, t in fichiers.items()
              if Path(f).suffix in (".ino", ".h", ".hpp", ".cpp", ".c")]
    tout = "\n".join(textes)
    valeurs = broches.constantes(tout)

    def num(expr):
        return broches.resoudre(expr, valeurs, c)

    utilisees: dict[int, list[str]] = {}
    for m in broches._APPEL.finditer(tout):
        n = num(m.group(2))
        if n is not None:
            utilisees.setdefault(n, []).append(m.group(1) + (f" {m.group(3)}" if m.group(3) else ""))

    pris = set()
    for comp in circuit["composants"]:
        pris |= {v for v in comp["liaisons"].values() if isinstance(v, int)}
    auto: dict[str, dict] = {comp["uid"]: {} for comp in circuit["composants"]}

    def libre(comp, nom_b):
        return nom_b not in comp["liaisons"] and nom_b not in auto[comp["uid"]]

    def poser(comp, nom_b, n):
        if n is not None and n not in pris and libre(comp, nom_b):
            auto[comp["uid"]][nom_b] = n
            pris.add(n)

    # 1. objets de bibliothèque : NewPing(TRIG, ECHO), DHT dht(2, DHT22), Servo.attach(9)…
    servos = set()
    for m in re.finditer(r"\bServo\s+([\w\s,\[\]]+);", tout):
        servos |= {s.strip().split("[")[0] for s in m.group(1).split(",")}
    attaches = [m.group(2) for m in re.finditer(r"\b(\w+)\s*\.\s*attach\s*\(\s*([^,()]+?)\s*[,)]", tout)
                if m.group(1) in servos]
    tableaux = {m.group(1): [x.strip() for x in m.group(2).split(",")]
                for m in re.finditer(r"\b(\w+)\s*\[[^\]]*\]\s*=\s*\{([^}]*)\}", tout)}
    consommes = set()  # positions des correspondances déjà attribuées
    for comp in circuit["composants"]:
        f = fiche_de(comp)
        if f.get("bibliotheque") == "Servo" and attaches:
            poser(comp, "Signal", num(attaches.pop(0)))
        for nom_tab, noms_b in f.get("tableaux", {}).items():
            for nom_b, expr in zip(noms_b, tableaux.get(nom_tab, [])):
                poser(comp, nom_b, num(expr))
        trouves = []
        for motif in f.get("objets", []):
            for m in re.finditer(motif, tout):
                if (motif, m.start()) in consommes:
                    continue
                var = m.groupdict().get("var") or ""
                indice = _correspond(var, f.get("noms_objets", [])) if f.get("noms_objets") else True
                trouves.append((not indice, m.start(), motif, m))
        for _, pos, motif, m in sorted(trouves, key=lambda x: (x[0], x[1]))[:1]:
            consommes.add((motif, pos))
            for nom_b, expr in m.groupdict().items():
                if nom_b != "var" and expr:
                    poser(comp, nom_b, num(expr))

    # 2. noms des constantes : TRIG_PIN = 9, ledRouge = 6…
    for comp in circuit["composants"]:
        for nom_b, mots in fiche_de(comp).get("detect", {}).items():
            if not libre(comp, nom_b):
                continue
            for nom_c in valeurs:
                n = num(nom_c)
                if nom_c != "LED_BUILTIN" and n is not None and n not in pris and _correspond(nom_c, mots):
                    poser(comp, nom_b, n)
                    break

    # 3. une seule broche analogique (ou PWM) libre dans le code pour un seul composant qui en attend une
    for role, fn in (("analogique", "analogRead"), ("pwm", "analogWrite")):
        restants = [(comp, b["nom"]) for comp in circuit["composants"] for b in fiche_de(comp)["broches"]
                    if b["role"] == role and not b.get("option") and libre(comp, b["nom"])]
        code = [n for n, fns in utilisees.items() if n not in pris and any(x.startswith(fn) for x in fns)]
        if len(restants) == 1 and len(code) == 1:
            poser(*restants[0], code[0])

    # 4. bus de la carte
    for comp in circuit["composants"]:
        for b in fiche_de(comp)["broches"]:
            if b["role"] in ("sda", "scl") and cc["i2c"]:
                auto[comp["uid"]].setdefault(b["nom"], cc["i2c"][b["role"] == "scl"])
            elif b["role"] in ("mosi", "miso", "sck") and cc["spi"]:
                auto[comp["uid"]].setdefault(b["nom"], cc["spi"][("mosi", "miso", "sck").index(b["role"])])
    return Lecture(auto, utilisees, tout)


# ==========================================================================
# Liaisons effectives
# ==========================================================================
def plage(fiche, b):
    return b.get("plage") or fiche.get("alim")


def tension_rail(cible, circuit: dict):
    """Tension d'un rail en volts ; celle de l'alimentation externe est celle indiquée dans le circuit."""
    if cible == "EXT+":
        return circuit.get("ext_tension")
    return RAILS.get(cible)


def rail_auto(fiche: dict, b: dict, cc: dict) -> str:
    if b["role"] in ("alim_ext", "source"):
        return "EXT+"
    p = plage(fiche, b)
    ordre = ["3V3", "5V"] if cc["logique"] == 3.3 else ["5V", "3V3"]
    if not p:
        return ordre[0]
    for r in ordre:
        if p[0] - 0.05 <= RAILS[r] <= p[1] + 0.05:
            return r
    return "EXT+"


def liaisons(comp: dict, lecture: Lecture, cc: dict) -> dict:
    """{broche du composant: cible} ; cible = numéro, rail ("5V", "GND"…) ou None (non reliée)."""
    f = fiche_de(comp)
    auto = lecture.auto.get(comp["uid"], {})
    res = {}
    for b in f["broches"]:
        nom, role = b["nom"], b["role"]
        if nom in comp["liaisons"]:
            v = comp["liaisons"][nom]
            res[nom] = v if v != "" else None
        elif role in ("alim", "alim_ext", "source"):
            res[nom] = rail_auto(f, b, cc)
        elif role == "masse":
            res[nom] = "GND"
        elif role == "libre":
            res[nom] = None
        else:
            res[nom] = auto.get(nom)
    return res


def utilise_externe(circuit: dict, lecture: Lecture, cc: dict) -> bool:
    """Un composant au moins (ou la carte elle-même) est relié à l'alimentation externe."""
    return mode_alim(circuit) == "ext" or any(v in ("EXT+", "EXT-") for comp in circuit["composants"]
                                              for v in liaisons(comp, lecture, cc).values())


def mode_alim(circuit: dict) -> str:
    """Par où la carte est alimentée : "usb", "vin", "5v" ou "ext"."""
    return (circuit.get("carte_alim") or {}).get("mode", "usb")


def tension_carte(circuit: dict):
    return circuit.get("ext_tension") if mode_alim(circuit) == "ext" else (circuit.get("carte_alim") or {}).get("tension")


def broche_alim(mode: str, cc: dict) -> str:
    """Nom, sur la carte, de la broche par laquelle elle est alimentée."""
    if mode == "5v":
        return "VCC" if cc["nom"] == "Pro Mini" else "5V"
    if cc["c"] and cc["c"].get("gpio"):
        return "VIN (5V)"
    return _NOM_VIN.get(cc["nom"], "Vin")


def limites_alim(mode: str, cc: dict):
    """(conseillé min, conseillé max, maximum) pour ce mode d'alimentation, ou None si la carte est inconnue."""
    if mode == "5v":
        return (3.0, 3.6, 3.6) if cc["logique"] == 3.3 else (4.5, 5.5, 5.5)
    if cc["nom"] == "Pro Mini" and cc["logique"] == 3.3:
        return (3.35, 12.0, 12.0)
    return VIN_CARTES.get(cc["nom"])


def charge_de(comp: dict, lecture: Lecture, cc: dict):
    """Charge commandée par un transistor : "bobine", "autre", ou None si rien ne permet de le savoir.
    Choisie dans la fiche, sinon devinée d'après le nom du composant et les constantes du code (POMPE, MOTEUR…)."""
    if comp.get("charge") in ("bobine", "autre"):
        return comp["charge"]
    if _correspond(comp["nom"], _BOBINE):
        return "bobine"
    pins = {v for v in liaisons(comp, lecture, cc).values() if isinstance(v, int)}
    if pins and lecture.tout:
        valeurs = broches.constantes(lecture.tout)
        for nom_c in valeurs:
            if _correspond(nom_c, _BOBINE) and broches.resoudre(nom_c, valeurs, cc["c"]) in pins:
                return "bobine"
    return None


def valeur_serie(v: str, cc) -> str:
    if v == "led":
        return "100 Ω" if cc["logique"] == 3.3 else "220 Ω"
    return v


# ==========================================================================
# Contrôles
# ==========================================================================
@dataclass
class Remarque:
    niveau: str      # "grave" (risque pour le matériel), "attention" ou "info"
    texte: str
    uid: str = ""


def verifier(circuit: dict, lecture: Lecture, cc: dict) -> list[Remarque]:
    res: list[Remarque] = []
    c = cc["c"]
    log = cc["logique"]
    if circuit["composants"] and not c:
        res.append(Remarque("info", "Carte non reconnue : les tensions et les broches ne sont pas contrôlées. "
                                    "Choisis la carte dans le panneau Carte."))
    occupation: dict[int, list] = {}
    adresses: dict[int, list] = {}
    conso = {"5V": 0, "3V3": 0}
    par_broche: dict[int, list] = {}   # {broche: [mA, [(nom, uid)]]} : composants alimentés par la broche elle-même
    externe = source_ext = False  # source_ext : une batterie du circuit fournit l'alim externe
    for comp in circuit["composants"]:
        f, nom, uid = fiche_de(comp), comp["nom"], comp["uid"]
        li = liaisons(comp, lecture, cc)
        if f.get("source") == "claude" and not comp.get("verifie"):
            res.append(Remarque("attention", f"{nom} : fiche proposée par Claude, à comparer avec la fiche "
                                             "technique (datasheet) avant de brancher.", uid))
        if not any(b["role"] in ("alim", "alim_ext") for b in f["broches"]) and f.get("courant"):
            pins = [li.get(b["nom"]) for b in f["broches"] if b["role"] in ("sortie", "pwm")]
            pins = [n for n in pins if isinstance(n, int)]
            for n in pins:
                x = par_broche.setdefault(n, [0, []])
                x[0] += f["courant"] / len(pins)
                x[1].append((nom, uid))
        rail = next((li[b["nom"]] for b in f["broches"] if b["role"] == "alim" and li.get(b["nom"])), None)
        v_comp = tension_rail(rail, circuit) if rail else None
        if f.get("remarque"):
            res.append(Remarque(*f["remarque"], uid))
        if f.get("condensateur") and rail:
            res.append(Remarque("info", f"{nom} : pose un condensateur de {f['condensateur']} entre VCC et GND, au "
                                        "plus près du module (pics de courant en émission).", uid))
        for b in f["broches"]:
            cible, role, bn = li.get(b["nom"]), b["role"], b["nom"]
            if role in ("alim", "alim_ext") and cible in RAILS:
                externe |= cible == "EXT+"
                p, v = plage(f, b), tension_rail(cible, circuit)
                if v is not None and p:
                    if v > p[1] + 0.05:
                        res.append(Remarque("grave", f"{nom} : {bn} sur {_lib_rail(cible, v)}, mais il supporte "
                                                     f"{_v(p[1])} au plus. Il risque d'être détruit.", uid))
                    elif v < p[0] - 0.05:
                        res.append(Remarque("attention", f"{nom} : {bn} sur {_lib_rail(cible, v)}, il lui faut au "
                                                         f"moins {_v(p[0])} pour fonctionner.", uid))
                if cible in conso and role == "alim":
                    conso[cible] += f.get("courant") or 0
            elif role in ("alim", "alim_ext") and cible is None:
                res.append(Remarque("info", f"{nom} : {bn} n'est pas alimentée.", uid))
            if role == "source":
                externe |= cible == "EXT+"
                source_ext |= cible == "EXT+" and bool(f.get("sortie_v"))
                res += _source(f, comp, bn, cible, circuit, cc)
            if role == "masse" and cible is None:
                res.append(Remarque("attention", f"{nom} : {bn} doit être reliée à la masse (GND).", uid))
            if role not in SIGNAUX | BUS:
                continue
            if cible is None:
                if not b.get("option"):
                    res.append(Remarque("info", f"{nom} : {bn} ({ROLES[role].lower()}) n'a pas encore de broche. "
                                                "Choisis-la, ou déclare-la dans le code.", uid))
                continue
            if not isinstance(cible, int):
                res.append(Remarque("grave", f"{nom} : {bn} est un signal, pas une alimentation : ne la relie pas "
                                             f"à {LIB_RAILS.get(cible, cible)}.", uid))
                continue
            lib = libelle(cible, cc)
            if role not in BUS:
                occupation.setdefault(cible, []).append((nom, bn, role))
            # la carte en sortie sur une broche que le composant commande déjà : deux sorties face à face
            if role in SORTIES_COMPOSANT:
                fn = next((x.split()[0] for x in lecture.utilisees.get(cible, [])
                           if x == "pinMode OUTPUT" or x.startswith(("analogWrite", "tone"))), None)
                if fn:
                    res.append(Remarque("grave", f"{nom} : {bn} envoie son signal sur {libelle(cible, cc)}, mais le "
                                                 f"code met cette broche en sortie ({fn}). Les deux sorties se "
                                                 "court-circuitent et peuvent abîmer la broche de la carte. Mets-la "
                                                 "en entrée : pinMode(…, INPUT) ou INPUT_PULLUP.", uid))
            # contact ou sortie à collecteur ouvert : rien ne fixe la tension au repos sans résistance de tirage
            if role == "entree" and (f.get("logique") is None or bn == "SW") \
                    and not any(t[1] == bn for t in f.get("tirages", [])):
                fns = lecture.utilisees.get(cible, [])
                tirage = any(x.startswith("pinMode INPUT_PULL") for x in fns)
                en_input = "pinMode INPUT" in fns
                sans_mode = "digitalRead" in fns and not any(x.startswith("pinMode") for x in fns) \
                    and "INPUT_PULL" not in lecture.tout
                if not tirage and (en_input or sans_mode):
                    quoi = "pinMode(…, INPUT)" if en_input else "aucun pinMode (INPUT par défaut)"
                    res.append(Remarque("attention", f"{nom} : au repos, rien ne fixe la tension de {lib} (contact ou "
                                                     f"sortie à collecteur ouvert), et le code la lit avec {quoi}, "
                                                     "sans résistance de tirage. L'entrée "
                                                     "« flotte » : la lecture change au hasard (appuis fantômes). "
                                                     "Écris pinMode(…, INPUT_PULLUP), ou pose une résistance de "
                                                     "10 kΩ entre la broche et le "
                                                     f"{'3,3 V' if log and log < 4 else '5V'} de la carte.", uid))
            # niveaux logiques
            sortie = f.get("logique")
            v_sortie = v_comp if sortie == "alim" else sortie
            if log and role in VERS_CARTE and v_sortie and v_sortie > log + 0.3:
                res.append(Remarque("grave", f"{nom} : {bn} envoie {_v(v_sortie)} sur {lib}, mais la carte "
                                             f"{cc['nom']} ne supporte que {_v(log)}. Ajoute un pont diviseur "
                                             "ou un adaptateur de niveau, ou alimente le module en 3,3 V s'il le "
                                             "permet.", uid))
            tol = f.get("tolere")
            v_tol = v_comp if tol == "alim" else tol
            if log and role in VERS_COMPOSANT and v_tol and log > v_tol + 0.3:
                res.append(Remarque("attention", f"{nom} : {bn} accepte {_v(v_tol)} au plus et la carte envoie "
                                                 f"{_v(log)} sur {lib}. Un pont diviseur ou un adaptateur de "
                                                 "niveau le protège.", uid))
            if log and f.get("vih") and role in VERS_COMPOSANT and log < f["vih"]:
                res.append(Remarque("attention", f"{nom} : il lui faut {_v(f['vih'])} pour lire un « 1 » ; les "
                                                 f"{_v(log)} de la carte peuvent ne pas suffire. Un adaptateur de "
                                                 "niveau (74AHCT125) rend la liaison fiable.", uid))
            # possibilités de la broche
            if c and cible not in cc["pins"]:
                res.append(Remarque("grave", f"{nom} : {lib} n'existe pas sur la carte {cc['nom']}.", uid))
                continue
            if role == "analogique" and not peut_analogique(cible, cc):
                res.append(Remarque("attention", f"{nom} : {bn} a besoin d'une entrée analogique, {lib} n'en est "
                                                 "pas une.", uid))
            if role == "pwm" and not peut_pwm(cible, cc):
                res.append(Remarque("attention", f"{nom} : {bn} a besoin du PWM (~), absent sur {lib}.", uid))
            if c and cible in (c.get("flash") or ()):
                res.append(Remarque("grave", f"{nom} : {lib} est reliée à la mémoire flash de la carte : "
                                             "l'utiliser la fait planter.", uid))
            if c and cible in (c.get("usb") or {}):
                res.append(Remarque("grave", f"{nom} : {lib} est une ligne USB de la carte : l'utiliser coupe "
                                             "le port USB (téléversement, moniteur).", uid))
            if c and role in VERS_COMPOSANT - {"donnee"} and cible in (c.get("sans_sortie") or ()):
                res.append(Remarque("grave", f"{nom} : {lib} est une entrée seulement, elle ne peut pas commander "
                                             f"{bn}.", uid))
            if c and cible in (c.get("demarrage") or {}):
                res.append(Remarque("attention", f"{nom} : {lib} {c['demarrage'][cible]}.", uid))
            if c and cible in (c.get("serie") or ()) and c.get("serie_nom", "Serial") == "Serial":
                res.append(Remarque("attention", f"{nom} : {lib} sert à la liaison USB (Serial) : le "
                                                 "téléversement et le moniteur série peuvent échouer.", uid))
        for a in f.get("i2c", [])[:1]:  # adresse par défaut
            adresses.setdefault(a, []).append(nom)
        if f.get("commande_charge"):
            charge = charge_de(comp, lecture, cc)
            if charge == "bobine" and not comp.get("diode"):
                res.append(Remarque("attention", f"{nom} commande une bobine (moteur, pompe, relais, électrovanne) : "
                                                 "pose une diode 1N4007 en parallèle sur la charge, bande vers le +. "
                                                 "Sans elle, la surtension à chaque coupure peut détruire le "
                                                 "transistor et la carte. Coche « Diode posée » une fois en place.",
                                    uid))
            elif charge is None:
                res.append(Remarque("info", f"{nom} : précise la charge commandée (liste « Charge ») pour que la "
                                            "diode de roue libre soit contrôlée.", uid))
    for n, qui in occupation.items():
        if len(qui) > 1:
            noms = ", ".join(f"{q[0]} ({q[1]})" for q in qui)
            res.append(Remarque("grave", f"{libelle(n, cc)} est reliée à plusieurs composants : {noms}. Deux "
                                         "sorties sur le même fil peuvent se court-circuiter ; donne une broche "
                                         "à chacun."))
    for a, qui in adresses.items():
        if len(qui) > 1:
            res.append(Remarque("attention", f"Adresse I2C 0x{a:02X} partagée par {' et '.join(qui)} : change "
                                             "l'adresse de l'un des deux (cavalier ou soudure sur le module)."))
    mode = mode_alim(circuit)
    externe |= mode == "ext"
    if mode == "usb" and conso["5V"] > BUDGET_5V:
        res.append(Remarque("attention", f"Le 5V de la carte alimente environ {conso['5V']} mA de composants : "
                                         f"au-delà de {BUDGET_5V} mA sur USB, prends une alimentation séparée "
                                         "(masse commune)."))
    m3 = _RAIL_3V3_MAX.get(cc["nom"])
    if m3 and conso["3V3"] > m3:
        res.append(Remarque("grave", f"La broche 3,3 V de la {cc['nom']} fournit environ {m3} mA ; les composants "
                                     f"en demandent {conso['3V3']} mA. Utilise un régulateur 3,3 V séparé."))
    res += _courant_broches(cc, par_broche)
    res += _alim_carte(circuit, cc, conso["5V"])
    if externe and not circuit.get("ext_tension") and not source_ext:
        res.append(Remarque("attention", "Alimentation externe : indique sa tension (champ « Alim externe » du "
                                         "panneau Circuit) pour que les composants branchés dessus soient "
                                         "contrôlés."))
    if externe:
        res.append(Remarque("info", "Alimentation externe : relie sa masse (−) au GND de la carte, sinon les "
                                    "signaux n'ont pas de référence commune."))
    # broches employées par le code sans composant
    reliees = {v for comp in circuit["composants"] for v in liaisons(comp, lecture, cc).values() if isinstance(v, int)}
    for n, fns in sorted(lecture.utilisees.items()):
        if circuit["composants"] and n not in reliees and not (c and c.get("avr") and n == 13
                                                              and "LED_BUILTIN" in lecture.tout):
            res.append(Remarque("info", f"Le code utilise {libelle(n, cc)} ({fns[0].split()[0]}) mais aucun "
                                        "composant du circuit n'y est relié."))
    ordre = {"grave": 0, "attention": 1, "info": 2}
    vus, uniques = set(), []
    for r in res:
        if r.texte not in vus:
            vus.add(r.texte)
            uniques.append(r)
    return sorted(uniques, key=lambda r: ordre[r.niveau])


def _source(f: dict, comp: dict, bn: str, cible, circuit: dict, cc: dict) -> list[Remarque]:
    """Batterie, module de charge ou convertisseur : sa tension convient-elle à l'endroit où il est branché ?"""
    nom, uid = comp["nom"], comp["uid"]
    if cible is None:
        return [Remarque("info", f"{nom} : {bn} n'alimente rien pour l'instant. Choisis où elle va : alimentation "
                                 "externe du circuit, 5V ou 3,3 V de la carte.", uid)]
    if cible not in RAILS:
        return []
    v = tension_rail(cible, circuit)
    if f.get("reglable"):
        if comp.get("regle"):
            return []
        vers = "la carte" if cible in ("5V", "3V3") else "le circuit"
        return [Remarque("attention", f"{nom} : sa sortie se règle à la vis. Mesure-la au multimètre et règle-la sur "
                                      f"{_v(v) if v else 'la tension voulue'} AVANT de brancher {vers}, puis coche "
                                      "« Sortie réglée ». Mal réglée, elle peut envoyer bien plus et détruire la "
                                      "carte et les composants.", uid)]
    if not f.get("sortie_v"):
        return []
    lo, hi = f["sortie_v"]
    if cible == "3V3" and hi > 3.65:
        return [Remarque("grave", f"{nom} : {bn} donne jusqu'à {_v(hi)} sur la broche 3,3 V de la carte, qui en "
                                  "supporte 3,6 V au plus : la puce et les modules 3,3 V peuvent être détruits. Passe "
                                  "par un régulateur 3,3 V à faible chute (HT7333, MCP1700).", uid)]
    if cible == "5V" and hi > 5.55:
        return [Remarque("grave", f"{nom} : {bn} donne jusqu'à {_v(hi)} sur la broche 5V, qui ne passe par aucun "
                                  "régulateur (5,5 V au plus) : la carte et tout ce qui est branché sur le 5V peuvent "
                                  "être détruits. Branche-la plutôt sur Vin (« Carte alimentée par » : alim "
                                  "externe sur Vin).", uid)]
    if cible == "5V" and lo < 4.45:
        return [Remarque("attention", f"{nom} : {bn} donne {_v(lo)} à {_v(hi)}, trop peu pour la broche 5V (5 V "
                                      "attendus) : la carte et les modules 5 V fonctionnent mal ou redémarrent. Passe "
                                      "par un élévateur MT3608 réglé sur 5 V.", uid)]
    if cible == "EXT+":
        if v is None:
            return [Remarque("attention", f"{nom} alimente le circuit : indique {_v(hi)} (sa tension la plus haute) dans "
                                     "le champ « Alim externe » pour que tout soit contrôlé au pire.", uid)]
        if v < lo - 0.05 or v > hi + 0.05:
            return [Remarque("attention", f"Alim externe indiquée à {_v(v)}, mais {nom} fournit {_v(lo)} à "
                                          f"{_v(hi)} : indique {_v(hi)} dans le champ « Alim externe » pour que les "
                                          "contrôles soient justes.", uid)]
        if v < hi - 0.05:
            return [Remarque("info", f"{nom} : contrôles faits à {_v(v)}, mais chargée ou neuve elle donne "
                                     f"{_v(hi)}. Indique {_v(hi)} pour contrôler au pire.", uid)]
    return []


def _courant_broches(cc: dict, par_broche: dict) -> list[Remarque]:
    """Courant tiré directement des broches (LED, buzzer…) : par broche et pour toute la puce."""
    lim = COURANT_BROCHES.get(cc["nom"])
    if not lim or not par_broche:
        return []
    conseille, maxi, total = lim
    res = []
    for n, (ma, comps) in sorted(par_broche.items()):
        qui, uid = ", ".join(q[0] for q in comps), comps[0][1]
        if ma > maxi:
            res.append(Remarque("grave", f"{libelle(n, cc)} fournit environ {ma:.0f} mA ({qui}) : au-delà de "
                                         f"{maxi} mA, cette broche de la carte {cc['nom']} peut être détruite. Passe par un "
                                         "transistor ou un module.", uid))
        elif ma > conseille:
            res.append(Remarque("attention", f"{libelle(n, cc)} fournit environ {ma:.0f} mA ({qui}) : plus que les "
                                             f"{conseille} mA conseillés par broche. Un transistor ou un module "
                                             "ménage la carte.", uid))
    somme = sum(x[0] for x in par_broche.values())
    if total and somme > total:
        res.append(Remarque("grave", f"Les broches de la carte {cc['nom']} fournissent ensemble environ {somme:.0f} mA : "
                                     f"la puce en supporte {total} mA au plus. Alimente une partie des composants "
                                     "par des transistors ou une alimentation séparée."))
    elif total and somme > total * 0.75:
        res.append(Remarque("attention", f"Les broches de la carte {cc['nom']} fournissent ensemble environ {somme:.0f} mA, "
                                         f"proche de la limite de {total} mA de la puce."))
    for pins, maxi_g, ports in GROUPES_BROCHES.get(cc["nom"], []):
        dans = {n: x for n, x in par_broche.items() if n in pins}
        s_g = sum(x[0] for x in dans.values())
        if not dans or s_g <= maxi_g * 0.75:
            continue
        libs = ", ".join(libelle(n, cc) for n in sorted(dans))
        uid = next(iter(dans.values()))[1][0][1]
        if s_g > maxi_g:
            res.append(Remarque("grave", f"Les broches {libs} font partie du même groupe de la puce (ports {ports}) "
                                         f"et fournissent ensemble environ {s_g:.0f} mA : ce groupe en supporte "
                                         f"{maxi_g} mA au plus. Répartis les composants sur d'autres broches ou "
                                         "passe par des transistors.", uid))
        else:
            res.append(Remarque("attention", f"Les broches {libs} (ports {ports}) fournissent ensemble environ "
                                             f"{s_g:.0f} mA, proche de la limite de {maxi_g} mA de ce groupe de la "
                                             "puce.", uid))
    return res


def _alim_carte(circuit: dict, cc: dict, conso_5v: int) -> list[Remarque]:
    """Tension reçue par la carte elle-même (jack, Vin, RAW ou broche 5V)."""
    mode = mode_alim(circuit)
    lim = limites_alim(mode, cc)
    if mode == "usb" or not cc["c"] or not lim:
        return []
    broche, nom = broche_alim(mode, cc), cc["nom"]
    v = tension_carte(circuit)
    if not v:
        if mode == "ext":  # la remarque sur la tension de l'alim externe suffit
            return []
        return [Remarque("attention", f"Alimentation de la carte : indique la tension branchée sur {broche} pour "
                                      "qu'elle soit contrôlée.")]
    res = []
    if v > lim[2] + 0.05:
        if mode == "5v":
            res.append(Remarque("grave", f"La carte {nom} reçoit {_v(v)} sur sa broche {broche}, qui ne passe par "
                                         f"aucun régulateur : au-delà de {_v(lim[2])}, la puce et tout ce qui est "
                                         f"relié au {broche} peuvent être détruits. Branche plutôt l'alimentation "
                                         "sur Vin (ou le jack), ou utilise une alimentation 5 V régulée."))
        else:
            res.append(Remarque("grave", f"La carte {nom} reçoit {_v(v)} sur {broche}, mais elle en supporte "
                                         f"{_v(lim[2])} au plus : son régulateur (et la carte) risquent d'être "
                                         f"détruits. Reste entre {_v(lim[0])} et {_v(lim[1])}."))
    elif v > lim[1] + 0.05:
        res.append(Remarque("attention", f"La carte {nom} reçoit {_v(v)} sur {broche}, au-dessus des {_v(lim[1])} "
                                         "conseillés : son régulateur va chauffer et peut se couper."))
    elif v < lim[0] - 0.05:
        res.append(Remarque("attention", f"La carte {nom} reçoit {_v(v)} sur {broche} : il lui faut au moins "
                                         f"{_v(lim[0])} pour que son alimentation reste stable (sinon elle redémarre "
                                         "ou se comporte bizarrement)."))
    elif mode in ("vin", "ext") and cc["logique"] == 5.0 and conso_5v and v > 5:
        p = (v - 5) * conso_5v / 1000
        if p > 1.0:
            res.append(Remarque("attention", f"Le régulateur de la carte {nom} dissipe environ {p:.1f} W ".replace(".", ",")
                                             + f"({conso_5v} mA tirés du 5V sous {_v(v)}) : il va brûler au toucher, "
                                             "voire se couper. Baisse la tension (7 à 9 V) ou alimente les "
                                             "composants gourmands à part."))
    if mode == "5v" or (cc["c"].get("gpio") and mode in ("vin", "ext")):
        res.append(Remarque("info", f"Carte alimentée par sa broche {broche} : débranche cette alimentation avant "
                                    "de brancher le câble USB, sinon elle se retrouve reliée au port USB du PC."))
    return res


def analyser_projet(projet) -> dict | None:
    """Circuit d'un projet lu sur disque, avec ses contrôles (Accueil, app iPhone). None s'il est vide."""
    circ = charger(projet.chemin)
    if not circ["composants"]:
        return None
    fichiers = {str(f): f.read_text(encoding="utf-8", errors="replace") for f in projet.fichiers()}
    cc = carte_circuit(projet.meta.get("fqbn", ""))
    lec = lire_code(fichiers, circ, cc)
    remarques = verifier(circ, lec, cc)
    pire = next((r.niveau for r in remarques if r.niveau in ("grave", "attention")), "ok")
    return {"circuit": circ, "lecture": lec, "cc": cc, "remarques": remarques, "niveau": pire,
            "nb": len(circ["composants"])}


def _lib_rail(cible, v) -> str:
    return f"{LIB_RAILS[cible]} ({_v(v)})" if cible == "EXT+" else LIB_RAILS[cible]


def _v(x) -> str:
    return f"{x:g} V".replace(".", ",")


# ==========================================================================
# Vers le schéma et le texte
# ==========================================================================
def cle_carte(cible) -> str:
    return cible if isinstance(cible, str) else f"P{cible}"


def vers_montage(circuit: dict, lecture: Lecture, cc: dict, compact: bool = False) -> dict:
    """Description au format de montage.Schema (mêmes règles de dessin que l'Aide au montage).

    compact : noms de broches seuls et composants plus étroits (panneau latéral).
    """
    composants, liens, externe = [], [], False
    for comp in circuit["composants"]:
        f, uid = fiche_de(comp), comp["uid"]
        li = liaisons(comp, lecture, cc)
        bornes = []
        for i, b in enumerate(f["broches"]):
            cible = li.get(b["nom"])
            if cible is None and (b.get("option") or b["role"] == "libre"):
                continue
            cle = f"b{i}"
            d = b["description"]
            if compact:
                bornes.append((cle, b["nom"]))
            else:
                bornes.append((cle, d if b["nom"].lower() in d.lower() else f"{b['nom']} · {d}" if d else b["nom"]))
            if cible is not None:
                externe |= cible in ("EXT+", "EXT-")
                via = valeur_serie(b["serie"], cc) if b.get("serie") and isinstance(cible, int) else None
                liens.append((cle_carte(cible), f"{uid}.{cle}", via))
        rail = next((li[b["nom"]] for b in f["broches"] if b["role"] == "alim" and li.get(b["nom"]) in RAILS), None)
        for genre, nom_b, val in f.get("tirages", []):
            i = next((k for k, b in enumerate(f["broches"]) if b["nom"] == nom_b), None)
            if i is not None and any(k == f"b{i}" for k, _ in bornes):
                depart = (rail or ("3V3" if cc["logique"] == 3.3 else "5V")) if genre == "alim" else "GND"
                liens.append((depart, f"{uid}.b{i}", val))
        composants.append({"id": uid, "nom": comp["nom"], "broches": bornes})
    if externe:
        liens.append(("EXT-", "GND", None))
    ordre = ["5V", "3V3", "GND"] + [f"P{n}" for n in sorted(set(cc["pins"]) | {
        int(d[1:]) for d, _, _ in liens if d.startswith("P")})]
    libelles = {f"P{n}": libelle(n, cc) for n in range(0, 100)} | {"3V3": "3,3 V"}
    pwm = {f"P{n}" for n in range(0, 100) if cc["c"] and cc["c"].get("pwm") and n in cc["c"]["pwm"]}
    return {"titre": "Circuit du projet", "composants": composants, "liaisons": liens, "ordre_carte": ordre,
            "libelles": libelles, "pwm_cles": pwm, "titre_carte": f"Carte {cc['nom']}" if cc["nom"] else "Carte",
            "materiel": [], "avertissements": [], **({"largeur_comp": 150} if compact else {})}


def texte(circuit: dict, lecture: Lecture, cc: dict) -> str:
    """Résumé lisible (assistant Claude, app iPhone)."""
    if not circuit["composants"]:
        return ""
    lignes = [f"Circuit du projet (carte {cc['nom'] or 'non reconnue'}) :"]
    for comp in circuit["composants"]:
        f = fiche_de(comp)
        li = liaisons(comp, lecture, cc)
        parts = []
        for b in f["broches"]:
            cible = li.get(b["nom"])
            if cible is None:
                continue
            via = f" via {valeur_serie(b['serie'], cc)}" if b.get("serie") and isinstance(cible, int) else ""
            parts.append(f"{b['nom']} → {libelle(cible, cc)}{via}")
        lignes.append(f"- {comp['nom']} ({f['nom']}) : " + ", ".join(parts))
    if circuit.get("ext_tension") and utilise_externe(circuit, lecture, cc):
        lignes.append(f"Alimentation externe : {_v(circuit['ext_tension'])}")
    if mode_alim(circuit) != "usb":
        v = tension_carte(circuit)
        lignes.append(f"Carte alimentée par {broche_alim(mode_alim(circuit), cc)}"
                      + (f" ({_v(v)})" if v else " (tension non indiquée)"))
    return "\n".join(lignes)


# ==========================================================================
# Liste du matériel
# ==========================================================================
def materiel(circuit: dict, lecture: Lecture, cc: dict) -> list[tuple[int, str, str]]:
    """Ce qu'il faut sur la table pour câbler le circuit : [(quantité, article, détail)]."""
    if not circuit["composants"]:
        return []
    comps: dict[str, list] = {}       # nom de la fiche -> [quantité, détail]
    resistances: dict[str, list] = {}  # valeur -> [quantité, usages]
    fils, externe = 0, None
    diodes, sources = [], []
    condos: dict[str, list] = {}       # valeur -> composants
    for comp in circuit["composants"]:
        f = fiche_de(comp)
        li = liaisons(comp, lecture, cc)
        ligne = comps.setdefault(f["nom"], [0, f"bibliothèque {f['bibliotheque']}" if f.get("bibliotheque") else ""])
        ligne[0] += 1
        for b in f["broches"]:
            cible = li.get(b["nom"])
            if cible is None:
                continue
            fils += 1
            if cible == "EXT+" and b["role"] == "source":
                sources.append(comp["nom"])
                externe = externe or True
            elif cible == "EXT+":
                p = plage(f, b)
                externe = externe or p
            if b.get("serie") and isinstance(cible, int):
                r = resistances.setdefault(valeur_serie(b["serie"], cc), [0, []])
                r[0] += 1
                r[1].append(f"{comp['nom']} ({b['nom']}, en série)")
        if f.get("commande_charge") and charge_de(comp, lecture, cc) == "bobine":
            diodes.append(comp["nom"])
        if f.get("condensateur"):
            condos.setdefault(f["condensateur"], []).append(comp["nom"])
        for genre, nom_b, val in f.get("tirages", []):
            if li.get(nom_b) is not None:
                r = resistances.setdefault(val, [0, []])
                r[0] += 1
                r[1].append(f"{comp['nom']} ({nom_b}, vers {"l'alimentation" if genre == "alim" else "la masse"})")
                fils += 1
    res = [(1, f"Carte {cc['nom']}" if cc["nom"] else "Carte", "avec son câble USB")]
    res += [(q, nom, d) for nom, (q, d) in comps.items()]
    res += [(q, f"Résistance {v}", ", ".join(u)) for v, (q, u) in sorted(resistances.items(), key=lambda x: _ohms(x[0]))]
    if diodes:
        res.append((len(diodes), "Diode 1N4007", "roue libre, en parallèle sur la charge (bande vers le +) : "
                                                 + ", ".join(diodes)))
    for val, qui in condos.items():
        res.append((len(qui), f"Condensateur {val}", "entre VCC et GND, au plus près du module (+ vers VCC) : "
                                                     + ", ".join(qui)))
    mode = mode_alim(circuit)
    if mode == "ext":
        externe = externe or True
    if externe:
        txt = f"{_v(externe[0])} à {_v(externe[1])}" if isinstance(externe, (list, tuple)) else "selon les composants"
        if circuit.get("ext_tension"):
            txt = f"{_v(circuit['ext_tension'])} (composants : {txt})" if isinstance(externe, (list, tuple)) \
                else _v(circuit["ext_tension"])
        alim_carte = f" ; alimente aussi la carte par {broche_alim(mode, cc)}" if mode == "ext" else ""
        if sources:  # la batterie ou le convertisseur est déjà dans la liste
            res.append((1, "Fil de masse commune", f"entre le − de {', '.join(sources)} et le GND de la carte"
                                                   + alim_carte))
        else:
            res.append((1, "Alimentation externe", f"{txt} ; sa masse (−) reliée au GND de la carte" + alim_carte))
        fils += 1
    elif mode in ("vin", "5v"):
        v = tension_carte(circuit)
        res.append((1, "Alimentation de la carte", (f"{_v(v)}" if v else "tension à choisir")
                    + f", branchée sur {broche_alim(mode, cc)}" + (" (5 V régulés)" if mode == "5v" else "")))
    res.append((1, "Plaque d'essai (breadboard)", "830 points suffisent pour la plupart des montages"))
    res.append((fils, "Fils de connexion", "mâle-mâle pour la plaque, mâle-femelle pour les modules à broches ; "
                                           "prévois-en quelques-uns de plus"))
    return res


def _ohms(v: str) -> float:
    m = re.match(r"\s*([\d.,]+)\s*([kKM]?)", v)
    if not m:
        return float("inf")
    return float(m.group(1).replace(",", ".")) * {"": 1, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]


def materiel_texte(lignes: list) -> str:
    return "\n".join(f"{q} × {a}" + (f" — {d}" if d else "") for q, a, d in lignes)


def materiel_csv(lignes: list) -> str:
    """Tableau « ; » pour Excel (à enregistrer en UTF-8 avec BOM)."""
    def cel(x) -> str:
        x = str(x).replace('"', '""')
        x = "'" + x if x[:1] in ("=", "+", "-", "@") else x  # jamais pris pour une formule par Excel
        return f'"{x}"' if any(ch in x for ch in ';"\n') else x
    return "\n".join(["quantité;article;détail"] + [f"{q};{cel(a)};{cel(d)}" for q, a, d in lignes]) + "\n"
