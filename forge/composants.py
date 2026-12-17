"""Catalogue des composants : broches, tensions, consommation et recommandations de branchement.

Chaque fiche décrit le composant vu depuis la carte :
- alim : plage d'alimentation (V) ; courant : consommation typique (mA) sur cette alimentation ;
- logique : tension des signaux que le composant ENVOIE à la carte ("alim" = sa tension d'alimentation,
  None = aucun signal sortant ou sortie à collecteur ouvert) ;
- tolere : tension maximale acceptée sur ses entrées de signal ("alim" = jusqu'à son alimentation) ;
- vih : tension minimale pour qu'il lise un « 1 » (quand une carte 3,3 V peut être trop juste) ;
- broches : (nom, rôle, description[, options]) ; options : option (broche facultative), serie (résistance
  en série côté carte ; "led" = valeur calculée selon la carte) ;
- tirages : résistances de tirage à ajouter, (rail "alim"/"masse", broche, valeur) ;
- detect / objets / tableaux : comment retrouver ses broches dans le code.
Les fiches générées par Claude passent par valider_fiche() et restent marquées « à vérifier ».
"""
import difflib
import re
import unicodedata

ROLES = {
    "alim": "Alimentation (depuis la carte)",
    "alim_ext": "Alimentation externe",
    "masse": "Masse (GND)",
    "sortie": "Commandée par la carte",
    "pwm": "Commandée en PWM",
    "entree": "Lue par la carte (numérique)",
    "analogique": "Lue par la carte (analogique)",
    "donnee": "Donnée dans les deux sens",
    "sda": "Bus I2C · SDA",
    "scl": "Bus I2C · SCL",
    "mosi": "Bus SPI · MOSI",
    "miso": "Bus SPI · MISO",
    "sck": "Bus SPI · SCK",
    "cs": "Bus SPI · sélection (CS)",
    "tx": "TX du module → RX de la carte",
    "rx": "RX du module ← TX de la carte",
    "libre": "Non reliée à la carte",
    "source": "Sortie d'alimentation",
}
SIGNAUX = {"sortie", "pwm", "entree", "analogique", "donnee", "cs", "tx", "rx"}  # une broche de la carte à choisir
BUS = {"sda", "scl", "mosi", "miso", "sck"}                                       # broches fixes de la carte
VERS_CARTE = {"entree", "analogique", "donnee", "sda", "scl", "miso", "tx"}       # signaux envoyés à la carte
VERS_COMPOSANT = {"sortie", "pwm", "donnee", "sda", "scl", "mosi", "sck", "cs", "rx"}
CATEGORIES = ["Sorties", "Entrées", "Capteurs", "Écrans et affichage", "Moteurs et puissance", "Communication",
              "Stockage et horloge", "Alimentation"]

_TIRAGE_DATA = [("alim", "DATA", "10 kΩ")]


def _f(id_, court, nom, categorie, alias, description, alim, courant, broches, **kw):
    fiche = dict(id=id_, court=court, nom=nom, categorie=categorie, alias=alias, description=description,
                 alim=alim, courant=courant, broches=[_broche(b) for b in broches], logique=None, tolere="alim",
                 vih=None, i2c=[], tirages=[], detect={}, objets=[], tableaux={}, bibliotheque="", conseils=[],
                 dangers=[], source="catalogue")
    fiche.update(kw)
    return fiche


def _broche(b):
    nom, role, desc, *opt = b
    return {"nom": nom, "role": role, "description": desc, **(opt[0] if opt else {})}


# Constructeurs : un groupe nommé par broche (nom de broche du composant, sans espaces).
_SERIE_LOG = r"SoftwareSerial\s+(?P<var>\w+)\s*\(\s*(?P<TX>[^,()]+?)\s*,\s*(?P<RX>[^,()]+?)\s*[,)]"

