"""Aide au montage électrique : schémas de branchement, analyse des broches du projet, calcul de résistance.

Tout est pensé pour protéger la carte, le PC et les composants : chaque montage liste ses risques,
et l'analyse des broches signale les conflits avant le téléversement.
"""
import math
import re

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
                               QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from . import theme as themes

# ==========================================================================
# Catalogue des montages
# --------------------------------------------------------------------------
# Broches de la carte : "5V", "3V3", "GND", "D2"…"D13", "A0"…"A5".
# Alimentation externe : "EXT+" et "EXT-".
# Composant : "id.broche". Liaison : (de, vers, via) ; via = résistance en série ou None.
# ==========================================================================
MONTAGES = [
    {
        "id": "led", "titre": "LED + résistance", "categorie": "Sorties",
        "description": "Allumer une LED depuis une broche numérique. La résistance limite le courant : "
                       "sans elle, la LED et la broche peuvent être détruites.",
        "composants": [{"id": "led", "nom": "LED", "broches": [("A", "Anode + (patte longue)"),
                                                                ("K", "Cathode − (patte courte, côté plat)")]}],
        "liaisons": [("D9", "led.A", "220 Ω"), ("GND", "led.K", None)],
        "materiel": ["1 LED 5 mm", "1 résistance 220 Ω (rouge-rouge-marron) — 150 à 330 Ω conviennent", "2 fils"],
        "avertissements": ["Jamais de LED sans résistance : le courant n'est plus limité.",
                           "Reste sous 20 mA par broche (40 mA = maximum absolu) et 200 mA pour toute la carte.",
                           "Sens de la LED : la patte longue va vers la broche, la courte vers GND."],
        "code": """const uint8_t PIN_LED = 9;  // PWM: brightness can be dimmed

void setup() {
  pinMode(PIN_LED, OUTPUT);
}

void loop() {
  for (int v = 0; v <= 255; v++) { analogWrite(PIN_LED, v); delay(4); }
  for (int v = 255; v >= 0; v--) { analogWrite(PIN_LED, v); delay(4); }
}
"""},
    {
        "id": "bouton", "titre": "Bouton poussoir (pull-up interne)", "categorie": "Entrées",
        "description": "Lire un bouton sans résistance externe grâce à la résistance de tirage intégrée. "
                       "La broche lit HIGH au repos et LOW quand on appuie.",
        "composants": [{"id": "bp", "nom": "Bouton poussoir", "broches": [("1", "Patte 1"), ("2", "Patte 2 (côté opposé)")]}],
        "liaisons": [("D2", "bp.1", None), ("GND", "bp.2", None)],
        "materiel": ["1 bouton poussoir 4 pattes (utiliser 2 pattes en diagonale)", "2 fils"],
        "avertissements": ["Déclare la broche en INPUT_PULLUP : jamais en OUTPUT, sinon appuyer crée un court-circuit.",
                           "Ne relie pas le bouton au 5V avec ce montage : il doit aller à GND.",
                           "Un bouton rebondit mécaniquement : filtre les appuis dans le code (anti-rebond)."],
        "code": """const uint8_t PIN_BOUTON = 2;
bool etatPrecedent = HIGH;
unsigned long dernierChangement = 0;

void setup() {
  pinMode(PIN_BOUTON, INPUT_PULLUP);  // HIGH when released, LOW when pressed
  Serial.begin(115200);
}

void loop() {
  bool etat = digitalRead(PIN_BOUTON);
  if (etat != etatPrecedent && millis() - dernierChangement > 30) {  // debounce
    dernierChangement = millis();
    etatPrecedent = etat;
    if (etat == LOW) Serial.println("Pressed");
  }
}
"""},
    {
        "id": "pot", "titre": "Potentiomètre", "categorie": "Entrées",
        "description": "Lire une position (0 à 1023) sur une entrée analogique. Les extrémités vont au 5V et "
                       "à GND, le curseur (patte du milieu) à A0.",
        "composants": [{"id": "pot", "nom": "Potentiomètre 10 kΩ", "broches": [("1", "Extrémité 1"),
                                                                              ("C", "Curseur (milieu)"),
                                                                              ("2", "Extrémité 2")]}],
        "liaisons": [("5V", "pot.1", None), ("A0", "pot.C", None), ("GND", "pot.2", None)],
        "materiel": ["1 potentiomètre linéaire 10 kΩ (1 k à 100 kΩ conviennent)", "3 fils"],
        "avertissements": ["Le curseur va uniquement sur une entrée analogique, jamais directement au 5V ou à GND.",
                           "Inverser les extrémités inverse simplement le sens de rotation : sans danger.",
                           "Sur une carte 3,3 V (ESP32, Nano 33…), alimente le potentiomètre en 3,3 V, pas en 5 V."],
        "code": """const uint8_t PIN_POT = A0;

void setup() {
  Serial.begin(115200);
}

void loop() {
  int valeur = analogRead(PIN_POT);            // 0..1023
  int pourcent = map(valeur, 0, 1023, 0, 100);
  Serial.println(pourcent);
  delay(100);
}
"""},
    {
        "id": "servo", "titre": "Servomoteur SG90", "categorie": "Moteurs",
        "description": "Positionner un petit servo entre 0 et 180°. Fil orange = signal, rouge = +5V, "
                       "marron = GND.",
        "composants": [{"id": "sv", "nom": "Servo SG90", "broches": [("S", "Signal (orange)"), ("V", "+5V (rouge)"),
                                                                     ("G", "GND (marron)")]}],
        "liaisons": [("D9", "sv.S", None), ("5V", "sv.V", None), ("GND", "sv.G", None)],
        "materiel": ["1 servo SG90 (ou MG90S)", "3 fils", "Option : condensateur 470 µF entre +5V et GND"],
        "avertissements": ["Un seul petit servo peut être alimenté par la carte. Pour plusieurs servos ou un gros "
                           "servo, utilise une alimentation 5 V externe ET relie les GND ensemble.",
                           "Ne force jamais le bras à la main quand il est alimenté : l'engrenage casse.",
                           "La bibliothèque Servo désactive le PWM (analogWrite) des broches 9 et 10 sur Uno."],
        "code": """#include <Servo.h>

Servo servo;

void setup() {
  servo.attach(9);
}

void loop() {
  for (int a = 0; a <= 180; a += 2) { servo.write(a); delay(15); }
  for (int a = 180; a >= 0; a -= 2) { servo.write(a); delay(15); }
}
"""},
    {
        "id": "buzzer", "titre": "Buzzer piézo", "categorie": "Sorties",
        "description": "Jouer des notes avec tone(). Un buzzer passif joue la fréquence demandée ; un buzzer "
                       "actif (avec oscillateur) sonne dès qu'il est alimenté.",
        "composants": [{"id": "bz", "nom": "Buzzer piézo", "broches": [("P", "+ (patte longue)"), ("N", "−")]}],
        "liaisons": [("D8", "bz.P", "100 Ω"), ("GND", "bz.N", None)],
        "materiel": ["1 buzzer piézo passif", "1 résistance 100 Ω (protection, conseillée)", "2 fils"],
        "avertissements": ["Un buzzer magnétique (bobine) consomme trop pour une broche : passe par un transistor "
                           "avec une diode de roue libre.",
                           "tone() perturbe le PWM des broches 3 et 11 sur Uno."],
        "code": """const uint8_t PIN_BUZZER = 8;

void setup() {
  tone(PIN_BUZZER, 440, 200);  // A4 for 200 ms
  delay(250);
  tone(PIN_BUZZER, 880, 200);
}

void loop() {
}
"""},
    {
        "id": "ldr", "titre": "Photorésistance (luminosité)", "categorie": "Capteurs",
        "description": "Mesurer la lumière avec un pont diviseur : la photorésistance vers le 5V, une résistance "
                       "de 10 kΩ vers GND, et le point milieu sur A0.",
        "composants": [{"id": "ldr", "nom": "Photorésistance (LDR)", "broches": [("1", "Patte 1"), ("2", "Patte 2")]}],
        "liaisons": [("5V", "ldr.1", None), ("A0", "ldr.2", None), ("GND", "ldr.2", "10 kΩ")],
        "materiel": ["1 photorésistance GL5528", "1 résistance 10 kΩ (marron-noir-orange)", "3 fils"],
        "avertissements": ["La résistance de 10 kΩ est indispensable : sans elle la mesure est inutilisable, "
                           "et une photorésistance branchée seule entre 5V et GND chauffe en pleine lumière.",
                           "Plus de lumière = valeur plus grande avec ce montage."],
        "code": """const uint8_t PIN_LDR = A0;

void setup() {
  Serial.begin(115200);
}

void loop() {
  int lumiere = analogRead(PIN_LDR);  // 0 (dark) .. 1023 (bright)
  Serial.println(lumiere);
  delay(200);
}
"""},
    {
        "id": "dht22", "titre": "Capteur DHT22 (température, humidité)", "categorie": "Capteurs",
        "description": "Lire la température et l'humidité. Capteur nu à 4 pattes : une résistance de tirage "
                       "de 10 kΩ entre DATA et le 5V. Les modules sur petite carte l'intègrent déjà.",
        "composants": [{"id": "dht", "nom": "DHT22 (face grillagée devant)", "broches": [
            ("VCC", "1 · VCC"), ("DATA", "2 · DATA"), ("NC", "3 · non connectée"), ("GND", "4 · GND")]}],
        "liaisons": [("5V", "dht.VCC", None), ("D2", "dht.DATA", None), ("5V", "dht.DATA", "10 kΩ"),
                     ("GND", "dht.GND", None)],
        "materiel": ["1 DHT22 (AM2302)", "1 résistance 10 kΩ (si capteur nu)", "4 fils",
                     "Bibliothèque : DHT sensor library (Adafruit)"],
        "avertissements": ["Inverser VCC et GND détruit le capteur en quelques secondes : vérifie avant de brancher.",
                           "Une lecture toutes les 2 secondes au minimum."],
        "code": """#include <DHT.h>

DHT dht(2, DHT22);

void setup() {
  Serial.begin(115200);
  dht.begin();
}

void loop() {
  delay(2000);  // DHT22: one reading every 2 s at most
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (isnan(t) || isnan(h)) { Serial.println("Read error"); return; }
  Serial.print(t); Serial.print(" C  "); Serial.print(h); Serial.println(" %");
}
"""},
    {
        "id": "hcsr04", "titre": "Capteur à ultrasons HC-SR04", "categorie": "Capteurs",
        "description": "Mesurer une distance de 2 cm à 4 m. Trig déclenche l'impulsion, Echo renvoie sa durée.",
        "composants": [{"id": "us", "nom": "HC-SR04", "broches": [("VCC", "VCC"), ("TRIG", "Trig"),
                                                                  ("ECHO", "Echo"), ("GND", "GND")]}],
        "liaisons": [("5V", "us.VCC", None), ("D9", "us.TRIG", None), ("D10", "us.ECHO", None),
                     ("GND", "us.GND", None)],
        "materiel": ["1 HC-SR04", "4 fils"],
        "avertissements": ["Echo sort du 5 V : sans danger sur Uno/Nano, mais sur ESP32 ou toute carte 3,3 V, "
                           "ajoute un pont diviseur (1 kΩ + 2 kΩ) sur Echo.",
                           "Le capteur doit être alimenté en 5 V pour fonctionner correctement."],
        "code": """const uint8_t PIN_TRIG = 9;
const uint8_t PIN_ECHO = 10;

void setup() {
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  Serial.begin(115200);
}

void loop() {
  digitalWrite(PIN_TRIG, LOW);  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long duree = pulseIn(PIN_ECHO, HIGH, 30000UL);  // timeout 30 ms
  float distanceCm = duree * 0.0343 / 2;
  Serial.println(distanceCm);
  delay(100);
}
"""},
    {
        "id": "lcd_i2c", "titre": "Écran LCD 16×2 I2C", "categorie": "Affichage",
        "description": "Afficher du texte avec seulement 2 fils de données (SDA, SCL) grâce au module I2C "
                       "PCF8574 soudé derrière l'écran.",
        "composants": [{"id": "lcd", "nom": "LCD 16×2 + module I2C", "broches": [("GND", "GND"), ("VCC", "VCC"),
                                                                              ("SDA", "SDA"), ("SCL", "SCL")]}],
        "liaisons": [("GND", "lcd.GND", None), ("5V", "lcd.VCC", None), ("A4", "lcd.SDA", None),
                     ("A5", "lcd.SCL", None)],
        "materiel": ["1 écran LCD 1602 avec module I2C", "4 fils",
                     "Bibliothèque : LiquidCrystal I2C (Frank de Brabander)"],
        "avertissements": ["SDA = A4 et SCL = A5 sur Uno/Nano ; sur Mega c'est 20 et 21 : ces broches ne sont alors "
                           "plus utilisables pour autre chose.",
                           "Rien ne s'affiche ? Règle le contraste avec le petit potentiomètre bleu, et essaie "
                           "l'adresse 0x3F au lieu de 0x27."],
        "code": """#include <Wire.h>
#include <LiquidCrystal_I2C.h>

LiquidCrystal_I2C lcd(0x27, 16, 2);  // try 0x3F if nothing shows

void setup() {
  lcd.init();
  lcd.backlight();
  lcd.print("Cuivre Studio");
}

void loop() {
  lcd.setCursor(0, 1);
  lcd.print(millis() / 1000);
  delay(500);
}
"""},
    {
        "id": "relais", "titre": "Module relais 5 V", "categorie": "Puissance",
        "description": "Commander un appareil séparé (lampe, pompe…) avec un module relais tout fait : il contient "
                       "déjà le transistor et la diode de protection. Côté charge : COM et NO (normalement ouvert).",
        "composants": [{"id": "rl", "nom": "Module relais 1 voie", "broches": [("VCC", "VCC"), ("GND", "GND"),
                                                                                ("IN", "IN")]}],
        "liaisons": [("5V", "rl.VCC", None), ("GND", "rl.GND", None), ("D7", "rl.IN", None)],
        "materiel": ["1 module relais 5 V avec optocoupleur", "3 fils"],
        "avertissements": ["⚠ 230 V : DANGER DE MORT. Ne câble jamais le secteur toi-même sans qualification : "
                           "entraîne-toi avec une charge très basse tension (lampe 12 V…).",
                           "N'utilise jamais un relais nu sur une broche : il faut un transistor et une diode de roue "
                           "libre (le module les contient).",
                           "Beaucoup de modules sont « actifs à l'état bas » : LOW = relais collé."],
        "code": """const uint8_t PIN_RELAIS = 7;
const bool ACTIF = LOW;  // most modules switch on with LOW

void setup() {
  digitalWrite(PIN_RELAIS, !ACTIF);  // off before becoming an output
  pinMode(PIN_RELAIS, OUTPUT);
}

void loop() {
  digitalWrite(PIN_RELAIS, ACTIF);
  delay(2000);
  digitalWrite(PIN_RELAIS, !ACTIF);
  delay(2000);
}
"""},
    {
        "id": "l298n", "titre": "Moteur CC avec pont en H L298N", "categorie": "Moteurs",
        "description": "Faire tourner un moteur dans les deux sens et régler sa vitesse. Le moteur est alimenté "
                       "par une source externe ; l'Arduino envoie seulement les ordres.",
        "composants": [
            {"id": "drv", "nom": "Module L298N", "broches": [("12V", "+12V (alim moteur)"), ("GND", "GND"),
                                                              ("ENA", "ENA (retirer le cavalier)"), ("IN1", "IN1"),
                                                              ("IN2", "IN2"), ("OUT1", "OUT1"), ("OUT2", "OUT2")]},
            {"id": "m", "nom": "Moteur CC", "broches": [("1", "Borne 1"), ("2", "Borne 2")]}],
        "liaisons": [("EXT+", "drv.12V", None), ("EXT-", "drv.GND", None), ("GND", "drv.GND", None),
                     ("D5", "drv.ENA", None), ("D7", "drv.IN1", None), ("D8", "drv.IN2", None),
                     ("drv.OUT1", "m.1", None), ("drv.OUT2", "m.2", None)],
        "materiel": ["1 module L298N", "1 moteur CC 6–12 V", "1 alimentation externe 7–12 V (pile, bloc secteur)",
                     "7 fils"],
        "avertissements": ["Jamais de moteur sur le 5V de l'Arduino : les pics de courant peuvent griller la carte "
                           "ou le port USB du PC.",
                           "Relie OBLIGATOIREMENT le GND de l'Arduino au GND du L298N (masse commune).",
                           "Ne relie pas la sortie 5V du L298N au 5V de l'Arduino quand l'USB est branché.",
                           "Au-delà de 12 V, retire le cavalier du régulateur 5V du module."],
        "code": """const uint8_t PIN_ENA = 5;  // PWM: speed
const uint8_t PIN_IN1 = 7;
const uint8_t PIN_IN2 = 8;

void moteur(int vitesse) {  // -255..255
  digitalWrite(PIN_IN1, vitesse > 0);
  digitalWrite(PIN_IN2, vitesse < 0);
  analogWrite(PIN_ENA, constrain(abs(vitesse), 0, 255));
}

void setup() {
  pinMode(PIN_ENA, OUTPUT);
  pinMode(PIN_IN1, OUTPUT);
  pinMode(PIN_IN2, OUTPUT);
}

void loop() {
  moteur(180);  delay(2000);
  moteur(0);    delay(500);   // stop before reversing
  moteur(-180); delay(2000);
  moteur(0);    delay(500);
}
"""},
    {
        "id": "transistor", "titre": "Moteur CC avec transistor + diode", "categorie": "Puissance",
        "description": "Commander une charge qui consomme trop pour une broche (petit moteur, ruban LED…) avec un "
                       "transistor TIP120. La diode protège contre la surtension quand le moteur s'arrête.",
        "composants": [
            {"id": "q", "nom": "Transistor TIP120 (face écrite devant)", "broches": [("B", "B · base (gauche)"),
                                                                                     ("C", "C · collecteur (milieu)"),
                                                                                     ("E", "E · émetteur (droite)")]},
            {"id": "m", "nom": "Moteur CC", "broches": [("P", "Borne +"), ("N", "Borne −")]},
            {"id": "d", "nom": "Diode 1N4007", "broches": [("K", "Cathode (bague grise)"), ("A", "Anode")]}],
        "liaisons": [("D3", "q.B", "1 kΩ"), ("GND", "q.E", None), ("EXT-", "q.E", None),
                     ("EXT+", "m.P", None), ("q.C", "m.N", None),
                     ("EXT+", "d.K", None), ("m.N", "d.A", None)],
        "materiel": ["1 transistor TIP120 (ou MOSFET logique IRLZ44N)", "1 résistance 1 kΩ", "1 diode 1N4007",
                     "1 moteur CC", "1 alimentation externe adaptée au moteur", "6 fils"],
        "avertissements": ["La diode est obligatoire, bague vers le + : sans elle, la surtension à l'arrêt du "
                           "moteur peut détruire le transistor et la carte.",
                           "Masse commune : l'émetteur, le − de l'alim externe et le GND de l'Arduino sont reliés.",
                           "Le TIP120 chauffe au-delà de ~1 A : ajoute un dissipateur."],
        "code": """const uint8_t PIN_MOTEUR = 3;  // PWM

void setup() {
  pinMode(PIN_MOTEUR, OUTPUT);
}

void loop() {
  for (int v = 0; v <= 255; v += 5) { analogWrite(PIN_MOTEUR, v); delay(40); }
  delay(1000);
  analogWrite(PIN_MOTEUR, 0);
  delay(2000);
}
"""},
]

