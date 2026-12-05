"""Raccourcis de code : bibliothèque intégrée + raccourcis perso, et développement des champs.

Syntaxe d'un raccourci :
  ${1:nom}  champ n°1, prérempli avec « nom » (Tab passe au suivant)
  ${1}      champ n°1 vide ; le même numéro répété est recopié partout
  $0        position finale du curseur
"""
import json
import re
from pathlib import Path

from PySide6.QtCore import QStandardPaths

DECLENCHEUR = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,23}$")
_CHAMP = re.compile(r"\$\{(\d+)(?::([^}]*))?\}|\$(\d+)")


def _r(categorie, titre, declencheur, description, code):
    return {"categorie": categorie, "titre": titre, "declencheur": declencheur,
            "description": description, "code": code}


INTEGRES = [
    # Déclencheurs et code en anglais (comme le C++) ; titres et explications en français.
    # --- Conditions --------------------------------------------------------
    _r("Conditions", "Si (if)", "if", "Exécute un bloc seulement si la condition est vraie.",
       "if (${1:condition}) {\n  $0\n}"),
    _r("Conditions", "Si / sinon (if / else)", "ifelse", "Deux chemins : un si la condition est vraie, un sinon.",
       "if (${1:condition}) {\n  $0\n} else {\n  \n}"),
    _r("Conditions", "Si / sinon si / sinon", "elseif", "Plusieurs cas testés dans l'ordre ; le premier vrai gagne.",
       "if (${1:condition}) {\n  $0\n} else if (${2:otherCondition}) {\n  \n} else {\n  \n}"),
    _r("Conditions", "Selon (switch)", "switch", "Choisit un bloc selon la valeur d'une variable entière.",
       "switch (${1:value}) {\n  case ${2:0}:\n    $0\n    break;\n  case ${3:1}:\n    \n    break;\n"
       "  default:\n    break;\n}"),
    _r("Conditions", "Condition ternaire", "ternary", "Choisit entre deux valeurs en une seule ligne.",
       "${1:result} = (${2:condition}) ? ${3:ifTrue} : ${4:ifFalse};"),
    # --- Boucles -----------------------------------------------------------
    _r("Boucles", "Boucle pour (for)", "for", "Répète un bloc un nombre de fois connu.",
       "for (int ${1:i} = 0; ${1:i} < ${2:10}; ${1:i}++) {\n  $0\n}"),
    _r("Boucles", "Boucle pour décroissante", "forr", "Même chose en comptant à rebours.",
       "for (int ${1:i} = ${2:10} - 1; ${1:i} >= 0; ${1:i}--) {\n  $0\n}"),
    _r("Boucles", "Parcourir un tableau", "foreach", "Passe sur chaque élément d'un tableau, sans index.",
       "for (auto& ${1:item} : ${2:items}) {\n  $0\n}"),
    _r("Boucles", "Tant que (while)", "while", "Répète tant que la condition est vraie. "
       "Attention : une boucle bloquante empêche loop() de tourner.",
       "while (${1:condition}) {\n  $0\n}"),
    _r("Boucles", "Faire… tant que (do / while)", "dowhile", "Exécute au moins une fois, puis répète si besoin.",
       "do {\n  $0\n} while (${1:condition});"),
    # --- Fonctions ---------------------------------------------------------
    _r("Fonctions", "Fonction", "fn", "Fonction qui agit sans renvoyer de valeur (void).",
       "void ${1:myFunction}(${2}) {\n  $0\n}"),
    _r("Fonctions", "Fonction avec retour", "fnret", "Fonction qui calcule et renvoie une valeur.",
       "${1:int} ${2:compute}(${3:int value}) {\n  $0\n  return ${4:value};\n}"),
    _r("Fonctions", "Fonction booléenne", "fnbool", "Fonction qui répond vrai ou faux.",
       "bool ${1:isReady}(${2}) {\n  $0\n  return ${3:false};\n}"),
    _r("Fonctions", "Déclaration (prototype)", "proto", "À mettre dans un .h : annonce une fonction "
       "définie dans le .cpp.", "${1:void} ${2:myFunction}(${3});"),
    # --- Arduino -----------------------------------------------------------
    _r("Arduino", "Squelette setup / loop", "setup", "Structure minimale d'un programme Arduino.",
       "void setup() {\n  Serial.begin(${1:9600});\n  $0\n}\n\nvoid loop() {\n  \n}"),
    _r("Arduino", "Constante de broche", "pin", "Nomme une broche une seule fois pour tout le programme.",
       "const uint8_t ${1:LED_PIN} = ${2:13};"),
    _r("Arduino", "Broche en sortie", "output", "Configure une broche en sortie (à mettre dans setup()).",
       "pinMode(${1:LED_PIN}, OUTPUT);"),
    _r("Arduino", "Bouton (pull-up interne)", "button",
       "Bouton entre la broche et GND : la résistance interne évite d'en ajouter une. Appuyé = LOW.",
       "pinMode(${1:BUTTON_PIN}, INPUT_PULLUP);\nbool ${2:pressed} = digitalRead(${1:BUTTON_PIN}) == LOW;$0"),
    _r("Arduino", "Bouton anti-rebond", "debounce", "Lit un bouton proprement en ignorant les rebonds mécaniques.",
       "static bool ${1:stableState} = HIGH, ${2:lastReading} = HIGH;\nstatic unsigned long ${3:lastChange} = 0;\n"
       "bool reading = digitalRead(${4:BUTTON_PIN});\nif (reading != ${2:lastReading}) {\n  ${3:lastChange} = millis();\n"
       "  ${2:lastReading} = reading;\n}\nif (millis() - ${3:lastChange} > ${5:30} && reading != ${1:stableState}) {\n"
       "  ${1:stableState} = reading;\n  if (${1:stableState} == LOW) {\n    $0  // pressed\n  }\n}"),
    _r("Arduino", "Action toutes les N ms (sans delay)", "every",
       "Répète une action à intervalle régulier sans bloquer le reste du programme.",
       "static unsigned long ${1:lastTime} = 0;\nif (millis() - ${1:lastTime} >= ${2:1000}) {\n"
       "  ${1:lastTime} = millis();\n  $0\n}"),
    _r("Arduino", "Faire clignoter une LED", "blink",
       "Clignotement non bloquant. LED externe : toujours avec une résistance (220 Ω minimum).",
       "static unsigned long ${1:lastBlink} = 0;\nif (millis() - ${1:lastBlink} >= ${2:500}) {\n"
       "  ${1:lastBlink} = millis();\n  digitalWrite(${3:LED_BUILTIN}, !digitalRead(${3:LED_BUILTIN}));\n}$0"),
    _r("Arduino", "Lire un capteur analogique", "analog", "Lit une entrée analogique et la ramène sur une échelle.",
       "int ${1:value} = map(analogRead(${2:A0}), 0, 1023, ${3:0}, ${4:100});$0"),
    _r("Arduino", "Afficher une variable", "print", "Écrit « nom = valeur » dans le moniteur série.",
       "Serial.print(\"${1:variable} = \");\nSerial.println(${1:variable});$0"),
    _r("Arduino", "Interruption", "isr",
       "Réagit instantanément à un front sur une broche. Fonction très courte ; variables partagées en volatile.",
       "volatile bool ${1:triggered} = false;\n\nvoid ${2:onEdge}() {\n  ${1:triggered} = true;\n}\n\n"
       "// in setup():\nattachInterrupt(digitalPinToInterrupt(${3:2}), ${2:onEdge}, ${4:FALLING});$0"),
    _r("Arduino", "PWM (intensité / vitesse)", "pwm",
       "Sortie PWM 0–255. Un moteur se commande via un transistor ou un driver, jamais directement.",
       "analogWrite(${1:PWM_PIN}, ${2:128});$0"),
    # --- Données et classes ------------------------------------------------
    _r("Données", "Tableau", "array", "Liste de valeurs de même type.",
       "${1:int} ${2:values}[${3:5}] = {${4}};$0"),
    _r("Données", "Structure (struct)", "struct", "Regroupe plusieurs valeurs liées sous un même nom.",
       "struct ${1:Reading} {\n  ${2:float temperature;}\n  $0\n};"),
    _r("Données", "Énumération", "enum", "Liste d'états nommés, idéale pour une machine à états.",
       "enum class ${1:State} {\n  ${2:IDLE},\n  ${3:RUNNING}$0\n};"),
    _r("Données", "Classe", "class", "Classe avec constructeur, méthode publique et donnée privée.",
       "class ${1:MyModule} {\n public:\n  explicit ${1:MyModule}(${2:uint8_t pin});\n  void ${3:begin}();\n\n"
       " private:\n  ${4:uint8_t _pin;}\n};$0"),
    _r("Données", "Garde d'inclusion (.h)", "guard", "Évite qu'un .h soit inclus deux fois.",
       "#ifndef ${1:MY_MODULE_H}\n#define ${1:MY_MODULE_H}\n\n$0\n\n#endif  // ${1:MY_MODULE_H}"),
    _r("Données", "Commentaire de fonction", "doc", "Documente le rôle, les paramètres et le retour d'une fonction.",
       "/**\n * ${1:What the function does.}\n * @param ${2:value} ${3:description}\n * @return ${4:what is returned}\n */$0"),
]