CATALOGUE = [
    # ------------------------------------------------------------------ Sorties
    _f("led", "LED", "LED + résistance", "Sorties", ["diode", "del", "voyant", "led 5mm"],
       "Voyant lumineux. La résistance en série limite le courant ; sans elle, la LED et la broche peuvent griller.",
       None, 10,
       [("Anode", "sortie", "Anode + (patte longue)", {"serie": "led"}),
        ("Cathode", "masse", "Cathode − (patte courte, côté plat)")],
       detect={"Anode": ["LED", "VOYANT"]},
       conseils=["Une broche PWM (~) permet de faire varier la luminosité avec analogWrite.",
                 "Reste sous 20 mA par broche : 220 Ω sur une carte 5 V, 100 à 150 Ω sur une carte 3,3 V."],
       dangers=["Jamais de LED sans résistance en série."]),
    _f("led_rgb", "LED RGB", "LED RGB à cathode commune", "Sorties", ["rgb", "led couleur", "led tricolore"],
       "Trois LED (rouge, verte, bleue) dans un même boîtier, une résistance par couleur.",
       None, 30,
       [("R", "pwm", "Rouge", {"serie": "led"}), ("V", "pwm", "Verte", {"serie": "led"}),
        ("B", "pwm", "Bleue", {"serie": "led"}), ("Commune", "masse", "Cathode commune (patte la plus longue)")],
       detect={"R": ["ROUGE", "RED"], "V": ["VERT", "GREEN"], "B": ["BLEU", "BLUE"]},
       conseils=["Version à anode commune : la patte longue va au + et la logique est inversée (0 = allumé).",
                 "Utilise trois broches PWM (~) pour mélanger les couleurs."],
       dangers=["Une résistance par couleur, jamais une seule pour les trois."]),
    _f("buzzer_passif", "Buzzer passif", "Buzzer piézo passif", "Sorties",
       ["buzzer", "piezo", "piézo", "haut parleur", "bipeur"],
       "Joue des notes avec tone(). Un buzzer passif ne sonne pas si on lui envoie juste un état haut.",
       None, 5,
       [("+", "sortie", "Patte + (marquée +)"), ("−", "masse", "Patte −")],
       detect={"+": ["BUZZER", "BUZ", "PIEZO", "BIPEUR", "SPEAKER", "HP"]},
       conseils=["tone(broche, fréquence) joue une note, noTone(broche) l'arrête.",
                 "Un buzzer magnétique (pas piézo) consomme plus : passe par un transistor."]),
    _f("buzzer_actif", "Buzzer actif", "Buzzer actif", "Sorties", ["buzzer actif", "sonnerie", "alarme"],
       "Sonne seul dès qu'il reçoit un état haut (digitalWrite).",
       None, 30,
       [("+", "sortie", "Patte + (la plus longue)"), ("−", "masse", "Patte −")],
       detect={"+": ["BUZZER", "BUZ", "ALARME", "SONNERIE"]},
       conseils=["Un module 3 broches (VCC, I/O, GND) a déjà un transistor : préfère-le."],
       dangers=["Beaucoup de buzzers actifs consomment 25 à 30 mA, plus que les 20 mA conseillés par broche : "
                "commande-le par un transistor ou un module."]),
    _f("ws2812", "WS2812B", "Ruban ou anneau de LED WS2812B (NeoPixel)", "Sorties",
       ["neopixel", "ruban led", "bande led", "led adressable", "ws2812", "ws2812b", "anneau led", "sk6812"],
       "LED couleur adressables une à une, commandées par un seul fil de données.",
       (3.5, 5.3), 0,
       [("+5V", "alim_ext", "Alimentation 5 V du ruban"),
        ("DIN", "sortie", "Entrée des données (côté flèche)", {"serie": "330 Ω"}),
        ("GND", "masse", "Masse")],
       vih=3.5, detect={"DIN": ["NEOPIXEL", "PIXEL", "LED_PIN", "DATA_PIN", "RUBAN", "STRIP"]},
       objets=[r"Adafruit_NeoPixel\s+\w+\s*\(\s*[^,()]+,\s*(?P<DIN>[^,()]+?)\s*[,)]",
               r"addLeds\s*<\s*\w+\s*,\s*(?P<DIN>[^,>]+?)\s*[,>]"],
       bibliotheque="Adafruit NeoPixel",
       conseils=["Chaque LED tire jusqu'à 60 mA en blanc à fond : 30 LED ≈ 1,8 A. Limite la luminosité "
                 "(setBrightness) et dimensionne l'alimentation.",
                 "Un condensateur de 1000 µF entre +5V et GND, au début du ruban, protège les premières LED.",
                 "Masse commune obligatoire entre le ruban, son alimentation et la carte."],
       dangers=["Ne l'alimente pas par le 5V de la carte au-delà de quelques LED : alimentation séparée."]),

    # ------------------------------------------------------------------ Entrées
    _f("bouton", "Bouton", "Bouton poussoir", "Entrées", ["bouton poussoir", "poussoir", "button", "bp", "touche"],
       "Lu avec la résistance de tirage interne : HIGH au repos, LOW quand on appuie.",
       None, 0,
       [("1", "entree", "Patte 1"), ("2", "masse", "Patte 2 (en diagonale)")],
       detect={"1": ["BOUTON", "BTN", "BUTTON", "BP", "POUSSOIR", "TOUCHE"]},
       conseils=["pinMode(broche, INPUT_PULLUP) : pas besoin de résistance externe.",
                 "Filtre les rebonds dans le code (30 ms environ)."],
       dangers=["Ne déclare jamais la broche du bouton en OUTPUT : appuyer créerait un court-circuit."]),
    _f("pot", "Potentiomètre", "Potentiomètre 10 kΩ", "Entrées", ["potar", "pot", "potentiometre", "bouton rotatif"],
       "Résistance réglable : le curseur donne une tension entre 0 et l'alimentation.",
       (0.0, 30.0), 1,
       [("Extrémité 1", "alim", "Une extrémité"), ("Curseur", "analogique", "Patte du milieu"),
        ("Extrémité 2", "masse", "L'autre extrémité")],
       logique="alim", detect={"Curseur": ["POT", "POTAR", "CONSIGNE", "REGLAGE"]},
       conseils=["Sur une carte 3,3 V, alimente-le en 3,3 V : l'entrée analogique ne doit pas recevoir 5 V."]),
    _f("joystick", "Joystick", "Joystick analogique (KY-023)", "Entrées", ["manette", "ky-023", "ky023", "stick"],
       "Deux potentiomètres (axes X et Y) et un bouton.",
       (3.0, 5.5), 1,
       [("GND", "masse", "Masse"), ("+5V", "alim", "Alimentation"), ("VRx", "analogique", "Axe X"),
        ("VRy", "analogique", "Axe Y"), ("SW", "entree", "Bouton (appui sur le manche)", {"option": True})],
       logique="alim",
       detect={"VRx": ["VRX", "JOY_X", "AXE_X", "JOYX"], "VRy": ["VRY", "JOY_Y", "AXE_Y", "JOYY"],
               "SW": ["JOY_SW", "JOY_BTN", "SW"]},
       conseils=["Le bouton SW n'a pas de résistance de tirage : INPUT_PULLUP.",
                 "Sur une carte 3,3 V, alimente-le en 3,3 V (même raison que le potentiomètre)."]),
    _f("encodeur", "KY-040", "Encodeur rotatif KY-040", "Entrées", ["encodeur", "rotary encoder", "ky040", "molette"],
       "Bouton qui tourne sans fin, avec un clic à l'appui.",
       (3.0, 5.5), 1,
       [("CLK", "entree", "Sortie A"), ("DT", "entree", "Sortie B"), ("SW", "entree", "Bouton", {"option": True}),
        ("+", "alim", "Alimentation"), ("GND", "masse", "Masse")],
       logique="alim", detect={"CLK": ["CLK", "ENC_A", "ENCODEUR_A", "ENCODER_A"], "DT": ["DT", "ENC_B",
                                                                                        "ENCODEUR_B", "ENCODER_B"],
                               "SW": ["ENC_SW", "ENC_BTN", "SW"]},
       conseils=["Branche CLK et DT sur des broches à interruption pour ne rater aucun cran.",
                 "SW n'a pas de résistance de tirage sur le module : INPUT_PULLUP."]),
    _f("clavier", "Clavier 4×4", "Clavier matriciel 4×4", "Entrées", ["keypad", "pavé numérique", "clavier matrice"],
       "16 touches lues par 4 lignes et 4 colonnes.",
       None, 0,
       [("L1", "entree", "Ligne 1"), ("L2", "entree", "Ligne 2"), ("L3", "entree", "Ligne 3"),
        ("L4", "entree", "Ligne 4"), ("C1", "sortie", "Colonne 1"), ("C2", "sortie", "Colonne 2"),
        ("C3", "sortie", "Colonne 3"), ("C4", "sortie", "Colonne 4")],
       tableaux={"rowPins": ["L1", "L2", "L3", "L4"], "colPins": ["C1", "C2", "C3", "C4"]},
       bibliotheque="Keypad",
       conseils=["La bibliothèque Keypad gère le balayage : déclare rowPins et colPins dans l'ordre du connecteur."]),

    # ------------------------------------------------------------------ Capteurs
    _f("ldr", "Photorésistance", "Photorésistance (LDR) + résistance 10 kΩ", "Capteurs",
       ["ldr", "luminosite", "lumiere", "photoresistance", "capteur de lumiere"],
       "Sa résistance baisse à la lumière ; avec une résistance fixe, elle forme un pont diviseur.",
       (0.0, 30.0), 1,
       [("1", "alim", "Patte 1"), ("2", "analogique", "Patte 2 (point milieu)")],
       logique="alim", tirages=[("masse", "2", "10 kΩ")], detect={"2": ["LDR", "LUM", "LUMIERE", "PHOTO", "LIGHT"]},
       conseils=["Plus il y a de lumière, plus la valeur lue est haute avec ce montage."]),
    _f("dht11", "DHT11", "Capteur de température et d'humidité DHT11", "Capteurs",
       ["dht", "humidite", "temperature humidite", "thermometre"],
       "Température 0 à 50 °C (±2 °C), humidité 20 à 90 %. Une mesure par seconde au plus.",
       (3.3, 5.5), 3,
       [("VCC", "alim", "Alimentation"), ("DATA", "donnee", "Données"), ("GND", "masse", "Masse")],
       logique="alim", tirages=_TIRAGE_DATA, detect={"DATA": ["DHT"]},
       objets=[r"\bDHT\s+\w+\s*\(\s*(?P<DATA>[^,()]+?)\s*,\s*DHT11\b"], bibliotheque="DHT sensor library",
       conseils=["Sur un module 3 broches, la résistance de 10 kΩ est déjà sur le module.",
                 "Attends au moins 1 s entre deux lectures."]),
    _f("dht22", "DHT22", "Capteur de température et d'humidité DHT22 (AM2302)", "Capteurs",
       ["am2302", "dht", "humidite", "temperature humidite"],
       "Température −40 à 80 °C (±0,5 °C), humidité 0 à 100 %. Une mesure toutes les 2 s au plus.",
       (3.3, 6.0), 2,
       [("VCC", "alim", "Alimentation"), ("DATA", "donnee", "Données"), ("GND", "masse", "Masse")],
       logique="alim", tirages=_TIRAGE_DATA, detect={"DATA": ["DHT"]},
       objets=[r"\bDHT\s+\w+\s*\(\s*(?P<DATA>[^,()]+?)\s*,\s*(?:DHT22|AM2302)\b"], bibliotheque="DHT sensor library",
       conseils=["Sur un module 3 broches, la résistance de 10 kΩ est déjà sur le module.",
                 "Attends au moins 2 s entre deux lectures."]),
    _f("ds18b20", "DS18B20", "Sonde de température DS18B20", "Capteurs",
       ["sonde temperature", "onewire", "one wire", "dallas", "thermometre etanche"],
       "Température −55 à 125 °C (±0,5 °C), souvent en sonde étanche. Plusieurs sondes sur un seul fil.",
       (3.0, 5.5), 2,
       [("GND", "masse", "Masse (fil noir)"), ("DQ", "donnee", "Données (fil jaune)"),
        ("VDD", "alim", "Alimentation (fil rouge)")],
       logique="alim", tirages=[("alim", "DQ", "4,7 kΩ")],
       detect={"DQ": ["ONE_WIRE", "ONEWIRE", "DS18", "SONDE", "DQ"]},
       objets=[r"\bOneWire\s+\w+\s*\(\s*(?P<DQ>[^,()]+?)\s*\)"], bibliotheque="DallasTemperature",
       conseils=["La résistance de 4,7 kΩ entre DQ et VDD est indispensable (une seule pour toutes les sondes).",
                 "Bibliothèques : OneWire et DallasTemperature."]),
    _f("lm35", "LM35", "Capteur de température LM35", "Capteurs", ["temperature analogique", "lm 35"],
       "Sortie analogique de 10 mV par °C (250 mV à 25 °C).",
       (4.0, 30.0), 1,
       [("+Vs", "alim", "Alimentation (patte gauche, face plate devant)"),
        ("Vout", "analogique", "Sortie (milieu)"), ("GND", "masse", "Masse (droite)")],
       logique=1.5, detect={"Vout": ["LM35", "TEMP", "TEMPERATURE"]},
       conseils=["Il lui faut au moins 4 V : sur une carte 3,3 V, alimente-le par la broche 5V."],
       dangers=["Brancher le LM35 à l'envers le fait chauffer très vite : vérifie la face plate."]),
    _f("tmp36", "TMP36", "Capteur de température TMP36", "Capteurs", ["temperature analogique", "tmp 36"],
       "Sortie analogique : 750 mV à 25 °C, 10 mV par °C.",
       (2.7, 5.5), 1,
       [("+Vs", "alim", "Alimentation (gauche, face plate devant)"), ("Vout", "analogique", "Sortie (milieu)"),
        ("GND", "masse", "Masse (droite)")],
       logique=2.0, detect={"Vout": ["TMP36", "TEMP", "TEMPERATURE"]},
       dangers=["Brancher le TMP36 à l'envers le fait chauffer très vite : vérifie la face plate."]),
    _f("hcsr04", "HC-SR04", "Capteur de distance à ultrasons HC-SR04", "Capteurs",
       ["ultrason", "ultrasons", "sonar", "distance", "telemetre", "hc sr04", "hcsr04"],
       "Mesure une distance de 2 cm à 4 m par l'écho d'une impulsion ultrasonore.",
       (4.5, 5.5), 15,
       [("VCC", "alim", "Alimentation 5 V"), ("Trig", "sortie", "Déclenchement"),
        ("Echo", "entree", "Écho (impulsion de 5 V)"), ("GND", "masse", "Masse")],
       logique=5.0, detect={"Trig": ["TRIG", "TRIGGER", "DECLENCHEUR"], "Echo": ["ECHO"]},
       objets=[r"\bNewPing\s+\w+\s*\(\s*(?P<Trig>[^,()]+?)\s*,\s*(?P<Echo>[^,()]+?)\s*[,)]"],
       conseils=["Sur une carte 3,3 V : pont diviseur sur Echo (1 kΩ côté capteur, 2 kΩ vers GND), ou version "
                 "HC-SR04+ / RCWL-1601 qui fonctionne en 3,3 V."]),
    _f("pir", "PIR HC-SR501", "Détecteur de mouvement PIR HC-SR501", "Capteurs",
       ["pir", "mouvement", "presence", "detecteur de mouvement", "hc-sr501", "hcsr501", "infrarouge passif"],
       "Détecte le passage d'une personne jusqu'à environ 7 m.",
       (4.5, 20.0), 1,
       [("VCC", "alim", "Alimentation"), ("OUT", "entree", "Sortie (3,3 V quand mouvement)"),
        ("GND", "masse", "Masse")],
       logique=3.3, detect={"OUT": ["PIR", "MOUVEMENT", "MOTION", "PRESENCE"]},
       conseils=["Laisse-lui 30 à 60 s pour se stabiliser après la mise sous tension.",
                 "Les deux potentiomètres règlent la sensibilité et la durée de la détection."]),
    _f("sol_capa", "Humidité du sol (capacitif)", "Capteur d'humidité du sol capacitif v1.2", "Capteurs",
       ["humidite du sol", "sol", "arrosage", "moisture", "capacitive soil"],
       "Mesure l'humidité de la terre sans électrode à nu (ne rouille pas).",
       (3.3, 5.5), 5,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation"), ("AOUT", "analogique", "Sortie analogique")],
       logique=3.0, detect={"AOUT": ["SOL", "HUMIDITE", "MOISTURE", "SOIL", "ARROSAGE"]},
       conseils=["Calibre-le : note la valeur dans l'air sec puis dans l'eau, et convertis entre les deux.",
                 "Ne plonge pas la partie électronique (au-dessus du trait) dans la terre."]),
    _f("sol_resistif", "Humidité du sol (résistif)", "Capteur d'humidité du sol résistif (YL-69 / FC-28)",
       "Capteurs", ["humidite du sol", "sol", "yl-69", "fc-28", "hygrometre"],
       "Deux électrodes plantées dans la terre ; la valeur baisse quand la terre est humide.",
       (3.3, 5.0), 5,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"), ("A0", "analogique", "Sortie analogique"),
        ("D0", "entree", "Sortie seuil (réglable)", {"option": True})],
       logique="alim", detect={"A0": ["SOL", "HUMIDITE", "MOISTURE", "SOIL"], "D0": ["SEUIL_SOL"]},
       conseils=["Les électrodes rouillent vite si elles sont alimentées en permanence : alimente le capteur "
                 "seulement pendant la mesure, ou préfère le modèle capacitif."]),
    _f("mq2", "MQ-2", "Capteur de gaz et fumée MQ-2 (module)", "Capteurs",
       ["gaz", "fumee", "mq2", "mq-2", "detecteur de gaz", "mq135", "mq-135"],
       "Détecte fumée, propane, butane, méthane… Donne une tendance, pas une mesure précise.",
       (4.8, 5.2), 150,
       [("VCC", "alim", "Alimentation 5 V (chauffage)"), ("GND", "masse", "Masse"),
        ("AO", "analogique", "Sortie analogique (jusqu'à 5 V)"),
        ("DO", "entree", "Sortie seuil", {"option": True})],
       logique=5.0, detect={"AO": ["MQ", "GAZ", "GAS", "FUMEE", "SMOKE"], "DO": ["SEUIL_GAZ"]},
       conseils=["Sa résistance chauffante tire environ 150 mA : compte-la dans le budget du 5V.",
                 "Laisse-le chauffer quelques minutes avant de lire, et longtemps la toute première fois."],
       dangers=["Il devient chaud au toucher, c'est normal : éloigne-le des matériaux inflammables.",
                "Ce n'est pas un détecteur de sécurité certifié : ne compte pas dessus pour protéger quelqu'un."]),
    _f("hx711", "HX711", "Amplificateur de pesage HX711 (+ capteur de force)", "Capteurs",
       ["balance", "pesage", "load cell", "jauge de contrainte", "poids"],
       "Convertit le très faible signal d'un capteur de force en mesure numérique 24 bits.",
       (2.6, 5.5), 2,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"), ("DT", "entree", "Données (DOUT)"),
        ("SCK", "sortie", "Horloge (pas le SCK du bus SPI)")],
       logique="alim", detect={"DT": ["DOUT", "HX711_DT", "LOADCELL_DOUT", "DT"],
                               "SCK": ["HX711_SCK", "LOADCELL_SCK", "SCK_PIN"]},
       objets=[r"\b\w+\s*\.\s*begin\s*\(\s*(?P<DT>[^,()]+?)\s*,\s*(?P<SCK>[^,()]+?)\s*\)"],
       bibliotheque="HX711",
       conseils=["Les fils du capteur : rouge E+, noir E−, blanc A−, vert A+ (le plus souvent).",
                 "Fais une tare au démarrage, puis calibre avec un poids connu."]),
    _f("ir", "Récepteur IR", "Récepteur infrarouge VS1838B (télécommande)", "Capteurs",
       ["infrarouge", "telecommande", "ir", "vs1838", "tsop"],
       "Reçoit les codes d'une télécommande à 38 kHz.",
       (2.7, 5.5), 1,
       [("OUT", "entree", "Sortie (gauche, face bombée devant)"), ("GND", "masse", "Masse (milieu)"),
        ("VCC", "alim", "Alimentation (droite)")],
       logique="alim", detect={"OUT": ["IR", "RECV", "RECEPTEUR", "IR_PIN"]},
       objets=[r"IrReceiver\s*\.\s*begin\s*\(\s*(?P<OUT>[^,()]+?)\s*[,)]", r"\bIRrecv\s+\w+\s*\(\s*(?P<OUT>[^()]+?)\s*\)"],
       bibliotheque="IRremote",
       conseils=["L'ordre des pattes change selon les modèles et les modules : vérifie le marquage."]),
    _f("hall", "Effet Hall", "Capteur à effet Hall A3144 (aimant)", "Capteurs",
       ["hall", "aimant", "a3144", "capteur magnetique", "tachymetre"],
       "Détecte la présence d'un aimant (sortie tout ou rien).",
       (4.5, 24.0), 4,
       [("VCC", "alim", "Alimentation (gauche, face écrite devant)"), ("GND", "masse", "Masse (milieu)"),
        ("OUT", "entree", "Sortie à collecteur ouvert (droite)")],
       logique=None, detect={"OUT": ["HALL", "AIMANT", "MAGNET"]},
       conseils=["Sortie à collecteur ouvert : INPUT_PULLUP suffit (elle passe à LOW devant l'aimant).",
                 "Il lui faut au moins 4,5 V : sur une carte 3,3 V, alimente-le par la broche 5V ; "
                 "la sortie reste sûre avec INPUT_PULLUP en 3,3 V."]),
    _f("acs712", "ACS712", "Capteur de courant ACS712 (module 5, 20 ou 30 A)", "Capteurs",
       ["courant", "amperemetre", "current sensor", "acs 712"],
       "Mesure un courant continu ou alternatif : la sortie vaut la moitié de l'alimentation à 0 A.",
       (4.5, 5.5), 10,
       [("VCC", "alim", "Alimentation 5 V"), ("OUT", "analogique", "Sortie analogique"), ("GND", "masse", "Masse")],
       logique=5.0, detect={"OUT": ["ACS", "COURANT", "CURRENT", "AMPERE"]},
       conseils=["Sur une carte 3,3 V : pont diviseur sur OUT."],
       dangers=["Ne mesure jamais le 230 V du secteur sur une plaque d'essai : risque d'électrocution mortelle."]),
    _f("ina219", "INA219", "Capteur de courant et tension INA219 (I2C)", "Capteurs",
       ["courant i2c", "wattmetre", "ina 219", "puissance"],
       "Mesure tension, courant et puissance d'une charge en continu (jusqu'à 26 V).",
       (3.0, 5.5), 1,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"), ("SCL", "scl", "Horloge I2C"),
        ("SDA", "sda", "Données I2C")],
       logique="alim", i2c=[0x40, 0x41, 0x44, 0x45], bibliotheque="Adafruit INA219",
       conseils=["La charge à mesurer passe par les bornes VIN+ et VIN− du module.",
                 "Masse commune entre la charge mesurée et la carte."]),
    _f("bmp280", "BMP280", "Capteur de pression et température BMP280 (module 3,3 V)", "Capteurs",
       ["pression", "barometre", "altitude", "bmp 280", "gy-bmp280"],
       "Pression atmosphérique (altitude) et température, en I2C.",
       (1.8, 3.6), 1,
       [("VCC", "alim", "Alimentation 3,3 V"), ("GND", "masse", "Masse"), ("SCL", "scl", "Horloge I2C"),
        ("SDA", "sda", "Données I2C")],
       logique="alim", tolere=3.6, i2c=[0x76, 0x77], bibliotheque="Adafruit BMP280 Library",
       conseils=["Certains modules ont un régulateur et acceptent 5 V (souvent marqués 5V) : vérifie le tien.",
                 "Sur une carte 5 V, un adaptateur de niveau I2C protège le capteur."],
       dangers=["Le module 3,3 V simple ne supporte pas 5 V sur VCC."]),
    _f("bme280", "BME280", "Capteur pression, température et humidité BME280 (module 3,3 V)", "Capteurs",
       ["pression humidite", "station meteo", "bme 280"],
       "Pression, température et humidité en I2C.",
       (1.8, 3.6), 1,
       [("VCC", "alim", "Alimentation 3,3 V"), ("GND", "masse", "Masse"), ("SCL", "scl", "Horloge I2C"),
        ("SDA", "sda", "Données I2C")],
       logique="alim", tolere=3.6, i2c=[0x76, 0x77], bibliotheque="Adafruit BME280 Library",
       conseils=["Certains modules ont un régulateur et acceptent 5 V : vérifie le tien.",
                 "Beaucoup de « BME280 » bon marché sont en fait des BMP280 (sans humidité)."],
       dangers=["Le module 3,3 V simple ne supporte pas 5 V sur VCC."]),
    _f("vl53l0x", "VL53L0X", "Capteur de distance laser VL53L0X (GY-VL53L0XV2)", "Capteurs",
       ["distance laser", "laser", "tof", "temps de vol", "vl53l0x", "vl53l1x", "telemetre laser"],
       "Mesure une distance de 3 cm à 2 m environ avec un laser invisible, en I2C.",
       (2.6, 5.5), 20,
       [("VIN", "alim", "Alimentation (régulateur sur le module)"), ("GND", "masse", "Masse"),
        ("SCL", "scl", "Horloge I2C"), ("SDA", "sda", "Données I2C"),
        ("XSHUT", "sortie", "Extinction (pour changer d'adresse)", {"option": True}),
        ("GPIO1", "entree", "Interruption (mesure prête)", {"option": True})],
       logique=3.3, i2c=[0x29], detect={"XSHUT": ["XSHUT", "SHUT"], "GPIO1": ["VL53_INT", "TOF_INT"]},
       bibliotheque="VL53L0X",
       conseils=["Retire le petit film de protection devant le capteur.",
                 "Plusieurs VL53L0X : ils ont tous l'adresse 0x29 ; éteins-les par XSHUT et change l'adresse de "
                 "chacun au démarrage."],
       dangers=["Laser de classe 1 : sans danger à l'usage normal, mais ne regarde pas dedans avec une loupe."]),
    _f("bh1750", "BH1750", "Capteur de luminosité BH1750 (GY-302)", "Capteurs",
       ["luminosite", "lux", "luxmetre", "lumiere", "bh1750", "gy-302", "eclairement"],
       "Mesure l'éclairement en lux, directement et précisément, en I2C.",
       (3.0, 5.0), 1,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"), ("SCL", "scl", "Horloge I2C"),
        ("SDA", "sda", "Données I2C"), ("ADDR", "libre", "Adresse : GND = 0x23, VCC = 0x5C")],
       logique="alim", i2c=[0x23, 0x5C], bibliotheque="BH1750",
       conseils=["Sur une carte 3,3 V, alimente-le en 3,3 V.",
                 "Deux capteurs sur le même bus : ADDR de l'un à GND (0x23), de l'autre à VCC (0x5C)."]),
    _f("pluie", "Capteur de pluie", "Capteur de pluie FC-37 / YL-83 (plaque + module LM393)", "Capteurs",
       ["pluie", "rain", "goutte", "eau", "fc-37", "yl-83", "detecteur d'eau"],
       "Détecte les gouttes d'eau sur sa plaque : sortie tout ou rien (DO) et analogique (AO).",
       (3.3, 5.0), 5,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"),
        ("DO", "entree", "Sortie tout ou rien (seuil réglé par le potentiomètre)", {"option": True}),
        ("AO", "analogique", "Sortie analogique (plus elle est basse, plus c'est mouillé)", {"option": True})],
       logique="alim", detect={"DO": ["PLUIE_DO", "RAIN_DO", "PLUIE", "RAIN"], "AO": ["PLUIE_AO", "RAIN_AO", "PLUIE", "RAIN"]},
       conseils=["Alimente-le par une broche de sortie seulement pendant la mesure : la plaque se corrode beaucoup "
                 "moins vite.",
                 "Sur une carte 3,3 V, alimente-le en 3,3 V."],
       dangers=["La plaque va dehors, pas le module LM393 : garde-le au sec."]),
    _f("mpu6050", "MPU-6050", "Accéléromètre et gyroscope MPU-6050 (GY-521)", "Capteurs",
       ["accelerometre", "gyroscope", "gy-521", "imu", "inclinaison", "mpu 6050"],
       "Accélération et rotation sur 3 axes, en I2C.",
       (3.3, 5.0), 4,
       [("VCC", "alim", "Alimentation (régulateur sur le module)"), ("GND", "masse", "Masse"),
        ("SCL", "scl", "Horloge I2C"), ("SDA", "sda", "Données I2C"),
        ("INT", "entree", "Interruption (données prêtes)", {"option": True})],
       logique=3.3, i2c=[0x68, 0x69], detect={"INT": ["MPU_INT", "INT_MPU"]},
       bibliotheque="Adafruit MPU6050",
       conseils=["AD0 relié à VCC change l'adresse en 0x69 (utile avec une horloge DS3231, aussi en 0x68)."]),

    # ------------------------------------------------------------------ Écrans
    _f("lcd_i2c", "LCD 16×2 I2C", "Écran LCD 16×2 avec module I2C (PCF8574)", "Écrans et affichage",
       ["lcd", "ecran lcd", "afficheur", "1602", "lcd 1602", "lcd 2004", "pcf8574"],
       "Deux lignes de 16 caractères, pilotées par seulement 2 fils de données.",
       (4.5, 5.5), 25,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation 5 V"), ("SDA", "sda", "Données I2C"),
        ("SCL", "scl", "Horloge I2C")],
       logique="alim", i2c=[0x27, 0x3F], bibliotheque="LiquidCrystal I2C",
       conseils=["Rien ne s'affiche ? Tourne le petit potentiomètre bleu (contraste) et vérifie l'adresse "
                 "(0x27 ou 0x3F).",
                 "Sur une carte 3,3 V, le module tire SDA/SCL vers 5 V : adaptateur de niveau I2C conseillé."]),
    _f("oled", "OLED SSD1306", "Écran OLED 0,96\" SSD1306 (I2C)", "Écrans et affichage",
       ["ecran oled", "oled", "ssd1306", "128x64", "afficheur oled", "sh1106"],
       "Petit écran 128×64 points très lisible, en I2C.",
       (3.3, 5.0), 20,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation"), ("SCL", "scl", "Horloge I2C"),
        ("SDA", "sda", "Données I2C")],
       logique="alim", i2c=[0x3C, 0x3D], bibliotheque="Adafruit SSD1306",
       conseils=["Sur une carte 3,3 V, alimente-le en 3,3 V.",
                 "L'ordre GND/VCC change d'un modèle à l'autre : lis les inscriptions avant de brancher."],
       dangers=["GND et VCC inversés détruisent l'écran : vérifie l'ordre imprimé sur le module."]),
    _f("tm1637", "TM1637", "Afficheur 4 chiffres TM1637", "Écrans et affichage",
       ["7 segments", "sept segments", "afficheur 4 chiffres", "horloge led", "tm 1637"],
       "Quatre chiffres à 7 segments (avec deux-points), pilotés par 2 fils.",
       (3.3, 5.5), 30,
       [("CLK", "sortie", "Horloge"), ("DIO", "donnee", "Données"), ("VCC", "alim", "Alimentation"),
        ("GND", "masse", "Masse")],
       logique="alim", detect={"CLK": ["TM_CLK", "CLK"], "DIO": ["DIO"]},
       objets=[r"\bTM1637Display\s+\w+\s*\(\s*(?P<CLK>[^,()]+?)\s*,\s*(?P<DIO>[^,()]+?)\s*[,)]"],
       bibliotheque="TM1637",
       conseils=["Jusqu'à environ 80 mA tous segments allumés à fond : baisse la luminosité si besoin."]),
    _f("max7219", "MAX7219", "Matrice de LED 8×8 MAX7219", "Écrans et affichage",
       ["matrice led", "matrice", "8x8", "max 7219", "afficheur defilant"],
       "64 LED pilotées par 3 fils ; plusieurs matrices peuvent être chaînées.",
       (4.0, 5.5), 100,
       [("VCC", "alim", "Alimentation 5 V"), ("GND", "masse", "Masse"), ("DIN", "sortie", "Données"),
        ("CS", "sortie", "Sélection"), ("CLK", "sortie", "Horloge")],
       vih=3.5, detect={"DIN": ["DIN"], "CS": ["CS", "LOAD"], "CLK": ["CLK"]},
       objets=[r"\bLedControl\s+\w+\s*(?:=\s*LedControl\s*)?\(\s*(?P<DIN>[^,()]+?)\s*,\s*(?P<CLK>[^,()]+?)\s*,"
               r"\s*(?P<CS>[^,()]+?)\s*[,)]"],
       bibliotheque="LedControl",
       conseils=["Toutes LED allumées à fond, une matrice tire plus de 300 mA : règle l'intensité dans le code.",
                 "Au-delà de 2 matrices, alimentation 5 V séparée (masse commune)."]),

    _f("st7735", "TFT ST7735", "Écran couleur TFT 1,8\" ST7735 (SPI, 128×160)", "Écrans et affichage",
       ["tft", "ecran couleur", "st7735", "1.8 tft", "ecran tft", "128x160"],
       "Petit écran couleur piloté en SPI. Ses broches de signal sont en 3,3 V.",
       (3.3, 5.5), 40,
       [("VCC", "alim", "Alimentation (régulateur 3,3 V sur la plupart des modules)"), ("GND", "masse", "Masse"),
        ("CS", "cs", "Sélection SPI"), ("RESET", "sortie", "Réinitialisation (RST)"),
        ("A0", "sortie", "Données / commande (DC ou A0)"), ("SDA", "mosi", "Données SPI (MOSI, marquée SDA)"),
        ("SCK", "sck", "Horloge SPI"), ("LED", "libre", "Rétroéclairage : au 3,3 V")],
       tolere=3.6, detect={"CS": ["TFT_CS"], "A0": ["TFT_DC", "TFT_A0", "TFT_RS"], "RESET": ["TFT_RST", "TFT_RESET"]},
       objets=[r"\bAdafruit_ST7735\s+\w+\s*(?:=\s*Adafruit_ST7735\s*)?\(\s*(?P<CS>[^,()]+?)\s*,\s*(?P<A0>[^,()]+?)\s*,"
               r"\s*(?P<RESET>[^,()]+?)\s*\)"],
       bibliotheque="Adafruit ST7735 and ST7789 Library",
       conseils=["Le rétroéclairage (LED) se branche sur le 3,3 V ; certains modules acceptent 5 V avec une "
                 "résistance déjà soudée : lis le dos du module.",
                 "Sur une carte 5 V, mets des résistances de 1 kΩ en série (ou un adaptateur de niveau) sur CS, "
                 "RESET, A0, SDA et SCK."],
       dangers=["Des signaux de 5 V sans adaptateur abîment l'écran à la longue."]),
    _f("ili9341", "TFT ILI9341", "Écran couleur TFT 2,4–2,8\" ILI9341 (SPI, 240×320)", "Écrans et affichage",
       ["ili9341", "tft 2.8", "tft 2.4", "ecran 320x240", "ecran tactile", "grand ecran couleur"],
       "Écran couleur plus grand, en SPI, souvent avec un lecteur SD et un tactile au dos. Signaux en 3,3 V.",
       (3.3, 5.5), 80,
       [("VCC", "alim", "Alimentation (régulateur 3,3 V sur le module)"), ("GND", "masse", "Masse"),
        ("CS", "cs", "Sélection SPI"), ("RESET", "sortie", "Réinitialisation"), ("DC", "sortie", "Données / commande"),
        ("SDI", "mosi", "Données SPI (MOSI)"), ("SCK", "sck", "Horloge SPI"),
        ("LED", "libre", "Rétroéclairage : au 3,3 V (ou au 5V via 47 Ω)"),
        ("SDO", "miso", "MISO (lecture de l'écran)", {"option": True})],
       logique=3.3, tolere=3.6, detect={"CS": ["TFT_CS"], "DC": ["TFT_DC"], "RESET": ["TFT_RST", "TFT_RESET"]},
       objets=[r"\bAdafruit_ILI9341\s+\w+\s*(?:=\s*Adafruit_ILI9341\s*)?\(\s*(?P<CS>[^,()]+?)\s*,"
               r"\s*(?P<DC>[^,()]+?)\s*(?:,\s*(?P<RESET>[^,()]+?)\s*)?\)"],
       bibliotheque="Adafruit ILI9341",
       conseils=["Écran gourmand en données : une carte ESP32 l'anime bien plus vite qu'un Uno.",
                 "Sur une carte 5 V, adaptateur de niveau (ou résistances de 1 kΩ en série) sur les signaux."],
       dangers=["Les entrées de l'écran ne supportent pas 5 V : sans adaptateur, il peut être détruit."]),
    _f("epaper", "E-paper", "Écran e-paper (encre électronique) SPI 1,54–2,9\" (GxEPD2)", "Écrans et affichage",
       ["e-paper", "epaper", "e-ink", "eink", "encre electronique", "papier electronique", "gxepd2", "waveshare"],
       "Écran à encre électronique : l'image reste affichée sans courant. Rafraîchissement lent (1 à 2 s). "
       "Signaux en 3,3 V.",
       (3.0, 3.6), 8,
       [("VCC", "alim", "Alimentation 3,3 V"), ("GND", "masse", "Masse"), ("DIN", "mosi", "Données SPI (MOSI)"),
        ("CLK", "sck", "Horloge SPI"), ("CS", "cs", "Sélection SPI"), ("DC", "sortie", "Données / commande"),
        ("RST", "sortie", "Réinitialisation"), ("BUSY", "entree", "Occupé (l'écran se rafraîchit)")],
       logique=3.3, tolere=3.6,
       detect={"CS": ["EPD_CS"], "DC": ["EPD_DC"], "RST": ["EPD_RST", "EPD_RESET"], "BUSY": ["EPD_BUSY", "BUSY"]},
       objets=[r"\bGxEPD2_\d\w*\s*\(\s*(?P<CS>[^,()]+?)\s*,\s*(?P<DC>[^,()]+?)\s*,\s*(?P<RST>[^,()]+?)\s*,"
               r"\s*(?P<BUSY>[^,()]+?)\s*\)"],
       bibliotheque="GxEPD2",
       conseils=["Certains modules (Waveshare à partir de la version 2.1) ont un adaptateur de niveau et "
                 "acceptent 5 V : lis le dos du module avant de choisir le 5V.",
                 "Sur une carte 5 V sans adaptateur sur le module, mets un adaptateur de niveau (ou des "
                 "résistances de 1 kΩ en série) sur DIN, CLK, CS, DC et RST.",
                 "Ne rafraîchis pas l'écran en continu : quelques fois par minute au plus, sinon l'image s'abîme "
                 "(rémanence)."],
       dangers=["Des signaux ou une alimentation de 5 V détruisent un module sans adaptateur de niveau."]),
    # ------------------------------------------------------------------ Moteurs et puissance
    _f("sg90", "Servo SG90", "Servomoteur SG90 (9 g)", "Moteurs et puissance",
       ["servo", "servomoteur", "sg90", "micro servo", "mg90s"],
       "Se positionne à un angle de 0 à 180°.",
       (4.8, 6.0), 250,
       [("Signal", "sortie", "Commande (fil orange ou jaune)"), ("+", "alim", "Alimentation (fil rouge)"),
        ("−", "masse", "Masse (fil marron ou noir)")],
       detect={"Signal": ["SERVO"]}, bibliotheque="Servo",
       conseils=["N'importe quelle broche numérique convient avec la bibliothèque Servo.",
                 "Pics jusqu'à 650 mA quand il force : au-delà d'un servo, alimentation 5 V séparée "
                 "(masse commune)."]),
    _f("mg996r", "Servo MG996R", "Servomoteur MG996R (couple élevé)", "Moteurs et puissance",
       ["gros servo", "servo metal", "mg995", "mg996"],
       "Servo puissant à engrenages métal, 0 à 180°.",
       (4.8, 7.2), 500,
       [("Signal", "sortie", "Commande (fil orange)"), ("+", "alim_ext", "Alimentation (fil rouge)"),
        ("−", "masse", "Masse (fil marron)")],
       detect={"Signal": ["SERVO"]}, bibliotheque="Servo",
       conseils=["Alimentation 5 à 6 V capable de 2,5 A par servo, masse commune avec la carte."],
       dangers=["Ne l'alimente jamais par le 5V de la carte : jusqu'à 2,5 A bloqué, de quoi griller le "
                "régulateur ou le port USB."]),
    _f("l298n", "L298N", "Pont en H L298N (2 moteurs à courant continu)", "Moteurs et puissance",
       ["pont en h", "moteur cc", "moteur dc", "driver moteur", "l298", "moteur", "voiture robot"],
       "Commande le sens et la vitesse de deux moteurs à courant continu.",
       (5.0, 35.0), 0,
       [("+12V", "alim_ext", "Alimentation des moteurs (5 à 35 V)"), ("GND", "masse", "Masse"),
        ("ENA", "pwm", "Vitesse moteur A (retirer le cavalier)"), ("IN1", "sortie", "Sens moteur A"),
        ("IN2", "sortie", "Sens moteur A"), ("IN3", "sortie", "Sens moteur B", {"option": True}),
        ("IN4", "sortie", "Sens moteur B", {"option": True}),
        ("ENB", "pwm", "Vitesse moteur B (retirer le cavalier)", {"option": True})],
       detect={"ENA": ["ENA", "EN_A", "VITESSE_A", "PWM_A"], "IN1": ["IN1"], "IN2": ["IN2"], "IN3": ["IN3"],
               "IN4": ["IN4"], "ENB": ["ENB", "EN_B", "VITESSE_B", "PWM_B"]},
       conseils=["Le L298N fait perdre environ 2 V : compte-les dans le choix de l'alimentation.",
                 "Au-delà de 12 V, retire le cavalier « 5V-EN » et alimente sa logique en 5 V à part.",
                 "Les moteurs se branchent sur les borniers OUT1/OUT2 et OUT3/OUT4."],
       dangers=["Masse commune obligatoire entre l'alimentation des moteurs et la carte.",
                "Ne relie pas la sortie 5 V du L298N au 5V de la carte quand celle-ci est sur USB."]),
    _f("uln2003", "28BYJ-48 + ULN2003", "Moteur pas à pas 28BYJ-48 + carte ULN2003", "Moteurs et puissance",
       ["pas a pas", "stepper", "28byj", "uln2003", "moteur pas a pas"],
       "Petit moteur qui tourne d'un angle précis (environ 2048 pas par tour).",
       (5.0, 5.5), 240,
       [("IN1", "sortie", "Bobine 1"), ("IN2", "sortie", "Bobine 2"), ("IN3", "sortie", "Bobine 3"),
        ("IN4", "sortie", "Bobine 4"), ("+", "alim", "Alimentation 5 V"), ("−", "masse", "Masse")],
       detect={"IN1": ["IN1"], "IN2": ["IN2"], "IN3": ["IN3"], "IN4": ["IN4"]},
       objets=[r"\bStepper\s+\w+\s*\(\s*[^,()]+,\s*(?P<IN1>[^,()]+?)\s*,\s*(?P<IN3>[^,()]+?)\s*,"
               r"\s*(?P<IN2>[^,()]+?)\s*,\s*(?P<IN4>[^,()]+?)\s*\)"],
       bibliotheque="Stepper",
       conseils=["Avec la bibliothèque Stepper, l'ordre est IN1, IN3, IN2, IN4 : Stepper(2048, 8, 10, 9, 11).",
                 "Il consomme environ 240 mA même à l'arrêt : coupe les bobines (digitalWrite LOW) quand il ne "
                 "bouge pas, et alimentation séparée au-delà d'un moteur."]),
    _f("a4988", "A4988", "Driver de moteur pas à pas A4988 (NEMA 17…)", "Moteurs et puissance",
       ["driver pas a pas", "nema17", "nema 17", "drv8825", "imprimante 3d", "stepper driver"],
       "Pilote un moteur pas à pas bipolaire avec 2 fils : un pas par impulsion sur STEP.",
       (8.0, 35.0), 8,
       [("VMOT", "alim_ext", "Alimentation moteur (8 à 35 V)"), ("VDD", "alim", "Alimentation logique", {"plage": (3.0, 5.5)}),
        ("GND", "masse", "Masse"), ("STEP", "sortie", "Un pas par impulsion"), ("DIR", "sortie", "Sens"),
        ("EN", "sortie", "Activation (actif à l'état bas)", {"option": True})],
       detect={"STEP": ["STEP"], "DIR": ["DIR"], "EN": ["EN_PIN", "ENABLE"]},
       objets=[r"\bAccelStepper\s+\w+\s*\(\s*(?:AccelStepper::DRIVER|1)\s*,\s*(?P<STEP>[^,()]+?)\s*,"
               r"\s*(?P<DIR>[^,()]+?)\s*[,)]"],
       bibliotheque="AccelStepper",
       conseils=["Relie SLEEP et RESET ensemble si tu ne les utilises pas.",
                 "Règle le courant maximal avec le potentiomètre (tension Vref) avant de brancher le moteur.",
                 "Condensateur de 100 µF au plus près de VMOT et GND."],
       dangers=["Ne débranche jamais le moteur quand le driver est alimenté : le driver peut griller.",
                "Masse commune entre l'alimentation moteur et la carte."]),
    _f("tip120", "TIP120", "Transistor TIP120 (moteur, pompe, ventilateur, ruban)", "Moteurs et puissance",
       ["transistor", "darlington", "tip 120", "pompe", "ventilateur", "commande de charge"],
       "Commande une charge plus gourmande qu'une broche (jusqu'à environ 1 A sans radiateur).",
       None, 0,
       [("B", "sortie", "Base (gauche, face écrite devant)", {"serie": "1 kΩ"}),
        ("E", "masse", "Émetteur (droite) → GND")],
       detect={"B": ["MOTEUR", "MOTOR", "POMPE", "PUMP", "VENTIL", "FAN", "TRANSISTOR"]},
       conseils=["Le collecteur (milieu) va au − de la charge ; le + de la charge va à son alimentation.",
                 "Pour un moteur, une pompe ou un relais : diode 1N4007 en parallèle sur la charge, bande vers le +.",
                 "Le TIP120 chauffe (chute de 1 à 2 V) : un MOSFET logique (IRLZ44N) chauffe beaucoup moins."],
       dangers=["Sans diode de roue libre, la bobine d'un moteur peut détruire le transistor et la carte."],
       commande_charge=True),
    _f("irlz44n", "MOSFET IRLZ44N", "MOSFET logique IRLZ44N (forte charge)", "Moteurs et puissance",
       ["mosfet", "irlz44n", "irlz44", "transistor mosfet", "commande de puissance"],
       "Commande une charge de plusieurs ampères en continu avec très peu de pertes.",
       None, 0,
       [("G", "sortie", "Grille (gauche, face écrite devant)", {"serie": "220 Ω"}),
        ("S", "masse", "Source (droite) → GND")],
       tirages=[("masse", "G", "10 kΩ")],
       detect={"G": ["MOSFET", "MOTEUR", "MOTOR", "POMPE", "PUMP", "VENTIL", "FAN", "GATE"]},
       conseils=["Le drain (milieu) va au − de la charge ; le + de la charge va à son alimentation.",
                 "La résistance de 10 kΩ vers GND garde le MOSFET bloqué pendant le démarrage de la carte.",
                 "En 3,3 V il conduit moins bien qu'en 5 V : vérifie qu'il ne chauffe pas."],
       dangers=["Diode de roue libre obligatoire pour toute charge à bobine (moteur, relais, électrovanne)."],
       commande_charge=True),
    _f("mosfet_module", "Module MOSFET", "Module MOSFET de puissance (D4184 / IRF520)", "Moteurs et puissance",
       ["module mosfet", "d4184", "aod4184", "irf520", "mosfet module", "variateur"],
       "Petit module tout prêt pour commander une charge en continu (pompe, ruban LED, ventilateur…).",
       None, 0,
       [("SIG", "sortie", "Commande (SIG, IN ou PWM)"), ("GND", "masse", "Masse (côté commande)")],
       detect={"SIG": ["MOSFET", "MOTEUR", "MOTOR", "POMPE", "PUMP", "VENTIL", "FAN", "RUBAN", "STRIP"]},
       conseils=["La charge se branche sur V+ / V− du module, son alimentation sur VIN / GND du bornier.",
                 "Préfère un module à double MOSFET D4184 : l'IRF520 conduit mal sous 5 V et presque pas en 3,3 V "
                 "(il chauffe et la charge reste faible).",
                 "Une broche PWM (~) permet de faire varier la vitesse ou la luminosité."],
       dangers=["Diode de roue libre obligatoire pour toute charge à bobine (moteur, pompe, électrovanne) si le "
                "module n'en a pas.",
                "Masse commune entre l'alimentation de la charge et la carte."],
       commande_charge=True),
    _f("relais", "Relais 5 V", "Module relais 1 voie 5 V", "Moteurs et puissance",
       ["relais", "relay", "interrupteur commande", "module relais"],
       "Interrupteur commandé : sépare la carte du circuit qu'il allume.",
       (4.5, 5.5), 75,
       [("VCC", "alim", "Alimentation 5 V (bobine)"), ("GND", "masse", "Masse"),
        ("IN", "sortie", "Commande (souvent active à l'état bas)")],
       detect={"IN": ["RELAIS", "RELAY"]},
       conseils=["Beaucoup de modules s'activent quand IN est à LOW : vérifie le tien avant de câbler la charge.",
                 "Sur une carte 3,3 V, choisis un module « 3,3 V » ou à optocoupleur compatible.",
                 "La charge se branche sur COM et NO (ouvert au repos) ou NC (fermé au repos)."],
       dangers=["Le 230 V du secteur peut tuer : jamais sur une plaque d'essai, toujours dans un boîtier "
                "fermé, câblé par quelqu'un de qualifié, appareil débranché pendant le câblage."]),

    # ------------------------------------------------------------------ Communication
    _f("lora", "LoRa SX1278", "Module radio LoRa SX1276/SX1278 (Ra-02, RFM95)", "Communication",
       ["lora", "sx1278", "sx1276", "rfm95", "ra-02", "ra02", "radio longue portee", "433 mhz", "868 mhz"],
       "Radio longue portée (plusieurs kilomètres) à faible débit, en SPI. Module 3,3 V uniquement.",
       (1.8, 3.7), 120,
       [("3.3V", "alim", "Alimentation 3,3 V"), ("GND", "masse", "Masse"), ("NSS", "cs", "Sélection SPI"),
        ("MOSI", "mosi", "MOSI"), ("MISO", "miso", "MISO"), ("SCK", "sck", "Horloge SPI"),
        ("RST", "sortie", "Réinitialisation"), ("DIO0", "entree", "Interruption (paquet reçu ou envoyé)")],
       logique=3.3, tolere=3.6, detect={"NSS": ["LORA_SS", "LORA_CS", "LORA_NSS", "NSS"],
                                        "RST": ["LORA_RST", "LORA_RESET"], "DIO0": ["LORA_DIO0", "DIO0", "LORA_IRQ"]},
       objets=[r"\bLoRa\s*\.\s*setPins\s*\(\s*(?P<NSS>[^,()]+?)\s*,\s*(?P<RST>[^,()]+?)\s*,\s*(?P<DIO0>[^,()]+?)\s*\)"],
       bibliotheque="LoRa",
       conseils=["Choisis la fréquence autorisée chez toi : 868 MHz en Europe (433 MHz aussi, puissance limitée).",
                 "Pics de 120 mA en émission : la broche 3,3 V d'un Uno ou d'un Nano ne suffit pas, prends un "
                 "régulateur 3,3 V séparé (masse commune).",
                 "Sur une carte 5 V, adaptateur de niveau sur NSS, MOSI, SCK et RST."],
       dangers=["5 V sur l'alimentation ou sur les signaux détruit le module.",
                "N'émets jamais sans antenne branchée : l'étage d'émission peut griller."]),
    _f("esp01", "ESP-01", "Module Wi-Fi ESP-01 (ESP8266, commandes AT)", "Communication",
       ["esp-01", "esp01", "esp 01", "wifi", "module wifi", "esp8266 at"],
       "Donne le Wi-Fi à une carte Arduino par une liaison série. Module 3,3 V uniquement.",
       (3.0, 3.6), 170,
       [("3V3", "alim", "Alimentation 3,3 V"), ("GND", "masse", "Masse"), ("TX", "tx", "Émission du module"),
        ("RX", "rx", "Réception du module (3,3 V)")],
       logique=3.3, tolere=3.6, objets=[_SERIE_LOG], noms_objets=["ESP", "WIFI", "WLAN"],
       conseils=["Relie aussi EN (CH_PD) au 3,3 V, sinon le module reste éteint.",
                 "Pics de 300 mA en Wi-Fi : régulateur 3,3 V séparé (AMS1117) et condensateur de 100 µF.",
                 "Sur une carte 5 V : pont diviseur sur RX (1 kΩ depuis la carte, 2 kΩ vers GND)."],
       dangers=["5 V sur 3V3 détruit le module.",
                "La broche 3,3 V d'un Uno (50 mA environ) ne peut pas l'alimenter : elle chauffe et le module "
                "redémarre sans cesse."]),
    _f("nrf24", "nRF24L01", "Module radio nRF24L01 (2,4 GHz, antenne imprimée)", "Communication",
       ["nrf24", "nrf24l01", "nrf", "rf24", "radio 2.4", "2,4 ghz", "radio"],
       "Radio 2,4 GHz à courte portée (environ 50 m) entre deux cartes, en SPI. Alimentation 3,3 V uniquement "
       "(ses entrées de signal supportent 5 V).",
       (1.9, 3.6), 14,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation 3,3 V"), ("CE", "sortie", "Active l'émission ou la "
        "réception"), ("CSN", "cs", "Sélection SPI"), ("SCK", "sck", "Horloge SPI"), ("MOSI", "mosi", "MOSI"),
        ("MISO", "miso", "MISO"), ("IRQ", "entree", "Interruption (facultative)", {"option": True})],
       logique=3.3, tolere=5.25, condensateur="10 µF",
       detect={"CE": ["CE_PIN", "RF_CE", "NRF_CE", "RADIO_CE"], "CSN": ["CSN_PIN", "CS_PIN", "RF_CSN", "NRF_CSN",
                                                                         "RADIO_CSN"], "IRQ": ["IRQ_PIN", "NRF_IRQ"]},
       objets=[r"\bRF24\s+\w+\s*\(\s*(?P<CE>[^,()]+?)\s*,\s*(?P<CSN>[^,()]+?)\s*[,)]"],
       bibliotheque="RF24",
       conseils=["Soude ou pique un condensateur de 10 µF (ou plus) entre VCC et GND, au plus près du module : "
                 "sans lui, la radio perd des messages ou ne démarre pas.",
                 "MISO du module sort en 3,3 V : une carte 5 V le lit correctement."],
       dangers=["5 V sur VCC détruit le module : branche-le sur le 3,3 V."]),
    _f("nrf24_pa", "nRF24L01 PA/LNA", "Module radio nRF24L01+ PA/LNA (antenne externe, longue portée)",
       "Communication",
       ["nrf24 pa", "nrf24l01 pa lna", "pa lna", "nrf24 antenne", "nrf24 longue portee", "e01-ml01dp5"],
       "Version amplifiée du nRF24L01 (jusqu'à 1 km) avec antenne externe. Alimentation 3,3 V uniquement, "
       "pics de courant importants en émission.",
       (3.0, 3.6), 115,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation 3,3 V"), ("CE", "sortie", "Active l'émission ou la "
        "réception"), ("CSN", "cs", "Sélection SPI"), ("SCK", "sck", "Horloge SPI"), ("MOSI", "mosi", "MOSI"),
        ("MISO", "miso", "MISO"), ("IRQ", "entree", "Interruption (facultative)", {"option": True})],
       logique=3.3, tolere=5.25, condensateur="10 µF",
       detect={"CE": ["CE_PIN", "RF_CE", "NRF_CE", "RADIO_CE"], "CSN": ["CSN_PIN", "CS_PIN", "RF_CSN", "NRF_CSN",
                                                                         "RADIO_CSN"], "IRQ": ["IRQ_PIN", "NRF_IRQ"]},
       objets=[r"\bRF24\s+\w+\s*\(\s*(?P<CE>[^,()]+?)\s*,\s*(?P<CSN>[^,()]+?)\s*[,)]"],
       bibliotheque="RF24",
       conseils=["Pics de plus de 100 mA en émission : la broche 3,3 V d'un Uno ou d'un Nano (50 mA environ) ne "
                 "suffit pas. Prends un régulateur 3,3 V séparé (AMS1117 ou adaptateur nRF24 à régulateur), masse "
                 "commune.",
                 "Condensateur de 10 µF (ou 100 µF) entre VCC et GND, au plus près du module.",
                 "Pour les essais sur un bureau, règle la puissance au minimum : radio.setPALevel(RF24_PA_MIN)."],
       dangers=["5 V sur VCC détruit le module.",
                "N'émets jamais sans l'antenne vissée : l'amplificateur peut griller."]),
    _f("hc05", "HC-05", "Module Bluetooth HC-05 / HC-06", "Communication",
       ["bluetooth", "hc-06", "hc06", "hc 05", "serie sans fil"],
       "Liaison série sans fil avec un téléphone ou un PC (Bluetooth classique, pas BLE).",
       (3.6, 6.0), 40,
       [("VCC", "alim", "Alimentation"), ("GND", "masse", "Masse"), ("TXD", "tx", "Émission du module"),
        ("RXD", "rx", "Réception du module (3,3 V)")],
       logique=3.3, tolere=3.6, objets=[_SERIE_LOG], noms_objets=["BT", "BLUE", "HC05", "HC06"],
       detect={"TXD": ["BT_RX"], "RXD": ["BT_TX"]},
       conseils=["Utilise SoftwareSerial sur deux autres broches, pas 0 et 1 (réservées au téléversement).",
                 "Sur une carte 5 V : pont diviseur sur RXD (1 kΩ depuis la carte, 2 kΩ vers GND)."]),
    _f("gps", "GPS NEO-6M", "Module GPS NEO-6M (GY-GPS6MV2)", "Communication",
       ["gps", "neo-6m", "neo6m", "position", "localisation"],
       "Position, vitesse et heure par satellite, en liaison série (9600 bauds).",
       (3.3, 5.0), 45,
       [("VCC", "alim", "Alimentation"), ("RX", "rx", "Réception du module (3,3 V)"),
        ("TX", "tx", "Émission du module"), ("GND", "masse", "Masse")],
       logique=3.3, tolere=3.6, objets=[_SERIE_LOG], noms_objets=["GPS"], bibliotheque="TinyGPSPlus",
       conseils=["Premier calage à l'extérieur, ciel dégagé : plusieurs minutes la première fois.",
                 "Souvent seul TX du module est utile (lecture) ; RX sert à le configurer."]),
    _f("dfplayer", "DFPlayer Mini", "Lecteur MP3 DFPlayer Mini", "Communication",
       ["mp3", "son", "audio", "lecteur mp3", "dfplayer", "musique"],
       "Lit des fichiers MP3 d'une carte microSD sur un petit haut-parleur (3 W au plus).",
       (3.2, 5.0), 20,
       [("VCC", "alim", "Alimentation"), ("RX", "rx", "Réception du module", {"serie": "1 kΩ"}),
        ("TX", "tx", "Émission du module"), ("GND", "masse", "Masse")],
       logique=3.3, tolere=3.6, objets=[_SERIE_LOG], noms_objets=["MP3", "DF", "PLAYER", "AUDIO", "SON"],
       bibliotheque="DFRobotDFPlayerMini",
       conseils=["Le haut-parleur (8 Ω, 3 W max) se branche entre SPK1 et SPK2, jamais à la masse.",
                 "Volume fort = pics de courant : condensateur de 100 µF près de VCC, ou alimentation séparée."]),
    _f("rc522", "RFID RC522", "Lecteur RFID RC522 (13,56 MHz)", "Communication",
       ["rfid", "nfc", "badge", "rc522", "mfrc522", "carte sans contact"],
       "Lit les badges et cartes sans contact (MIFARE), en SPI.",
       (2.5, 3.6), 26,
       [("SDA", "cs", "Sélection SPI (marquée SDA)"), ("SCK", "sck", "Horloge SPI"), ("MOSI", "mosi", "MOSI"),
        ("MISO", "miso", "MISO"), ("RST", "sortie", "Réinitialisation"), ("GND", "masse", "Masse"),
        ("3.3V", "alim", "Alimentation 3,3 V")],
       logique=3.3, tolere=3.6, detect={"SDA": ["SS_PIN", "SDA_PIN", "RFID_SS", "RC522_SS"],
                                        "RST": ["RST_PIN", "RFID_RST", "RC522_RST"]},
       objets=[r"\bMFRC522\s+\w+\s*\(\s*(?P<SDA>[^,()]+?)\s*,\s*(?P<RST>[^,()]+?)\s*\)"], bibliotheque="MFRC522",
       conseils=["Sur une carte 5 V, un adaptateur de niveau sur SDA, SCK, MOSI et RST protège le module."],
       dangers=["Alimente-le en 3,3 V uniquement : 5 V sur la broche 3.3V le détruit."]),
    _f("sd", "Lecteur microSD", "Module lecteur de carte microSD (SPI, avec régulateur)", "Stockage et horloge",
       ["carte sd", "micro sd", "microsd", "sd card", "enregistreur", "datalogger"],
       "Enregistre des mesures dans des fichiers lisibles sur un PC.",
       (4.5, 5.5), 100,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation 5 V (régulateur sur le module)"),
        ("MISO", "miso", "MISO"), ("MOSI", "mosi", "MOSI"), ("SCK", "sck", "Horloge SPI"), ("CS", "cs", "Sélection")],
       logique=3.3, tolere=5.5, detect={"CS": ["SD_CS", "CHIP_SELECT", "CS_SD", "SD_PIN"]},
       objets=[r"\bSD\s*\.\s*begin\s*\(\s*(?P<CS>[^,()]+?)\s*[,)]"], bibliotheque="SD",
       conseils=["Carte formatée en FAT32. Pics de 100 mA et plus à l'écriture.",
                 "Sur une carte 3,3 V, prends un module sans régulateur alimenté en 3,3 V."]),
    _f("ds3231", "RTC DS3231", "Horloge temps réel DS3231 (module ZS-042)", "Stockage et horloge",
       ["horloge", "rtc", "heure", "date", "ds 3231", "zs-042", "ds1307"],
       "Garde l'heure et la date, même carte éteinte, grâce à sa pile.",
       (2.3, 5.5), 1,
       [("GND", "masse", "Masse"), ("VCC", "alim", "Alimentation"), ("SDA", "sda", "Données I2C"),
        ("SCL", "scl", "Horloge I2C")],
       logique="alim", i2c=[0x68, 0x57], bibliotheque="RTClib",
       conseils=["Adresse 0x68, comme le MPU-6050 : passe ce dernier en 0x69 (AD0 à VCC) si tu as les deux."],
       dangers=["Le module ZS-042 recharge sa pile : avec une pile CR2032 (non rechargeable), retire la "
                "résistance ou la diode de charge, ou mets une LIR2032, sinon la pile peut gonfler."]),

    # ------------------------------------------------------------------ Alimentation (sources : sortie_v en V)
    _f("lipo", "Accu LiPo", "Accu lithium-polymère 1S (3,7 V)", "Alimentation",
       ["lipo", "li-po", "batterie lipo", "accu lipo", "batterie 3.7v", "batterie 3,7 v", "li-ion", "lithium"],
       "Batterie rechargeable plate : 4,2 V chargée, 3,7 V en moyenne, vide vers 3,0 V.",
       None, 0,
       [("+", "source", "Pôle + (fil rouge)"), ("−", "masse", "Pôle − (fil noir)")],
       sortie_v=(3.0, 4.2),
       conseils=["Recharge-la avec un module de charge lithium (TP4056), jamais avec une alimentation de labo "
                 "ou un chargeur pour piles.",
                 "Pour une carte 5 V, passe par un élévateur MT3608 réglé sur 5 V ; pour un ESP32, par un "
                 "régulateur 3,3 V à faible chute (HT7333, MCP1700)."],
       dangers=["Un court-circuit entre + et − peut la faire gonfler ou prendre feu : isole les fils dénudés.",
                "Ne la vide pas sous 3,0 V et ne la charge pas au-delà de 4,2 V. Jette-la si elle gonfle.",
                "4,2 V sur la broche 3,3 V d'un ESP détruit la puce."]),
    _f("accu_18650", "Accu 18650", "Accu lithium-ion 18650 (3,7 V)", "Alimentation",
       ["18650", "accu 18650", "pile 18650", "batterie 18650", "li-ion 18650"],
       "Accu cylindrique lithium-ion : 4,2 V chargé, 3,0 V vide, courant élevé.",
       None, 0,
       [("+", "source", "Pôle + (côté bouton)"), ("−", "masse", "Pôle − (côté plat)")],
       sortie_v=(3.0, 4.2),
       conseils=["Prends un accu « protégé » (circuit de protection dans l'emballage) ou un module de charge "
                 "avec protection DW01.",
                 "Utilise un support à ressort : ne soude jamais directement sur un accu."],
       dangers=["Un 18650 peut fournir plus de 10 A en court-circuit : les fils fondent et l'accu peut "
                "prendre feu. Isole tout.",
                "4,2 V sur la broche 3,3 V d'un ESP détruit la puce."]),
    _f("piles_aa", "4 piles AA", "Boîtier de 4 piles AA (6 V)", "Alimentation",
       ["piles", "pile aa", "4 piles", "boitier piles", "bloc piles", "piles aa", "6v"],
       "Quatre piles alcalines en série : 6,4 V neuves, 6 V en moyenne, 4 V usées.",
       None, 0,
       [("+", "source", "Fil rouge (+)"), ("−", "masse", "Fil noir (−)")],
       sortie_v=(4.0, 6.4),
       conseils=["Idéal pour des servos (alimentation externe, masse commune avec la carte).",
                 "Pour alimenter un Uno, branche-le sur Vin : 6 V, c'est juste sous les 7 V conseillés."],
       dangers=["Jamais sur la broche 5V : 6,4 V de piles neuves dépassent ce qu'elle supporte (5,5 V)."]),
    _f("pile_9v", "Pile 9 V", "Pile 9 V (6LR61) avec son clip", "Alimentation",
       ["pile 9v", "9v", "pile 9 v", "6lr61", "clip 9v"],
       "Pile rectangulaire : 9,6 V neuve, 7 V usée. Petite capacité.",
       None, 0,
       [("+", "source", "Fil rouge (+)"), ("−", "masse", "Fil noir (−)")],
       sortie_v=(7.0, 9.6),
       conseils=["Branche-la sur Vin ou le jack, jamais sur 5V ou 3,3 V.",
                 "Elle se vide en quelques heures avec un servo ou un module Wi-Fi : préfère 6 piles AA ou un bloc "
                 "secteur."],
       dangers=["9 V sur la broche 5V ou 3,3 V détruit la carte."]),
    _f("tp4056", "TP4056 (protégé)", "Module de charge lithium TP4056 avec protection (DW01, 6 broches)",
       "Alimentation",
       ["tp4056", "chargeur lipo", "module de charge", "chargeur 18650", "dw01", "charge batterie"],
       "Recharge un accu LiPo ou 18650 par USB et le protège : coupure sous 2,5 V, surcharge, court-circuit.",
       None, 0,
       [("IN+", "libre", "Entrée 5 V (ou prise USB du module)"), ("B+", "libre", "+ de l'accu"),
        ("OUT+", "source", "Sortie protégée vers le circuit"), ("OUT−", "masse", "Masse de la sortie")],
       sortie_v=(2.5, 4.2),
       conseils=["Le circuit se branche sur OUT+ / OUT−, l'accu sur B+ / B−.",
                 "Courant de charge réglé à 1 A par la résistance RPROG (1,2 kΩ) : pour une petite LiPo (moins "
                 "de 1000 mAh), remplace-la (3,3 kΩ ≈ 400 mA).",
                 "Voyant rouge : en charge ; bleu ou vert : chargé."],
       dangers=["Une seule cellule (3,7 V) à la fois : jamais deux accus en série sur ce module.",
                "Le module chauffe à 1 A : ne le colle pas contre l'accu."]),
    _f("tp4056_nu", "TP4056 (sans protection)", "Module de charge TP4056 sans protection (4 broches)",
       "Alimentation",
       ["tp4056 sans protection", "tp4056 nu", "tp4056 4 broches", "chargeur lipo simple"],
       "Recharge un accu LiPo ou 18650 par USB, mais ne le protège pas contre la décharge profonde.",
       None, 0,
       [("IN+", "libre", "Entrée 5 V (ou prise USB du module)"), ("B+", "source", "+ de l'accu (et du circuit)"),
        ("B−", "masse", "− de l'accu")],
       sortie_v=(2.5, 4.2),
       remarque=("attention", "TP4056 sans protection : rien ne coupe l'accu quand il est vide. Vidé sous 2,5 V, "
                              "il s'abîme et peut gonfler ou chauffer à la recharge. Utilise un accu « protégé », "
                              "ou la version à 6 broches avec la puce DW01 (sorties OUT+ / OUT−)."),
       conseils=["Courant de charge réglé à 1 A par la résistance RPROG (1,2 kΩ) : trop pour une petite LiPo."],
       dangers=["Aucune protection contre la décharge profonde ni le court-circuit de l'accu."]),
    _f("mt3608", "Élévateur MT3608", "Convertisseur élévateur MT3608 (sortie réglable 5 à 28 V)", "Alimentation",
       ["mt3608", "elevateur", "élévateur", "boost", "step up", "convertisseur elevateur", "survolteur"],
       "Monte la tension d'un accu (3,7 V) à 5 V ou plus. La sortie se règle avec la petite vis du potentiomètre.",
       None, 0,
       [("VIN+", "libre", "Entrée + (accu, 2 à 24 V)"), ("VOUT+", "source", "Sortie + réglée"),
        ("GND", "masse", "Masse commune (VIN− / VOUT−)")],
       reglable=True,
       conseils=["Règle la sortie au multimètre AVANT de brancher la carte : le module arrive souvent réglé bien "
                 "au-dessus de 5 V.",
                 "Plusieurs tours de vis sont parfois nécessaires avant que la tension bouge.",
                 "2 A au plus en pointe ; en continu, reste vers 1 A."],
       dangers=["La sortie est toujours plus haute que l'entrée : il ne peut pas baisser une tension.",
                "Mal réglé, il peut sortir plus de 20 V et détruire tout ce qui est branché."]),
    _f("lm2596", "Abaisseur LM2596", "Convertisseur abaisseur LM2596 (sortie réglable 1,25 à 35 V)", "Alimentation",
       ["lm2596", "abaisseur", "buck", "step down", "convertisseur abaisseur", "regulateur reglable"],
       "Baisse la tension d'un bloc 12 V ou d'une batterie à 5 V (ou autre), avec peu de pertes. La sortie se règle "
       "avec la vis du potentiomètre bleu.",
       None, 0,
       [("IN+", "libre", "Entrée + (4,5 à 40 V)"), ("OUT+", "source", "Sortie + réglée"),
        ("GND", "masse", "Masse commune (IN− / OUT−)")],
       reglable=True,
       conseils=["Règle la sortie au multimètre AVANT de brancher la carte : tant qu'il n'est pas réglé, il peut "
                 "laisser passer presque toute la tension d'entrée.",
                 "L'entrée doit dépasser la sortie d'au moins 1,5 V.",
                 "3 A en pointe ; au-delà de 2 A en continu, ajoute un radiateur."],
       dangers=["Ne l'inverse pas : l'entrée est marquée IN, la sortie OUT."]),
]