# --------------------------------------------------------------------------
# Règles de la carte (Arduino Uno / Nano, AVR ATmega328P)
# --------------------------------------------------------------------------
VERS_CATALOGUE = {"led": ["led"], "bouton": ["bouton"], "pot": ["pot"], "servo": ["sg90"],
                  "buzzer": ["buzzer_passif"], "ldr": ["ldr"], "dht22": ["dht22"], "hcsr04": ["hcsr04"],
                  "lcd_i2c": ["lcd_i2c"], "relais": ["relais"], "l298n": ["l298n"], "transistor": ["tip120"]}
PWM_UNO = {3, 5, 6, 9, 10, 11}
INTERRUPTIONS_UNO = {2, 3}
ORDRE_CARTE = ["5V", "3V3", "GND"] + [f"D{i}" for i in range(14)] + [f"A{i}" for i in range(6)]
ORDRE_EXT = ["EXT+", "EXT-"]

COULEURS_FILS = ["#f59e0b", "#3b82f6", "#22c55e", "#a855f7", "#06b6d4", "#ec4899", "#eab308", "#14b8a6",
                 "#84cc16", "#38bdf8", "#e879f9", "#fb7185"]
NOMS_COULEURS = {"#ef4444": "rouge", "#f59e0b": "orange", "#3b82f6": "bleu", "#22c55e": "vert",
                 "#a855f7": "violet", "#06b6d4": "cyan", "#ec4899": "rose", "#eab308": "jaune", "#14b8a6": "turquoise",
                 "#84cc16": "vert clair", "#38bdf8": "bleu clair", "#e879f9": "mauve", "#fb7185": "rose clair"}