# --------------------------------------------------------------------------
# Raccourcis perso
# --------------------------------------------------------------------------
def _fichier() -> Path:
    d = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    d.mkdir(parents=True, exist_ok=True)
    return d / "raccourcis_perso.json"


def valider(r: dict) -> dict:
    """Raccourci propre ou ValueError (message lisible)."""
    titre = str(r.get("titre", "")).strip()[:60]
    decl = str(r.get("declencheur", "")).strip()
    code = str(r.get("code", ""))
    if not titre:
        raise ValueError("Donne un nom au raccourci.")
    if not DECLENCHEUR.match(decl):
        raise ValueError("Déclencheur : lettres, chiffres et _ uniquement, commence par une lettre (24 max).")
    if not code.strip():
        raise ValueError("Le code est vide.")
    if len(code) > 20_000:
        raise ValueError("Code trop long.")
    return {"categorie": str(r.get("categorie", "")).strip()[:30] or "Mes raccourcis", "titre": titre,
            "declencheur": decl, "description": str(r.get("description", "")).strip()[:300], "code": code,
            "perso": True}


def charger_perso() -> list[dict]:
    try:
        data = json.loads(_fichier().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    res, vus = [], set()
    for r in data if isinstance(data, list) else []:
        try:
            v = valider(r)
        except (ValueError, AttributeError):
            continue
        if v["declencheur"] not in vus:  # un seul raccourci par déclencheur
            vus.add(v["declencheur"])
            res.append(v)
    return res


def sauver_perso(liste: list[dict]):
    f = _fichier()
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps([{k: v for k, v in r.items() if k != "perso"} for r in liste],
                              indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def tous(perso: list[dict]) -> list[dict]:
    """Les perso passent devant : même déclencheur = le perso remplace l'intégré."""
    pris = {r["declencheur"] for r in perso}
    return perso + [r for r in INTEGRES if r["declencheur"] not in pris]


# --------------------------------------------------------------------------
# Développement
# --------------------------------------------------------------------------
def developper(code: str, indent: str = "") -> tuple[str, list[tuple[int, int, int]]]:
    """Texte final + champs [(numéro, début, fin)] en positions relatives (0 = curseur final)."""
    code = code.replace("\t", "  ").replace("\n", "\n" + indent)
    texte, champs, pos = [], [], 0
    longueur = 0
    for m in _CHAMP.finditer(code):
        avant = code[pos:m.start()]
        texte.append(avant)
        longueur += len(avant)
        num = int(m.group(1) or m.group(3))
        defaut = m.group(2) or ""
        champs.append((num, longueur, longueur + len(defaut)))
        texte.append(defaut)
        longueur += len(defaut)
        pos = m.end()
    texte.append(code[pos:])
    final = "".join(texte)
    if not any(n == 0 for n, _, _ in champs):
        champs.append((0, len(final), len(final)))
    return final, champs


def apercu(code: str) -> str:
    """Code tel qu'il sera inséré (champs remplacés par leur valeur par défaut)."""
    return developper(code)[0]