PAR_ID = {f["id"]: f for f in CATALOGUE}


# ==========================================================================
# Recherche par nom
# ==========================================================================
def normaliser(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("×", "x")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _cles(f) -> list[str]:
    return [normaliser(x) for x in [f["id"], f["court"], f["nom"], *f["alias"]]]


def chercher(texte: str, n: int = 8) -> list[tuple[int, dict]]:
    """Fiches les plus proches du nom tapé, avec un score (100 = nom exact)."""
    q = normaliser(texte)
    if not q:
        return []
    compact = q.replace(" ", "")
    res = []
    for f in CATALOGUE:
        cles = _cles(f)
        score = 0
        for c in cles:
            if q == c or compact == c.replace(" ", ""):
                score = max(score, 100)
            elif c.startswith(q) or c.replace(" ", "").startswith(compact):
                score = max(score, 85)
            elif all(m in c for m in q.split()):
                score = max(score, 70)
            elif len(compact) >= 3 and compact in c.replace(" ", ""):
                score = max(score, 60)
            else:
                score = max(score, int(55 * difflib.SequenceMatcher(None, compact, c.replace(" ", "")).ratio()))
        if score >= 40:
            res.append((score, f))
    res.sort(key=lambda sf: (-sf[0], sf[1]["court"]))
    return res[:n]


def trouver(texte: str) -> dict | None:
    """La fiche si le nom est sans ambiguïté (score ≥ 85 et nettement devant la suivante)."""
    res = chercher(texte, 2)
    if res and res[0][0] >= 85 and (len(res) == 1 or res[0][0] > res[1][0]):
        return res[0][1]
    return None


# ==========================================================================
# Fiches générées par Claude : on ne garde que des champs connus, bornés
# ==========================================================================
def _txt(v, n=300) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _volt(v, lo=0.0, hi=60.0):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def valider_fiche(d: dict) -> dict:
    """Fiche propre à partir du JSON proposé par Claude ; ValueError si elle est inutilisable."""
    if not isinstance(d, dict):
        raise ValueError("réponse inattendue")
    broches, vus = [], set()
    for b in (d.get("broches") or [])[:24]:
        if isinstance(b, dict):
            nom, role, desc = b.get("nom"), b.get("role"), b.get("description")
        elif isinstance(b, (list, tuple)) and len(b) >= 2:
            nom, role, desc = b[0], b[1], b[2] if len(b) > 2 else ""
        else:
            continue
        nom = _txt(nom, 16).replace(".", "·")
        role = role if role in ROLES else "libre"
        if not nom or nom in vus:
            continue
        vus.add(nom)
        broches.append({"nom": nom, "role": role, "description": _txt(desc, 120)})
    if not broches:
        raise ValueError("aucune broche décrite")
    alim = d.get("alim")
    if isinstance(alim, (list, tuple)) and len(alim) == 2:
        a, b = _volt(alim[0]), _volt(alim[1])
        alim = (a, b) if a is not None and b is not None and a <= b else None
    else:
        alim = None
    logique = d.get("logique")
    logique = "alim" if logique == "alim" else _volt(logique, 0, 24)
    tolere = d.get("tolere")
    tolere = "alim" if tolere == "alim" else _volt(tolere, 0, 24)
    nom = _txt(d.get("nom"), 80) or "Composant"
    i2c = [int(x) for x in (d.get("i2c") or []) if isinstance(x, int) and 0x03 <= x <= 0x77][:8]
    courant = _volt(d.get("courant"), 0, 5000)
    return _f("ia_" + re.sub(r"[^a-z0-9]+", "_", normaliser(nom))[:30], _txt(d.get("court"), 24) or nom[:24], nom,
              d.get("categorie") if d.get("categorie") in CATEGORIES else "Capteurs", [],
              _txt(d.get("description"), 300), alim, int(courant or 0),
              [(b["nom"], b["role"], b["description"]) for b in broches],
              logique=logique, tolere=tolere if tolere is not None else "alim", i2c=i2c,
              conseils=[_txt(x) for x in (d.get("conseils") or [])[:8] if _txt(x)],
              dangers=[_txt(x) for x in (d.get("dangers") or [])[:6] if _txt(x)], source="claude")


SYSTEME_FICHE = """Tu rédiges la fiche de branchement d'un composant électronique pour une carte Arduino ou ESP, \
en français. Réponds UNIQUEMENT par un objet JSON, sans texte autour, de la forme :
{"nom": "nom complet", "court": "nom court", "categorie": une de %s,
 "description": "une phrase", "alim": [tension min, tension max] en volts ou null,
 "courant": consommation typique en mA, "logique": tension (V) des signaux que le composant envoie à la carte, \
"alim" si c'est sa tension d'alimentation, ou null,
 "tolere": tension max (V) acceptée sur ses entrées de signal, ou "alim",
 "i2c": [adresses I2C en entiers] ou [],
 "broches": [{"nom": "VCC", "role": un de %s, "description": "…"}],
 "conseils": ["…"], "dangers": ["…"]}
Rôles vus depuis la carte : "sortie" = la carte commande la broche, "entree" = la carte lit un signal \
numérique, "analogique" = lecture analogique, "tx" = sortie série du module, "rx" = entrée série du module, \
"alim_ext" = doit être alimenté à part, "libre" = ne va pas à la carte.
Sois prudent et exact : si tu n'es pas sûr d'une valeur, mets null et dis-le dans les conseils. Signale \
toujours les risques (tension, courant, secteur, chaleur). Si ce nom ne correspond à aucun composant \
électronique connu, réponds {"erreur": "inconnu"}.""" % (CATEGORIES, list(ROLES))