def _est_alim(p):
    return p in ("5V", "3V3", "EXT+")


def _est_masse(p):
    return p in ("GND", "EXT-")


def _nom_broche(p, montage) -> str:
    if p == "EXT+":
        return "Alim externe +"
    if p == "EXT-":
        return "Alim externe −"
    if "." in p:
        cid, b = p.split(".", 1)
        comp = next(c for c in montage["composants"] if c["id"] == cid)
        return f"{comp['nom'].split(' (')[0]} · {dict(comp['broches'])[b]}"
    if "libelles" in montage:  # circuit du projet : noms de broches de la carte choisie
        return f"Carte {montage['libelles'].get(p, p)}"
    if p.startswith("D") and int(p[1:]) in PWM_UNO:
        return f"Arduino {p} (PWM ~)"
    return f"Arduino {p}"


def reseaux(montage):
    """Regroupe les broches reliées directement (même potentiel) en réseaux.

    Une résistance en série (via) sépare deux réseaux. Elle est dessinée « en ligne » quand la broche d'arrivée
    n'a pas d'autre fil ; sinon elle devient un petit composant à part, pour qu'aucun fil ne se superpose.
    Retourne (composants, liaisons_directes, reseaux, en_ligne) :
      reseaux : liste de listes de broches ; en_ligne : {broche_arrivee: (broche_depart, valeur)}.
    """
    composants = [dict(c) for c in montage["composants"]]
    degre = {}
    for de, vers, _ in montage["liaisons"]:
        degre[de] = degre.get(de, 0) + 1
        degre[vers] = degre.get(vers, 0) + 1
    directes, en_ligne, n_r = [], {}, 0
    for de, vers, via in montage["liaisons"]:
        if not via:
            directes.append((de, vers))
        elif degre[vers] == 1 and "." in vers:
            en_ligne[vers] = (de, via)
        else:  # résistance qui devient un composant, placée juste après celui de la broche d'arrivée
            n_r += 1
            rid = f"_r{n_r}"
            cible = vers.split(".")[0] if "." in vers else None
            pos = next((k + 1 for k, c in enumerate(composants) if c["id"] == cible), len(composants))
            composants.insert(pos, {"id": rid, "nom": f"Résistance {via}", "broches": [("1", "Patte 1"),
                                                                                     ("2", "Patte 2")]})
            directes += [(de, f"{rid}.1"), (f"{rid}.2", vers)]
    parent = {}

    def racine(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in directes:
        parent[racine(a)] = racine(b)
    for b in en_ligne:  # l'arrivée d'une résistance en ligne est reliée au réseau de son départ par le dessin
        racine(b)
    groupes = {}
    for x in list(parent):
        if x not in en_ligne:
            groupes.setdefault(racine(x), []).append(x)
    for b, (de, _) in en_ligne.items():
        racine(de)
        groupes.setdefault(racine(de), [de])
    return composants, directes, list(groupes.values()), en_ligne


def _couleur_reseau(broches, rang) -> str:
    if any(_est_alim(b) for b in broches):
        return "#ef4444"
    if any(_est_masse(b) for b in broches):
        return "noir"
    return COULEURS_FILS[rang % len(COULEURS_FILS)]


def couleurs_reseaux(montage) -> dict:
    """{broche: couleur} : un réseau = une couleur (rouge = +, noir = masse, sinon une couleur distincte)."""
    _, _, res, en_ligne = reseaux(montage)
    couleurs, rang = {}, 0
    oc = montage.get("ordre_carte", ORDRE_CARTE)
    ordre = sorted(res, key=lambda r: min(oc.index(b) if b in oc else 999 for b in r))
    for r in ordre:
        c = _couleur_reseau(r, rang)
        if c not in ("#ef4444", "noir"):
            rang += 1
        for b in r:
            couleurs[b] = c
    for b, (de, _) in en_ligne.items():
        couleurs[b] = couleurs.get(de, COULEURS_FILS[0])
    return couleurs


def couleurs_liaisons(montage) -> list[str]:
    """Couleur conseillée de chaque fil (celle du réseau de sa broche de départ)."""
    c = couleurs_reseaux(montage)
    return [c.get(de) or c.get(vers) or COULEURS_FILS[0] for de, vers, _ in montage["liaisons"]]


def texte_montage(m) -> str:
    """Version texte (notes du projet, question à Claude)."""
    lignes = [f"Montage : {m['titre']}", ""]
    for (de, vers, via), c in zip(m["liaisons"], couleurs_liaisons(m)):
        lignes.append(f"- {_nom_broche(de, m)} → {_nom_broche(vers, m)}"
                      + (f" (via résistance {via})" if via else "") + f"  [fil {NOMS_COULEURS.get(c, c)}]")
    lignes += ["", "Matériel : " + " ; ".join(m["materiel"]), "", "Sécurité :"]
    lignes += [f"- {a}" for a in m["avertissements"]]
    return "\n".join(lignes)


# ==========================================================================
# Schéma dessiné (QPainter)
# ==========================================================================
class Schema(QWidget):
    """Carte (et alim externe) à gauche, composants à droite, un « tronc » vertical par réseau électrique.

    Règles de lisibilité :
    - un réseau = un seul tronc et une seule couleur ; un point marque chaque vraie connexion ;
    - les broches de gauche et de droite sont décalées d'une demi-ligne : jamais deux fils sur la même horizontale ;
    - l'ordre des troncs est choisi pour avoir le moins de croisements possible (et aucun qui ressemble à
      une connexion) ;
    - aux croisements, le fil du dessus est entouré d'un liseré : on voit qu'ils ne se touchent pas.
    """
    LIGNE = 24
    PAS = 16
    X_GAUCHE = 166.0
    ZONE_R = 118
    clic_composant = Signal(str)  # schéma interactif : id du composant cliqué

    def __init__(self, parent=None):
        super().__init__(parent)
        self.montage = None
        self.t = themes.get(themes.DEFAUT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._calcul = None
        self.interactif = False
        self.survol = None      # id du composant mis en avant (survol de la souris)
        self.fondu = 0.0        # 0 = schéma normal, 1 = composant survolé en avant, le reste estompé
        self._anim = None

    def activer_survol(self):
        """Survol d'un composant : ses fils s'illuminent, le reste s'estompe ; clic = clic_composant(id)."""
        self.interactif = True
        self.setMouseTracking(True)

    def definir(self, montage, t):
        self.montage, self.t = montage, t
        self._calcul = self._disposer()
        if self.survol and self.survol not in self._calcul["ids"]:
            self.survol, self.fondu = None, 0.0
        largeur = self.width() if self.isVisible() else self._calcul["largeur"]
        self.setMinimumHeight(int(self._calcul["hauteur"] * min(1.0, largeur / self._calcul["largeur"])))
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(760, self.minimumHeight() if self._calcul else 300)

    def resizeEvent(self, e):
        """Schéma réduit dans un panneau étroit : la hauteur suit l'échelle (pas de grand vide en dessous)."""
        super().resizeEvent(e)
        if self._calcul:
            h = int(self._calcul["hauteur"] * min(1.0, self.width() / self._calcul["largeur"]))
            if h != self.minimumHeight():
                self.setMinimumHeight(h)
                self.updateGeometry()

    # --- disposition -------------------------------------------------------
    def _boites(self, colonne, haut, x, larg):
        """Empile des boîtes ; renvoie (boîtes, positions des broches, bas)."""
        L, boites, pos, y = self.LIGNE, [], {}, haut
        for titre, genre, broches in colonne:
            h = 42 + L * len(broches)  # en-tête 36 + broches + marge ; h + 30 reste multiple de 24
            boites.append((titre, QRectF(x, y, larg, h), genre))
            for k, (cle, lib) in enumerate(broches):
                pos[cle] = (y + 48 + L * k, lib)
            y += h + 30
        return boites, pos, y - 30

    def _disposer(self):
        m = self.montage
        composants, _, res, en_ligne = reseaux(m)
        utilisees = {b for r in res for b in r} | set(en_ligne)
        carte = [p for p in m.get("ordre_carte", ORDRE_CARTE) if p in utilisees]
        ext = [p for p in ORDRE_EXT if p in utilisees]
        libelles = m.get("libelles", {})
        gauche = [(m.get("titre_carte", "Arduino Uno"), "carte", [(p, libelles.get(p, p)) for p in carte])]
        if ext:
            gauche.append(("Alim externe", "ext", [(p, {"EXT+": "+", "EXT-": "−"}[p]) for p in ext]))
        droite = [(c["nom"], "resistance" if c["id"].startswith("_r") else "comp",
                   [(f"{c['id']}.{b}", lib) for b, lib in c["broches"]]) for c in composants]
        n = len(res)
        x_couloir = self.X_GAUCHE + 30
        x_comp = x_couloir + max(0, n - 1) * self.PAS + self.ZONE_R
        b_g, pos_g, bas_g = self._boites(gauche, 24, 16, self.X_GAUCHE - 16)  # broches gauches : y ≡ 0 (mod 24)
        lc = m.get("largeur_comp", 250)
        b_d, pos_d, bas_d = self._boites(droite, 36, x_comp, lc)                 # broches droites : y ≡ 12 (mod 24)

        # branches de chaque réseau : (y, côté) ; côté -1 = broche de gauche, +1 = broche de droite
        def y_de(b):
            return (pos_g.get(b) or pos_d.get(b))[0]

        branches = []
        for r in res:
            br = [(y_de(b), -1 if b in pos_g else 1, b) for b in r]
            br += [(y_de(arr), 1, arr) for arr, (de, _) in en_ligne.items() if de in r]  # fil de la résistance
            branches.append(br)
        ordre = self._meilleur_ordre(branches)
        lanes = {k: x_couloir + rang * self.PAS for rang, k in enumerate(ordre)}
        return {"pos_g": pos_g, "pos_d": pos_d, "boites": b_g + b_d, "branches": branches, "lanes": lanes,
                "res": res, "en_ligne": en_ligne, "x_comp": x_comp, "composants": composants,
                "hauteur": max(bas_g, bas_d) + 24, "largeur": x_comp + lc + 16, "lc": lc,
                "ids": {c["id"]: r for c, (_, r, _) in zip(composants, b_d)}}

    # --- survol (schéma interactif) ------------------------------------------
    def composant_en(self, pos) -> str | None:
        """Id du composant sous un point du widget (hors résistances ajoutées par le dessin)."""
        if not self._calcul:
            return None
        e = min(1.0, self.width() / self._calcul["largeur"]) or 1.0
        pt = QPointF(pos.x() / e, pos.y() / e)
        return next((i for i, r in self._calcul["ids"].items() if not i.startswith("_r") and r.contains(pt)), None)

    def _mettre_en_avant(self, cid):
        if cid == self.survol and (cid is None or self.fondu > 0):
            return
        from .animations import Anim, duree
        if self._anim:
            self._anim.stop()
            self._anim = None
        if cid:
            self.survol = cid
            fin, arrivee = None, 1.0
        else:
            fin, arrivee = lambda: setattr(self, "survol", None), 0.0
        d = duree(210 if cid else 140)
        if d <= 0:
            self.fondu = arrivee
            if fin:
                fin()
            self.update()
            return

        def pas(v):
            self.fondu = v
            self.update()
        self._anim = Anim(self, d, pas, fin, depart=self.fondu, arrivee=arrivee).start()

    def mouseMoveEvent(self, e):
        if self.interactif:
            cid = self.composant_en(e.position())
            self.setCursor(Qt.CursorShape.PointingHandCursor if cid else Qt.CursorShape.ArrowCursor)
            self._mettre_en_avant(cid)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self.interactif:
            self._mettre_en_avant(None)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        cid = self.composant_en(e.position()) if self.interactif else None
        if cid and e.button() == Qt.MouseButton.LeftButton:
            self.clic_composant.emit(cid)
            return
        super().mousePressEvent(e)

    @staticmethod
    def _cout(a, b):
        """Coût si le tronc a est à gauche du tronc b."""
        def tronc(br):
            ys = [y for y, _, _ in br]
            return min(ys), max(ys)

        cout = 0
        ha, hb = tronc(a), tronc(b)
        for y, cote, _ in a:  # branche de a qui traverse le tronc de b (b est à droite de a)
            if cote == 1 and hb[0] <= y <= hb[1]:
                cout += 60 if y in hb else 1  # croiser le bout d'un tronc ressemble à une connexion
        for y, cote, _ in b:  # branche de b qui traverse le tronc de a (a est à gauche de b)
            if cote == -1 and ha[0] <= y <= ha[1]:
                cout += 60 if y in ha else 1
        for ya, ca, _ in a:  # deux branches sur la même horizontale qui se recouvrent
            for yb, cb, _ in b:
                if ya == yb and ca == -1 and cb == 1:
                    cout += 200
        return cout

    def _meilleur_ordre(self, branches):
        """Ordre des troncs (gauche → droite) qui minimise le coût : programmation dynamique sur les sous-ensembles."""
        n = len(branches)
        c = [[self._cout(branches[i], branches[j]) if i != j else 0 for j in range(n)] for i in range(n)]
        if n > 12:  # grand circuit : ordre par hauteur, puis échanges de voisins tant que ça améliore
            ordre = sorted(range(n), key=lambda k: min(y for y, _, _ in branches[k]))
            for _ in range(n):
                change = False
                for i in range(n - 1):
                    a, b = ordre[i], ordre[i + 1]
                    if c[b][a] < c[a][b]:
                        ordre[i], ordre[i + 1] = b, a
                        change = True
                if not change:
                    break
            return ordre
        meilleur = {0: (0, [])}
        for masque in range(1 << n):
            if masque not in meilleur:
                continue
            base, chemin = meilleur[masque]
            for k in range(n):
                if masque & (1 << k):
                    continue
                # k se place à droite de tous ceux déjà posés
                v = base + sum(c[i][k] for i in chemin)
                nm = masque | (1 << k)
                if nm not in meilleur or v < meilleur[nm][0]:
                    meilleur[nm] = (v, chemin + [k])
        return meilleur[(1 << n) - 1][1]

    # --- dessin -------------------------------------------------------------
    def paintEvent(self, _):
        if not self.montage or not self._calcul:
            return
        t, c = self.t, self._calcul
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(t["editeur"]))
        echelle = min(1.0, self.width() / c["largeur"])
        p.scale(echelle, echelle)
        police = QFont(self.font())
        police.setPointSizeF(9)
        p.setFont(police)
        fm = QFontMetrics(police)
        sombre = t["sombre"]
        # schéma interactif : composant survolé et réseaux qui le touchent en avant, le reste estompé
        sel = self.survol if self.fondu > 0 else None
        estompe = 1.0 - 0.72 * self.fondu
        r_sel = c["ids"].get(sel) if sel else None
        allumes = {k for k, br in enumerate(c["branches"]) if sel and any(b.startswith(sel + ".") for _, _, b in br)}

        def opacite(lumineux):
            p.setOpacity(1.0 if not sel or lumineux else estompe)

        for titre, r, genre in c["boites"]:
            fond = {"carte": "#0f5e73" if sombre else "#d9f0f5", "ext": "#5a3a12" if sombre else "#fbeacd"}
            opacite(genre != "comp" and genre != "resistance" or r == r_sel)
            p.setPen(QPen(QColor(t["bordure"]), 1.2))
            p.setBrush(QColor(fond.get(genre, t["surface"])))
            p.drawRoundedRect(r, 8, 8)
            if r == r_sel:  # cadre lumineux aux couleurs de l'accent
                halo = QColor(t["accent"])
                halo.setAlphaF(0.28 * self.fondu)
                p.setPen(QPen(halo, 6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), 10, 10)
                p.setPen(QPen(QColor(t["accent"]), 1.2 + 0.8 * self.fondu))
                p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor("#ffffff" if sombre and genre in fond else t["texte"]))
            f = QFont(police)
            f.setBold(True)
            p.setFont(f)
            p.drawText(r.adjusted(10, 8, -10, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                       fm.elidedText(titre, Qt.TextElideMode.ElideRight, int(r.width() - 20)))
            p.setFont(police)

        p.setOpacity(1.0)
        pwm = self.montage.get("pwm_cles")
        for cle, (y, lib) in c["pos_g"].items():
            if (cle in pwm) if pwm is not None else (cle.startswith("D") and int(cle[1:]) in PWM_UNO):
                lib += " ~"
            p.setPen(QColor("#ffffff" if sombre else t["texte"]))
            p.drawText(QRectF(self.X_GAUCHE - 140, y - 10, 128, 20),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, lib)
        for cle, (y, lib) in c["pos_d"].items():
            opacite(not sel or cle.startswith(sel + "."))
            p.setPen(QColor(t["texte"]))
            p.drawText(QRectF(c["x_comp"] + 12, y - 10, c["lc"] - 18, 20), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(lib, Qt.TextElideMode.ElideRight, int(c["lc"] - 20)))

        couleurs = couleurs_reseaux(self.montage)
        masse = "#d4d4d8" if sombre else "#18181b"

        def qcouleur(b):
            col = couleurs.get(b, COULEURS_FILS[0])
            return QColor(masse if col == "noir" else col)

        fils = []  # (chemin, couleur, rang du tronc) : dessinés du tronc le plus à gauche au plus à droite
        points = []
        resistances = []
        for k, br in enumerate(c["branches"]):
            x = c["lanes"][k]
            coul = qcouleur(br[0][2])
            ys = sorted(y for y, _, _ in br)
            chemin = QPainterPath()
            if ys[0] != ys[-1]:
                chemin.moveTo(x, ys[0])
                chemin.lineTo(x, ys[-1])
            for y, cote, b in br:
                if b in c["en_ligne"]:  # fil qui traverse une résistance avant d'arriver
                    via = c["en_ligne"][b][1]
                    xr = c["x_comp"] - self.ZONE_R / 2 + 8
                    chemin.moveTo(x, y)
                    chemin.lineTo(c["x_comp"], y)
                    resistances.append((xr, y, via, coul, k))
                else:
                    chemin.moveTo(x, y)
                    chemin.lineTo(self.X_GAUCHE if cote == -1 else c["x_comp"], y)
                points.append((self.X_GAUCHE if cote == -1 else c["x_comp"], y, coul, 3.2, k))
            # point de jonction : là où plus de deux fils se rejoignent
            if len(br) >= 3:
                for y, _, _ in br:
                    points.append((x, y, coul, 3.6, k))
            fils.append((k, chemin, coul))

        # fils allumés dessinés en dernier, par-dessus les autres
        for k, chemin, coul in sorted(fils, key=lambda f: (f[0] in allumes, c["lanes"][f[0]])):
            allume = k in allumes
            opacite(allume)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if allume:  # halo autour du fil
                halo = QColor(coul)
                halo.setAlphaF(0.30 * self.fondu)
                p.setPen(QPen(halo, 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(chemin)
            p.setPen(QPen(QColor(t["editeur"]), 6.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                          Qt.PenJoinStyle.MiterJoin))
            p.drawPath(chemin)  # liseré : un fil qui passe par-dessus ne « touche » pas l'autre
            p.setPen(QPen(coul, 2.4 + (1.0 * self.fondu if allume else 0), Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(chemin)
        p.setPen(Qt.PenStyle.NoPen)
        for x, y, coul, r, k in points:
            opacite(k in allumes)
            p.setBrush(coul)
            p.drawEllipse(QPointF(x, y), r, r)
        for xr, y, via, coul, k in resistances:
            opacite(k in allumes)
            p.setPen(QPen(coul, 1.6))
            p.setBrush(QColor(t["surface"]))
            p.drawRect(QRectF(xr - 20, y - 6, 40, 12))
            p.setPen(QColor(t["texte"]))
            p.drawText(QRectF(xr - 40, y - 22, 80, 14), Qt.AlignmentFlag.AlignCenter, via)
        p.end()


# ==========================================================================
# Analyse des broches du projet
# ==========================================================================
RE_DEFINE = re.compile(r"^\s*#\s*define\s+(\w+)\s+\(?\s*(A?\d+)\s*\)?\s*(?://.*)?$", re.M)
RE_CONST = re.compile(r"\b(?:const|constexpr|static)\b[^;=()]*?\b(\w+)\s*=\s*(A?\d+)\s*;")
APPELS = {
    "pinMode": r"\bpinMode\s*\(\s*([\w]+)\s*,\s*(\w+)",
    "digitalWrite": r"\bdigitalWrite\s*\(\s*([\w]+)",
    "digitalRead": r"\bdigitalRead\s*\(\s*([\w]+)",
    "analogRead": r"\banalogRead\s*\(\s*([\w]+)",
    "analogWrite": r"\banalogWrite\s*\(\s*([\w]+)",
    "attachInterrupt": r"\battachInterrupt\s*\(\s*digitalPinToInterrupt\s*\(\s*([\w]+)",
    "attach": r"\.\s*attach\s*\(\s*([\w]+)",
    "tone": r"\btone\s*\(\s*([\w]+)",
}


def _normaliser(val: str, consts: dict, analogique=False) -> str | None:
    """'13' -> 'D13', 'A0' -> 'A0', 'PIN_LED' -> valeur résolue, 'LED_BUILTIN' -> 'D13'.
    Pour analogRead, un simple numéro 0..5 désigne A0..A5."""
    for _ in range(4):
        if val in consts:
            val = consts[val]
    if val == "LED_BUILTIN":
        return "D13"
    if re.fullmatch(r"A[0-7]", val):
        return val
    if val.isdigit():
        n = int(val)
        if analogique and n < 8:
            return f"A{n}"
        return f"A{n - 14}" if 14 <= n <= 19 else f"D{n}"
    return None


def analyser_broches(fichiers: dict[str, str]):
    """Retourne (usages, alertes). usages : {broche: [(usage, fichier, ligne)]} ; alertes : [(niveau, texte)]."""
    consts = {}
    sans_commentaires = {}
    for chemin, texte in fichiers.items():
        propre = re.sub(r"//[^\n]*", "", re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), texte, flags=re.S))
        sans_commentaires[chemin] = propre
        for m in RE_DEFINE.finditer(propre):
            consts[m.group(1)] = m.group(2)
        for m in RE_CONST.finditer(propre):
            consts[m.group(1)] = m.group(2)

    usages: dict[str, list] = {}
    modes: dict[str, set] = {}
    serial = wire = servo = False
    for chemin, texte in sans_commentaires.items():
        nom = chemin.replace("\\", "/").rsplit("/", 1)[-1]
        serial |= bool(re.search(r"\bSerial\s*\.\s*begin\b", texte))
        wire |= bool(re.search(r"\bWire\s*\.\s*begin\b|#\s*include\s*<(?:Wire|LiquidCrystal_I2C)\.h>", texte))
        servo |= bool(re.search(r"#\s*include\s*<Servo\.h>", texte))
        for usage, motif in APPELS.items():
            for m in re.finditer(motif, texte):
                broche = _normaliser(m.group(1), consts, usage == "analogRead")
                if not broche:
                    continue
                ligne = texte.count("\n", 0, m.start()) + 1
                detail = usage
                if usage == "pinMode":
                    detail = f"pinMode {m.group(2)}"
                    modes.setdefault(broche, set()).add(m.group(2))
                if usage == "attach":
                    if not servo:
                        continue
                    detail = "Servo.attach"
                usages.setdefault(broche, []).append((detail, nom, ligne))

    alertes = []
    if serial:
        usages.setdefault("D0", []).append(("Serial (RX)", "", 0))
        usages.setdefault("D1", []).append(("Serial (TX)", "", 0))
    if wire:
        usages.setdefault("A4", []).append(("I2C SDA (Wire)", "", 0))
        usages.setdefault("A5", []).append(("I2C SCL (Wire)", "", 0))
    for b, liste in usages.items():
        types = {u[0].split()[0] for u in liste}
        n = int(b[1:])
        code = {u[0] for u in liste if u[1]}
        if b in ("D0", "D1") and serial and code:
            alertes.append(("err", f"{b} est utilisée par le port série (USB) : la brancher gêne le téléversement "
                                   "et le moniteur série. Choisis une autre broche."))
        if b in ("A4", "A5") and wire and code:
            alertes.append(("err", f"{b} sert au bus I2C (Wire) : elle ne peut pas servir à autre chose en même temps."))
        if "analogWrite" in types and b.startswith("D") and n not in PWM_UNO:
            alertes.append(("warn", f"analogWrite sur {b} : pas de PWM sur cette broche (Uno : 3, 5, 6, 9, 10, 11). "
                                    "La sortie sera seulement tout ou rien."))
        if "analogWrite" in types and servo and b in ("D9", "D10"):
            alertes.append(("warn", f"analogWrite sur {b} ne fonctionne plus quand la bibliothèque Servo est utilisée."))
        if "analogRead" in types and b.startswith("D"):
            alertes.append(("err", f"analogRead sur {b} : seules A0 à A5 sont des entrées analogiques."))
        if "attachInterrupt" in types and (not b.startswith("D") or n not in INTERRUPTIONS_UNO):
            alertes.append(("err", f"Interruption sur {b} : sur Uno, seules D2 et D3 en ont une."))
        if "tone" in types and any(u[0] == "analogWrite" for x in ("D3", "D11") for u in usages.get(x, [])):
            alertes.append(("warn", "tone() perturbe le PWM des broches 3 et 11."))
        m = modes.get(b, set())
        if "OUTPUT" in m and m & {"INPUT", "INPUT_PULLUP"}:
            alertes.append(("warn", f"{b} est configurée à la fois en sortie et en entrée : vérifie qu'aucun "
                                    "composant ne peut alors forcer la broche (risque de court-circuit)."))
        if "digitalWrite" in types and "OUTPUT" not in m:
            alertes.append(("info", f"digitalWrite sur {b} sans pinMode(…, OUTPUT) : la broche reste une entrée "
                                    "(sortie très faible). Ajoute pinMode dans setup()."))
    return dict(sorted(usages.items(), key=lambda kv: ORDRE_CARTE.index(kv[0]) if kv[0] in ORDRE_CARTE else 99)), \
        list(dict.fromkeys(alertes))


# ==========================================================================
# Calcul de la résistance d'une LED
# ==========================================================================
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
COULEURS_ANNEAUX = ["noir", "marron", "rouge", "orange", "jaune", "vert", "bleu", "violet", "gris", "blanc"]
HEX_ANNEAUX = ["#111111", "#7b3f00", "#dc2626", "#f97316", "#facc15", "#16a34a", "#2563eb", "#7c3aed",
               "#9ca3af", "#f5f5f5"]
LEDS = [("Rouge", 2.0), ("Orange", 2.0), ("Jaune", 2.1), ("Verte", 2.2), ("Bleue", 3.1), ("Blanche", 3.2),
        ("Infrarouge", 1.3)]


def e12_superieure(r: float) -> float:
    """Plus petite valeur normalisée E12 >= r (on arrondit vers le haut : le courant ne dépasse jamais la cible)."""
    if r <= 0:
        return 0.0
    dec = 10 ** math.floor(math.log10(r))
    for v in E12 + [10.0]:
        if v * dec >= r * 0.999:
            return round(v * dec, 6)
    return 10 * dec


def anneaux(r: float) -> list[int]:
    """Couleurs des 3 premiers anneaux (2 chiffres + multiplicateur) pour r >= 10 Ω."""
    exposant = math.floor(math.log10(r)) - 1
    chiffres = round(r / 10 ** exposant)
    return [chiffres // 10, chiffres % 10, exposant]


def format_ohm(r: float) -> str:
    if r >= 1e6:
        return f"{r / 1e6:g} MΩ"
    if r >= 1e3:
        return f"{r / 1e3:g} kΩ"
    return f"{r:g} Ω"


def calcul_led(alim: float, vf: float, ma: float) -> dict:
    """R = (Valim − Vf) / I, puis valeur normalisée au-dessus."""
    res = {"alertes": []}
    if ma <= 0 or alim <= vf:
        res["alertes"].append(("err", "La tension d'alimentation doit dépasser la tension de la LED."))
        return res
    r = (alim - vf) / (ma / 1000)
    r_norm = max(10.0, e12_superieure(r))
    i_reel = (alim - vf) / r_norm * 1000
    puissance = (i_reel / 1000) ** 2 * r_norm
    res.update(r=r, r_norm=r_norm, i_reel=i_reel, puissance=puissance)
    if ma > 20:
        res["alertes"].append(("warn", "Plus de 20 mA par broche est déconseillé (40 mA = maximum absolu sur AVR). "
                                       "Au-delà, commande la LED avec un transistor."))
    if puissance > 0.25:
        res["alertes"].append(("warn", f"La résistance dissipe {puissance:.2f} W : prends un modèle 0,5 W ou plus."))
    elif puissance > 0.125:
        res["alertes"].append(("info", "Résistance 1/4 W conseillée (les 1/8 W seraient trop justes)."))
    return res


# ==========================================================================
# Fenêtre « Aide au montage »
# ==========================================================================
AVERT = "#f59e0b"  # orange : même couleur d'avertissement dans tous les thèmes


class _Anneaux(QWidget):
    def __init__(self):
        super().__init__()
        self.valeur = 0.0
        self.setFixedSize(220, 46)

    def paintEvent(self, _):
        if self.valeur < 10:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#9ca3af"), 2))
        p.drawLine(0, 23, 220, 23)
        p.setPen(QPen(QColor("#8a6d3b"), 1))
        p.setBrush(QColor("#e8d3a9"))
        p.drawRoundedRect(QRectF(40, 8, 140, 30), 12, 12)
        p.setPen(Qt.PenStyle.NoPen)
        for i, c in enumerate(anneaux(self.valeur) + [None]):
            couleur = QColor("#c9a227") if c is None else QColor(HEX_ANNEAUX[c])  # 4e anneau : or (±5 %)
            x = 62 + i * 22 + (14 if c is None else 0)
            p.setBrush(couleur)
            p.drawRect(QRectF(x, 8, 9, 30))
        p.end()


class DialogueMontage(QDialog):
    inserer_code = Signal(str)
    ajouter_notes = Signal(str)
    demander = Signal(str)
    ajouter_circuit = Signal(list)

    def __init__(self, t, fichiers_fn, fqbn_fn, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Aide au montage")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(1140, 760)
        self.t = t
        self.fichiers_fn, self.fqbn_fn = fichiers_fn, fqbn_fn
        self.onglets = QTabWidget()
        self.onglets.addTab(self._page_montages(), "Montages")
        self.onglets.addTab(self._page_broches(), "Broches de mon projet")
        self.onglets.addTab(self._page_resistance(), "Calcul de résistance LED")
        self.onglets.currentChanged.connect(lambda i: i == 1 and self.analyser())
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.addWidget(self.onglets)
        self.liste.setCurrentRow(0)

    # --- montages ----------------------------------------------------------
    def _page_montages(self):
        self.recherche = QLineEdit(placeholderText="Rechercher : servo, LED, capteur…", clearButtonEnabled=True)
        self.recherche.textChanged.connect(self._filtrer)
        self.liste = QListWidget()
        for m in MONTAGES:
            it = QListWidgetItem(f"{m['titre']}\n{m['categorie']}")
            it.setData(Qt.ItemDataRole.UserRole, m["id"])
            it.setSizeHint(QSize(0, 46))
            self.liste.addItem(it)
        self.liste.currentItemChanged.connect(lambda it, _: it and self._montrer(it.data(Qt.ItemDataRole.UserRole)))
        gauche = QWidget()
        g = QVBoxLayout(gauche)
        g.setContentsMargins(0, 8, 0, 0)
        g.addWidget(self.recherche)
        g.addWidget(self.liste, 1)

        self.titre = QLabel(objectName="titreMontage")
        self.titre.setStyleSheet("font-size:17px; font-weight:600;")
        self.desc = QLabel(wordWrap=True, objectName="discret")
        self.schema = Schema()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["De", "Vers", "Via", "Fil"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for i in (2, 3):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.materiel = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.securite = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText, objectName="securite")
        b_code = QPushButton("Insérer le code d'exemple")
        b_code.clicked.connect(lambda: self.inserer_code.emit(self.courant["code"]))
        b_notes = QPushButton("Ajouter aux notes du projet")
        b_notes.clicked.connect(lambda: self.ajouter_notes.emit(texte_montage(self.courant)))
        b_circuit = QPushButton("Ajouter au circuit du projet")
        b_circuit.setToolTip("Ajoute ces composants au panneau Circuit, reliés d'après ton code")
        b_circuit.clicked.connect(lambda: self.ajouter_circuit.emit(VERS_CATALOGUE.get(self.courant["id"], [])))
        b_claude = QPushButton("✦ Demander à Claude")
        b_claude.clicked.connect(lambda: self.demander.emit(
            "Aide-moi à réaliser ce montage sur ma carte et vérifie qu'il est sans danger pour la carte et les "
            "composants. Adapte le code d'exemple à mon projet si c'est utile.\n\n" + texte_montage(self.courant)))
        boutons = QHBoxLayout()
        for b in (b_code, b_notes, b_circuit, b_claude):
            boutons.addWidget(b)
        boutons.addStretch()

        contenu = QWidget()
        d = QVBoxLayout(contenu)
        d.setContentsMargins(6, 8, 10, 8)
        d.setSpacing(10)
        d.addWidget(self.titre)
        d.addWidget(self.desc)
        d.addWidget(self.schema)
        d.addWidget(QLabel("BRANCHEMENTS", objectName="section"))
        d.addWidget(self.table)
        d.addWidget(self.securite)
        d.addWidget(QLabel("MATÉRIEL", objectName="section"))
        d.addWidget(self.materiel)
        d.addLayout(boutons)
        d.addStretch()
        defil = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        defil.setWidget(contenu)

        sep = QSplitter()
        sep.addWidget(gauche)
        sep.addWidget(defil)
        sep.setSizes([260, 880])
        sep.setChildrenCollapsible(False)
        return sep

    def _filtrer(self, texte):
        texte = texte.lower().strip()
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            m = next(x for x in MONTAGES if x["id"] == it.data(Qt.ItemDataRole.UserRole))
            cible = " ".join([m["titre"], m["categorie"], m["description"], " ".join(m["materiel"])]).lower()
            it.setHidden(bool(texte) and texte not in cible)

    def _montrer(self, mid):
        t = self.t
        m = self.courant = next(x for x in MONTAGES if x["id"] == mid)
        self.titre.setText(m["titre"])
        self.desc.setText(m["description"])
        self.schema.definir(m, t)
        couleurs = couleurs_liaisons(m)
        self.table.setRowCount(len(m["liaisons"]))
        for i, ((de, vers, via), c) in enumerate(zip(m["liaisons"], couleurs)):
            for j, txt in enumerate((_nom_broche(de, m), _nom_broche(vers, m), via or "—",
                                     NOMS_COULEURS.get(c, c))):
                it = QTableWidgetItem(txt)
                if j == 3:
                    it.setForeground(QColor("#ef4444" if c == "#ef4444" else (t["texte"] if c == "noir" else c)))
                self.table.setItem(i, j, it)
        self.table.setFixedHeight(self.table.horizontalHeader().height() + 4
                                  + sum(self.table.rowHeight(i) for i in range(self.table.rowCount())))
        self.materiel.setText("<br>".join(f"• {x}" for x in m["materiel"]))
        self.securite.setText(f"<b style='color:{AVERT}'>⚠ Sécurité</b><br>"
                              + "<br>".join(f"• {x}" for x in m["avertissements"]))
        self.securite.setStyleSheet(f"QLabel#securite {{ background:{t['surface2']}; border-left:3px solid "
                                    f"{AVERT}; border-radius:6px; padding:10px 12px; color:{t['texte']}; }}")

    # --- broches du projet --------------------------------------------------
    def _page_broches(self):
        self.info_carte = QLabel(wordWrap=True, objectName="discret")
        self.alertes = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.table_broches = QTableWidget(0, 3)
        self.table_broches.setHorizontalHeaderLabels(["Broche", "Utilisation", "Où"])
        self.table_broches.verticalHeader().hide()
        self.table_broches.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_broches.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_broches.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        b = QPushButton("Analyser à nouveau")
        b.clicked.connect(self.analyser)
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(6, 12, 6, 6)
        v.addWidget(self.info_carte)
        v.addWidget(self.alertes)
        v.addWidget(self.table_broches, 1)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        return page

    def analyser(self):
        t = self.t
        fichiers = self.fichiers_fn()
        fqbn = self.fqbn_fn() or ""
        carte = "Règles vérifiées : Arduino Uno / Nano (ATmega328P)."
        if fqbn and not any(x in fqbn for x in ("avr:uno", "avr:nano", "avr:pro")):
            carte += f" ⚠ Ta carte est {fqbn} : les numéros PWM, I2C et interruptions peuvent différer."
        if not fichiers:
            self.info_carte.setText("Ouvre un projet pour analyser ses broches.")
            self.table_broches.setRowCount(0)
            self.alertes.clear()
            return
        usages, alertes = analyser_broches(fichiers)
        self.info_carte.setText(carte)
        icones = {"err": ("✘", t["erreur"]), "warn": ("⚠", AVERT), "info": ("ℹ", t["texte2"])}
        self.alertes.setText("<br>".join(f"<span style='color:{icones[n][1]}'>{icones[n][0]}</span> {x}"
                                         for n, x in alertes)
                             or f"<span style='color:{t['succes']}'>✔ Aucun conflit de broches détecté.</span>")
        self.table_broches.setRowCount(len(usages))
        for i, (b, liste) in enumerate(usages.items()):
            self.table_broches.setItem(i, 0, QTableWidgetItem(b + (" ~" if b.startswith("D") and int(b[1:]) in PWM_UNO else "")))
            self.table_broches.setItem(i, 1, QTableWidgetItem(", ".join(dict.fromkeys(u[0] for u in liste))))
            self.table_broches.setItem(i, 2, QTableWidgetItem(", ".join(dict.fromkeys(
                f"{u[1]}:{u[2]}" for u in liste if u[1])) or "automatique"))

    # --- résistance LED -----------------------------------------------------
    def _page_resistance(self):
        self.alim = QDoubleSpinBox(minimum=1, maximum=24, value=5.0, singleStep=0.1, suffix=" V", decimals=2)
        self.type_led = QComboBox()
        for nom, vf in LEDS:
            self.type_led.addItem(f"{nom} (≈ {vf:g} V)", vf)
        self.vf = QDoubleSpinBox(minimum=0.5, maximum=12, value=2.0, singleStep=0.1, suffix=" V", decimals=2)
        self.courant_ma = QDoubleSpinBox(minimum=1, maximum=100, value=15, singleStep=1, suffix=" mA", decimals=1)
        self.type_led.currentIndexChanged.connect(lambda: self.vf.setValue(self.type_led.currentData()))
        for w in (self.alim, self.vf, self.courant_ma):
            w.valueChanged.connect(self._calculer)
        f = QFormLayout(fieldGrowthPolicy=QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        for w in (self.alim, self.type_led, self.vf, self.courant_ma):
            w.setMinimumWidth(200)
        f.addRow("Tension d'alimentation :", self.alim)
        f.addRow("Couleur de la LED :", self.type_led)
        f.addRow("Tension de la LED (Vf) :", self.vf)
        f.addRow("Courant voulu :", self.courant_ma)
        self.resultat = QLabel(textFormat=Qt.TextFormat.RichText, wordWrap=True)
        self.anneaux = _Anneaux()
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(6, 14, 6, 6)
        v.addLayout(f)
        v.addSpacing(10)
        v.addWidget(self.resultat)
        v.addWidget(self.anneaux)
        v.addWidget(QLabel("Formule : R = (V alim − Vf) ÷ I. On choisit la valeur normalisée juste au-dessus : "
                           "le courant reste sous ta cible.", objectName="discret", wordWrap=True))
        v.addStretch()
        self._calculer()
        return page

    def _calculer(self):
        t = self.t
        r = calcul_led(self.alim.value(), self.vf.value(), self.courant_ma.value())
        icones = {"err": t["erreur"], "warn": AVERT, "info": t["texte2"]}
        html_ = ""
        if "r_norm" in r:
            a = anneaux(r["r_norm"])
            html_ = (f"<p style='font-size:15px'>Résistance : <b style='color:{t['accent']}'>{format_ohm(r['r_norm'])}"
                     f"</b> <span style='color:{t['texte2']}'>(calcul exact {r['r']:.0f} Ω)</span></p>"
                     f"<p>Courant réel : <b>{r['i_reel']:.1f} mA</b> · Puissance : {r['puissance'] * 1000:.0f} mW"
                     f"<br>Anneaux : {', '.join(COULEURS_ANNEAUX[x] for x in a)}, or</p>")
            self.anneaux.valeur = r["r_norm"]
        else:
            self.anneaux.valeur = 0
        html_ += "".join(f"<p style='color:{icones[n]}'>{'⚠ ' if n != 'info' else ''}{x}</p>" for n, x in r["alertes"])
        self.resultat.setText(html_)
        self.anneaux.update()

    def definir_theme(self, t):
        self.t = t
        if getattr(self, "courant", None):
            self._montrer(self.courant["id"])
        self._calculer()
