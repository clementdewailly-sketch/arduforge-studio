## Nouveautés de la 1.21.0

- **Référence analogique (AREF) contrôlée** : à chaque vérification, l'appli signale en rouge (aussi dans la
  fenêtre de téléversement) :
  - un `analogRead()` fait avant `analogReference(EXTERNAL)` : jusque-là, AREF est reliée au 5V à l'intérieur de la
    puce, et une tension déjà présente sur AREF crée un court-circuit qui peut détruire le convertisseur ;
  - EXTERNAL mélangée avec une autre référence (DEFAULT, INTERNAL…) dans le même programme.
  Elle repère aussi une référence qui n'existe pas sur la carte (INTERNAL1V1 sur un Uno, INTERNAL sur une Mega,
  analogReference sur ESP), et rappelle la tension permise sur AREF.
- **Batteries et convertisseurs dans le catalogue** (nouvelle catégorie Alimentation) : accu LiPo, accu 18650,
  4 piles AA, pile 9 V, module de charge TP4056 avec ou sans protection, élévateur MT3608 et abaisseur LM2596.
  Le Circuit contrôle l'endroit où chacun est branché :
  - une LiPo (4,2 V chargée) sur la broche 3,3 V, ou 4 piles AA neuves (6,4 V) sur la broche 5V : alerte rouge ;
  - une LiPo sur la broche 5V : tension trop faible, l'élévateur MT3608 est conseillé ;
  - une batterie sur l'alimentation externe : sa tension la plus haute est proposée pour le champ « Alim externe »,
    et une tension indiquée qui ne lui correspond pas est signalée ;
  - un TP4056 sans protection : risque de décharge profonde de l'accu ;
  - un convertisseur : rappel de régler sa sortie au multimètre avant de brancher, jusqu'à ce que « Sortie réglée et
    mesurée au multimètre » soit cochée.
- **Copie de secours automatique** : toutes les 30 secondes, tes modifications non enregistrées sont copiées à
  l'abri, hors du projet. Après un plantage ou une coupure de courant, l'appli te propose de les récupérer au
  lancement suivant : les fichiers s'ouvrent avec leur copie, sans être enregistrés (Ctrl+Z revient à la version
  du disque). « Plus tard » garde les copies, « Supprimer les copies » les efface.
- **Bande de progression animée** : pendant la compilation et le téléversement, une fine bande lumineuse aux
  couleurs du thème glisse sous la barre d'outils, avec l'étape dans la barre d'état. Sur ESP32 et ESP8266, elle
  se remplit selon le pourcentage réel d'écriture (« Téléversement · écriture 45 % », puis « vérification… »).
  À la fin, elle se remplit puis s'efface, ou passe au rouge en cas d'échec.
  Sans animations (Affichage > Apparence), elle reste fixe.

## Nouveautés de la 1.20.0

- **Radio nRF24L01 et écran e-paper dans le catalogue** :
  - nRF24L01 et sa version amplifiée PA/LNA (antenne externe) : branchés sur le 5V, ils s'affichent en rouge (au-delà
    de 3,6 V, le module est détruit). Les pics de plus de 100 mA de la version PA/LNA sur le 3,3 V d'un Uno ou d'un
    Nano sont signalés. Le condensateur de 10 µF à poser contre le module est rappelé et ajouté à la liste du
    matériel. Broches CE et CSN retrouvées dans `RF24 radio(7, 8);` ;
  - écran e-paper SPI (GxEPD2, 1,54 à 2,9") : ses signaux 3,3 V sont contrôlés sur les cartes 5 V, et ses broches
    sont retrouvées dans la déclaration de l'écran.
- **Usure de la mémoire repérée aussi dans tes fonctions** : une écriture en EEPROM (ou un enregistrement en flash
  sur ESP) faite dans une fonction que loop() appelle à chaque tour, par exemple `enregistrer();`, est maintenant
  signalée comme si elle était dans loop(). L'alerte indique la ligne de l'écriture et celle de l'appel. Un appel
  placé dans un if n'est pas signalé.
- **Marques de modification dans la marge** : un fin trait coloré à côté des numéros de ligne montre ce qui a changé
  depuis le dernier enregistrement : vert pour une ligne ajoutée, couleur d'accent pour une ligne modifiée, petit
  triangle rouge là où des lignes ont été supprimées. Les marques s'effacent en fondu quand tu enregistres, et
  disparaissent d'elles-mêmes si tu reviens au texte d'origine.
- **Panneau Circuit propre à toutes les largeurs** : il ne déborde plus quand on le rétrécit (il tient dès 300 px
  environ). Les listes de broches abrègent leur texte avec « … » (le texte complet apparaît en infobulle), et les
  lignes « Charge / Diode posée », « Carte alimentée par », « Alim externe » et « Conseils / Bibliothèque » passent
  en colonne quand la place manque. Un nom de composant trop long montre son début.

## Nouveautés de la 1.19.0

- **Usure de la mémoire signalée** : à chaque vérification, l'appli repère les écritures faites à chaque tour de
  loop(), sans condition :
  - `EEPROM.write()` sur les cartes Arduino (alerte rouge, aussi dans la fenêtre de téléversement) : chaque case
    ne supporte qu'environ 100 000 écritures, et write() la réécrit même si la valeur n'a pas changé. Elle peut
    être usée pour toujours en quelques minutes ;
  - `EEPROM.put()` et `EEPROM.update()`, qui usent la mémoire dès que la valeur change souvent (mesure, compteur) ;
  - sur ESP32 et ESP8266, `EEPROM.commit()` et les `put…()` de Preferences, qui effacent la mémoire flash.
  Une écriture placée dans un if (ou un else, while, switch) n'est pas signalée.
- **Entrée flottante** : le Circuit signale un bouton, un contact ou un capteur à sortie à collecteur ouvert (effet
  Hall, bouton SW d'un joystick ou d'un encodeur) que le code lit en `pinMode(…, INPUT)`, ou sans pinMode, sans
  résistance de tirage. La lecture changerait au hasard : passe en `INPUT_PULLUP`, ou pose une résistance de
  10 kΩ vers le 5V (vers le 3,3 V sur les cartes 3,3 V).
- **Courant par groupe de broches pour Leonardo et Micro** : les 4 groupes de ports de l'ATmega32U4 (C6–C7,
  D0–D7, B0–B7 et E6, F) supportent chacun 100 mA au plus. Rouge au-delà, orange à partir de 75 %, comme sur
  Uno et Mega.
- **Éditeur embelli** :
  - l'accolade, la parenthèse ou le crochet correspondant s'allume quand le curseur touche l'un des deux (en
    rouge s'il n'a pas de partenaire), sans tenir compte des commentaires et des chaînes ;
  - de fins guides d'indentation verticaux montrent chaque bloc, et celui du bloc `{ }` où tu te trouves prend la
    couleur d'accent du thème.
  Désactivable dans Affichage > Apparence > Éditeur.

## Nouveautés de la 1.18.0

- **Alimentation de la carte contrôlée** : dans le panneau Circuit, la ligne « Carte alimentée par » indique d'où
  vient le courant de la carte : port USB, jack ou Vin (RAW sur Pro Mini, VIN sur les ESP), broche 5V, ou l'alim
  externe du circuit branchée sur Vin. Avec la tension, le Circuit vérifie :
  - Uno, Mega, Nano, Leonardo, Micro : 7 à 12 V conseillés sur le jack ou Vin, rouge au-delà de 20 V ;
  - cartes ESP : 5 V sur VIN, rouge au-delà de 6 V ; broche 5V d'une carte Arduino : rouge au-delà de 5,5 V
    (elle ne passe par aucun régulateur) ;
  - le régulateur qui chauffe trop (par exemple deux servos alimentés par le 5V d'un Uno branché sur 12 V) ;
  - un rappel de ne pas brancher l'USB en même temps qu'une alimentation sur la broche 5V ou VIN.
  La plage conseillée s'affiche à côté du champ, et l'alimentation apparaît dans la liste du matériel.
- **Diode de roue libre vérifiée** : les transistors (TIP120, MOSFET IRLZ44N, module MOSFET) ont une liste
  « Charge ». Si c'est une bobine (moteur, pompe, relais, électrovanne), choisie à la main ou devinée d'après les
  noms du code (POMPE, MOTEUR…), le Circuit rappelle en orange la diode 1N4007 jusqu'à ce que « Diode posée » soit
  cochée, et la diode est ajoutée à la liste du matériel.
- **8 nouveaux composants dans le catalogue** : écrans couleur TFT ST7735 et ILI9341, radio LoRa SX1278 / RFM95,
  module Wi-Fi ESP-01, capteur de distance laser VL53L0X, capteur de luminosité BH1750, capteur de pluie et module
  MOSFET. Leurs signaux 3,3 V sont contrôlés sur les cartes 5 V, et le courant tiré du 3,3 V par le LoRa ou
  l'ESP-01 est signalé.
- **Miniature du circuit sur l'Accueil** : chaque projet affiche un aperçu de son schéma aux couleurs du thème, qui
  s'éclaire au survol. Les projets sans circuit ont un emplacement en pointillés.

## Nouveautés de la 1.17.0

- **Tension de l'alimentation externe** : dès qu'un composant est branché sur l'alimentation externe, le panneau
  Circuit affiche un champ « Alim externe » où tu indiques sa tension (4 piles AA = 6 V, pile 9 V, bloc 12 V…).
  Chaque composant branché dessus est alors contrôlé : un servo sur 12 V est signalé en rouge (il serait détruit),
  un pont en H sous sa tension minimale en orange. Tant que la tension n'est pas indiquée, une remarque te le
  rappelle. La tension apparaît aussi dans la liste du matériel, pour l'assistant et dans l'app iPhone.
- **Courant par groupe de broches** (Uno, Nano, Pro Mini, Mega, Mega ADK) : en plus de la limite par broche et du
  total de la puce, le Circuit additionne le courant de chaque groupe de broches de la puce, qui a sa propre
  limite dans la fiche technique :
  - ATmega328P (Uno, Nano, Pro Mini) : 150 mA pour D0–D4 et A0–A5, 150 mA pour D5–D13 ;
  - ATmega2560 (Mega) : 200 mA ou 100 mA selon le groupe (ports E et G5 : D0–D5 ; ports F et K : A0–A15…).
  Rouge au-delà de la limite, orange à partir de 75 %.
- **Le moniteur série explique les redémarrages** des ESP32 et ESP8266 dans un bandeau au-dessus du texte :
  - baisse de tension (« Brownout detector was triggered ») : l'alimentation ne suit pas, et que faire ;
  - plantage (« Guru Meditation », « Exception (28) ») avec le type d'erreur, pile pleine ;
  - chien de garde (« Task watchdog », « Soft WDT reset », « rst cause:4 ») : une boucle bloque la carte ;
  - redémarrage en boucle (3 démarrages en moins de 30 secondes), souvent une alimentation qui s'effondre.
  Le compteur (×2, ×3…) montre si le problème se répète ; « Effacer » ou une nouvelle connexion le remet à zéro.
- **Schéma du circuit interactif** : au survol d'un composant, ses fils s'illuminent d'un halo et le reste du
  schéma s'estompe en fondu. Un clic fait défiler le panneau jusqu'à sa fiche, qui s'entoure un instant d'un cadre
  aux couleurs du thème. Ça marche aussi dans le grand format.

## Nouveautés de la 1.16.0

- **Courant tiré des broches** : le Circuit additionne le courant des composants branchés directement sur une
  broche (LED, LED RGB, buzzer, fiches sans alimentation). Il signale :
  - une broche au-delà des 20 mA conseillés (orange), ou de sa limite absolue (rouge : 40 mA sur Uno, Nano,
    Mega, Leonardo, ESP32 ; 12 mA sur ESP8266) : passe alors par un transistor ou un module ;
  - sur les cartes AVR (Uno, Nano, Pro Mini, Mega, Leonardo, Micro), un total de toutes les broches proche ou
    au-delà des 200 mA que la puce supporte.
  Les alertes rouges apparaissent aussi dans la Sortie et dans la fenêtre de téléversement.
- **Liste du matériel dans l'app iPhone** : chaque projet affiche sa liste du matériel (carte, composants,
  résistances avec leur valeur, fils), lisible même PC éteint, avec un bouton « Copier la liste ».
- **Schéma du circuit en image** : bouton « Enregistrer l'image… » dans le grand format du schéma. Le PNG est en
  double résolution, aux couleurs du thème ou sur fond clair pour l'imprimer.
- **Un Accueil plus parlant** : chaque projet affiche le nom de sa carte en clair (« Arduino Uno » au lieu de
  « arduino:avr:uno ») et une pastille Circuit avec le nombre de composants. Son point est vert si tout va bien,
  orange s'il y a une remarque, rouge si le matériel risque d'être abîmé. L'app iPhone affiche aussi le nom
  de la carte en clair.

## Nouveautés de la 1.15.0

- **Deux sorties face à face** : le Circuit signale en rouge une broche que ton code met en sortie
  (pinMode OUTPUT, analogWrite, tone) alors qu'un composant y envoie déjà son signal : Echo du HC-SR04,
  bouton, potentiomètre, sortie d'un capteur, TX d'un module. Les deux sorties se court-circuitent et peuvent
  abîmer la broche ; l'alerte apparaît aussi dans la Sortie et dans la fenêtre de téléversement.
- **Contrôle des broches pour ESP32-S2 et ESP32-C6** (jusqu'ici non jugées), dans le code comme dans le Circuit :
  - les broches reliées à la mémoire flash (GPIO 26 à 32 sur S2, 24 à 30 sur C6) : alerte rouge ;
  - les lignes USB D-/D+ (GPIO 19 et 20 sur S2, 12 et 13 sur C6) : les utiliser coupe le port USB intégré ;
  - les broches lues au démarrage (GPIO 0, 45, 46 sur S2 ; 8, 9, 15 sur C6) ;
  - sur S2, le GPIO 46 en entrée seulement et l'ADC2 (GPIO 11 à 20) inutilisable avec le Wi-Fi ;
    sur C6, analogRead seulement sur les GPIO 0 à 6.
- **Liste du matériel** (bouton ☰ Matériel du panneau Circuit) : la carte, les composants, les résistances
  en série et de tirage avec leur valeur pour ta carte, l'alimentation externe si besoin, la plaque d'essai et
  le nombre de fils. À copier, ou à enregistrer en texte (.txt) ou en tableau pour Excel (.csv).
- **Des fiches de composants plus lisibles** : une icône dessinée et une pastille colorée par catégorie
  (sorties, capteurs, écrans, moteurs, communication…), dans les couleurs du thème choisi, et un liseré à gauche
  de chaque fiche : rouge si le composant risque d'être abîmé, orange s'il y a une remarque, vert si tout va bien.
- Correction : dans les fiches, les apostrophes des conseils et des dangers s'affichaient sous forme de code.

## Nouveautés de la 1.14.0

- **Circuit du projet** (bouton ◫ Circuit, Outils > Circuit du projet, Ctrl+Shift+K) : la vue d'ensemble de ton
  montage, avant de brancher quoi que ce soit.
  - **Ajoute un composant par son nom** : « HC-SR04 », « servo », « écran OLED », « DHT22 », « relais »…
    47 composants courants sont décrits et vérifiés, hors ligne : broches, tension d'alimentation,
    consommation, adresses I2C, résistances à prévoir, conseils et dangers.
  - **Composant absent du catalogue** : Claude propose sa fiche (clé API nécessaire). Elle reste marquée
    « à vérifier » jusqu'à ce que tu la compares avec la fiche technique.
  - **Branché d'après ton code** : les broches sont retrouvées dans tes constantes (TRIG_PIN, LED_ROUGE…) et
    dans les bibliothèques (NewPing, Servo.attach, DHT, NeoPixel, Stepper, SD.begin…). Chaque broche peut être
    choisie à la main dans sa liste ; « Auto » revient à ce que dit le code.
  - **Schéma mis à jour en direct** quand tu tapes ton code ou changes de carte, avec les résistances en série et
    de tirage, et un **grand format** à part.
  - **Contrôles avant de brancher** : composant 3,3 V sur le 5V, signal de 5 V vers une carte 3,3 V (ESP32,
    ESP8266…), deux composants sur la même broche, adresses I2C en double, entrée analogique ou PWM
    manquante, broches de flash, USB et démarrage des ESP, consommation du 5V et du 3,3 V, masse commune avec
    une alimentation externe, broche utilisée par le code sans composant.
  - Les problèmes qui peuvent abîmer le matériel apparaissent aussi dans la Sortie et dans la fenêtre de
    téléversement.
- Le circuit est rangé dans le projet (circuit.json). L'assistant Claude le connaît, et l'app iPhone l'affiche
  dans chaque projet pour câbler téléphone en main.
- **Aide au montage** : bouton « Ajouter au circuit du projet » sur chaque montage.

## Nouveautés de la 1.13.0

- **Contrôle des broches pour ESP32-S3 et ESP32-C3** (jusqu'ici non jugées). L'appli te signale :
  - les broches reliées à la mémoire flash (GPIO 26 à 32 sur S3, 12 à 17 sur C3) : les utiliser fait planter la
    carte (alerte rouge, aussi dans la fenêtre de téléversement) ;
  - les lignes USB D-/D+ (GPIO 19 et 20 sur S3, 18 et 19 sur C3) : les utiliser coupe le port USB intégré, donc le
    moniteur série et le téléversement par ce port ;
  - sur S3, les GPIO 33 à 37 sur les modules à PSRAM octale (N8R8, N16R8…) ;
  - les broches lues au démarrage (GPIO 0, 3, 45, 46 sur S3 ; 2, 8, 9 sur C3) ;
  - analogRead sur l'ADC2 avec le Wi-Fi actif, ou sur une broche non analogique ; IRAM_ATTR manquant sur une
    fonction d'interruption.
- **Conflits de minuteries** (Uno, Nano, Pro Mini, Mega) : alerte quand tone() coupe le PWM de certaines broches
  (3 et 11 sur Uno/Nano) ou quand la bibliothèque Servo coupe analogWrite (9 et 10 sur Uno/Nano), pour éviter une
  LED ou un moteur qui ne répond plus comme prévu.
- **Moniteur série** :
  - case **Heure** : l'heure de réception (à la milliseconde) devant chaque ligne ;
  - bouton **Enregistrer…** : le contenu en texte (.txt), ou les nombres reçus en tableau (.csv) prêt pour Excel,
    avec une colonne par valeur et l'heure si elle est affichée.
- **Mise en forme du code** (Croquis > Mettre en forme le code, Ctrl+T, ou clic droit dans l'éditeur) : remet
  l'indentation d'aplomb selon les accolades (switch / case, if sans accolades compris), en une seule étape
  annulable avec Ctrl+Z. Seuls les espaces au début des lignes changent ; les lignes #… sont laissées telles quelles.

## Nouveautés de la 1.12.0

- **Contrôle des broches pour ESP32, ESP8266, Leonardo et Micro**. L'appli te signale :
  - les GPIO 6 à 11, reliés à la mémoire flash : les utiliser fait planter la carte (alerte rouge, aussi dans la
    fenêtre de téléversement) ;
  - sur ESP32, les GPIO 34 à 39 utilisés en sortie (ce sont des entrées uniquement) ou avec INPUT_PULLUP (pas de
    résistance de tirage interne) ;
  - les broches lues au démarrage (GPIO 0, 2, 5, 12, 15 sur ESP32 ; D3, D4, D8 sur ESP8266) : un composant qui les
    force au mauvais niveau empêche la carte de démarrer ;
  - analogRead sur l'ADC2 de l'ESP32 alors que le Wi-Fi est actif (il ne fonctionne plus), ou sur une broche non
    analogique ; sur ESP8266, A0 limitée à 1 V (module nu) ou 3,3 V (NodeMCU, D1 mini), jamais 5 V ;
  - les noms D0 à D8 de l'ESP8266 sont compris ; sur Leonardo et Micro, les broches 0 et 1 sont celles de Serial1
    (l'USB est séparé).
  Les ESP32-S2, S3, C3… ne sont pas encore jugés, pour ne jamais donner d'alerte fausse.
- **Contrôle des interruptions** (attachInterrupt), à chaque vérification :
  - delay(), Serial.print ou une attente sur millis() dans la fonction d'interruption (la carte se bloque) ;
  - variable modifiée dans l'interruption et lue ailleurs sans volatile ;
  - broche sans interruption sur la carte choisie (ex. broche 5 sur Uno), ou attachInterrupt(0, …) écrit avec un
    numéro d'interruption au lieu de digitalPinToInterrupt(broche) ;
  - sur ESP32, fonction d'interruption sans IRAM_ATTR.
- **Moniteur série à la bonne vitesse** : il prend tout seul la vitesse de Serial.begin(…) de ton projet (nombre,
  #define ou constante). Si tu en choisis une autre, « ⚠ code : 115200 » s'affiche à côté pour expliquer les
  caractères illisibles.
- **Gestionnaire de bibliothèques** (Croquis > Bibliothèques…, Ctrl+Maj+I) : recherche par nom ou par composant,
  fiche avec auteur, version et description, onglet « Installées » avec les mises à jour disponibles, installation
  (avec les bibliothèques nécessaires), mise à jour et désinstallation. Les bibliothèques fournies avec une carte ne
  peuvent pas être désinstallées.

## Nouveautés de la 1.11.0

- **Contrôle des broches** à chaque vérification et avant chaque téléversement (Uno, Nano, Pro Mini, Mega ;
  contrôles généraux pour les autres cartes). L'appli te signale :
  - deux noms pour la même broche (ex. LED et buzzer sur 9) : risque de court-circuit entre deux sorties ;
  - une sortie sur les broches 0 et 1 alors que Serial est utilisé (liaison USB) ;
  - digitalWrite sans pinMode(…, OUTPUT), analogWrite sur une broche sans PWM, analogRead sur une broche non
    analogique, A6/A7 du Nano utilisées en numérique, broche qui n'existe pas sur la carte.
  Les remarques s'affichent dans la Sortie (double-clic pour aller à la ligne) ; celles qui touchent au matériel
  apparaissent aussi dans la fenêtre de téléversement, avec une case à cocher. Ton code n'est jamais modifié.
- **Jauges mémoire** dans la barre d'état après chaque compilation : Flash et RAM, avec alerte quand la RAM
  dépasse 75 % (au-delà, la carte peut planter au hasard) et l'astuce F("…") pour l'alléger.
- **Traceur série** (bouton 📈 Traceur du moniteur série) : les nombres envoyés par Serial.println deviennent des
  courbes en direct, jusqu'à 8 à la fois, avec légende et dernière valeur. Formats : « 512 », « 12,34 » ou
  « temp:21.5 hum:40 ». Décocher « Défilement auto » fige les courbes.
- **Rechercher / remplacer** : Ctrl+F dans le fichier ouvert, Ctrl+Shift+F dans tout le projet. Respect des
  majuscules, mot entier, expressions régulières ; Entrée passe au résultat suivant. « Remplacer tout » modifie
  les fichiers sans les enregistrer : Ctrl+Z annule dans chacun.

## Nouveautés de la 1.10.0

- **Animations plus fluides** : elles suivent maintenant la fréquence de ton écran (60, 120, 144 Hz…) au lieu
  d'être limitées à 60 images/s, et durent un peu plus longtemps pour un rendu plus doux. Une image sautée ne
  ralentit plus l'animation : sa position suit le temps réel.
- **Défilement doux à la molette** dans les listes, l'explorateur, l'assistant et les fenêtres : le contenu
  glisse au lieu de sauter (le pavé tactile et l'éditeur de code ne changent pas).
- **Bulles d'aide plus lisibles** dans l'éditeur (survol et parenthèses) : type du symbole en couleur, code
  coloré comme dans l'éditeur sur son fond, paramètre en cours surligné avec son numéro (« paramètre 2 / 3 »),
  liste des paramètres avec leur rôle, constantes comme HIGH ou OUTPUT colorées dans les explications.
  Dans tes commentaires, `code` et **gras** sont mis en forme.
- **Infobulles des boutons** : nom en clair et raccourci clavier mis en valeur (ex. Ctrl+U).

## Nouveautés de la 1.9.0

- **Thèmes minerais**, chacun en version **sombre et claire** : Cuivre, Émeraude, Diamant, Rubis, Saphir,
  Améthyste, Or et Obsidienne.
- **Chaque minerai a son ambiance** (profil de transition « Selon le thème », par défaut) :
  facettes taillées pour l'Émeraude, éclat prismatique et étincelles au clic pour le Diamant, braises pour le
  Rubis, onde profonde pour le Saphir, cristaux de géode pour l'Améthyste, paillettes scintillantes pour l'Or,
  reflet sur verre noir pour l'Obsidienne. Chaque effet reste aussi disponible seul.

## Nouveautés de la 1.8.0

- **Polices d'écriture** (Affichage > Apparence > Éditeur), embarquées dans l'appli (licence libre OFL), donc
  identiques sur tous les PC :
  - code : Cascadia Code, JetBrains Mono, Fira Code, IBM Plex Mono, Consolas, ou toute autre police du PC ;
  - interface : Inter, IBM Plex Sans, Segoe UI Variable (Windows 11) ou la police de Windows ;
  - **ligatures** du code (≠, →, ≥…) activables ; le texte enregistré ne change pas.
- Correction : ouvrir « Apparence » pouvait remplacer la police du code par Courier New. Elle revient
  automatiquement à Consolas.

## Nouveautés de la 1.7.0

- **App iPhone hors ligne** : tes projets et modules restent lisibles sur l'iPhone **même PC éteint**, jusqu'à
  la prochaine actualisation (↻ quand le PC est allumé). Sans abonnement ni compte.
  - Installation guidée par le QR code (Outils > App iPhone) : un certificat de ce PC à installer une fois,
    puis « Sur l'écran d'accueil ».
  - Le certificat est **bridé au réseau local** (10.x, 172.16-31.x, 192.168.x, Tailscale, noms en .local) : il
    ne peut pas servir à lire tes autres sites. Sa clé reste dans le coffre de Windows. Retirable à tout moment.
  - Code coloré, recherche, partage et copie d'un fichier ; état « À jour » ou « Hors ligne · copie du … ».
  - Toujours en lecture seule : rien ne peut être modifié ni téléversé depuis l'iPhone.

## Nouveautés de la 1.6.0

- **Sessions à plusieurs** (bouton 👥 Session, Ctrl+Maj+S) : ton PC héberge le projet, les autres le rejoignent
  avec un code de session. Aucun compte et aucun service en ligne : les fichiers restent chez toi.
  - **Édition simultanée** du même fichier, sans conflit, avec le curseur et le prénom de chacun ; « Annuler »
    n'annule que tes propres modifications.
  - **Chat** intégré au panneau Session.
  - **L'hôte décide** : il accepte chaque arrivée, règle les droits de chacun (modifier, chat, copie à la fin),
    peut retirer quelqu'un ou supprimer un message.
  - **À la fin**, l'hôte garde (ou non) les modifications ; ceux qu'il autorise reçoivent une copie du projet.
  - **Sécurité** : connexion chiffrée, code jamais envoyé sur le réseau, réseau local uniquement par défaut.
    Ouverture possible aux réseaux privés / VPN ou à Internet, avec un avertissement clair.
  - Pendant une session, un invité peut vérifier le code mais pas le téléverser sur sa carte : il récupère
    d'abord une copie stable.

## Nouveautés de la 1.5.0

- **ArduForge Studio devient Cuivre Studio**, avec un nouveau logo (une piste de circuit en cuivre). Tes projets,
  réglages, thèmes et raccourcis perso sont conservés.
- **Thème Cuivre** aux couleurs de la marque (thème par défaut des nouvelles installations). Le thème « Arduino »
  s'appelle désormais « Atelier ».
- **Plein écran** : F11 (Affichage > Plein écran), la disposition des panneaux est conservée.
- **Bienvenue** au premier lancement : l'essentiel sur la sécurité de ta carte, vérification d'arduino-cli et
  installation en un clic.
- **Nouveautés** affichées une fois après chaque mise à jour (et dans Aide > Nouveautés).
- **À propos** refait : confidentialité (aucune télémétrie), composants tiers et leurs licences.
- **Installateur** aux couleurs de l'appli, en thème sombre, avec la page des nouveautés avant l'installation.
- Boîtes de message aux couleurs du thème (icônes comprises).
- L'assistant Claude fonctionne avec une clé API Anthropic personnelle.

## Nouveautés de la 1.4.0

- **Profils de transition** (Affichage > Apparence > Général > Transitions, bouton « ▶ Essayer ») :
  - **Onde** : la nouvelle vue se révèle dans un cercle qui part de l'endroit où tu as cliqué, avec des anneaux
    qui filent comme un impact sur l'eau, dans la couleur d'accent du thème. Leur taille suit celle de la fenêtre.
  - **Balayage lumineux** : un bord incliné traverse l'écran avec une lueur d'accent.
  - **Glissé**, **Zoom doux** et **Fondu**.
- **Amplitude** réglable : Discrète, Normale ou Forte.
- **Onde au clic** sur les boutons et les onglets (désactivable).
- Toutes les transitions restent courtes et ne bloquent jamais l'interface ; « Animations : Désactivées » coupe tout.

## Nouveautés de la 1.3.2

- **Transitions fluides aux couleurs du thème** : passage Accueil ↔ éditeur, onglets Projets/Modules, onglets des
  fenêtres (Apparence, Aide au montage…) et panneaux qui s'ouvrent glissent et apparaissent en fondu ; le trait
  d'accent glisse jusqu'à l'onglet choisi ; les fenêtres (Paramètres, Apparence…) arrivent en douceur.
  Toujours réglable dans Affichage > Apparence (Complètes, Réduites, Désactivées).
- **Modules en un seul .h** : un en-tête sans .cpp est reconnu comme un module à part entière dans le panneau Projet
  (« module .h seul »), comme dans la bibliothèque.
- **Schémas de montage sans ambiguïté** : un seul fil (et une seule couleur) par connexion électrique, des points
  aux vraies jonctions, des fils qui ne se superposent jamais, un tracé calculé pour croiser le moins possible, et
  les résistances partagées dessinées comme un composant.

## Nouveautés de la 1.3.1

- **Parenthèses automatiques** : taper ( [ { " ou ' ajoute le caractère fermant, le curseur se place entre les deux.
  Taper le fermant passe par-dessus, Retour arrière entre deux caractères vides supprime la paire, et une sélection
  est entourée. Entrée entre { } ouvre un bloc indenté. Rien n'est ajouté dans un commentaire, une chaîne ou juste
  avant un mot. Désactivable dans Affichage > Apparence > Éditeur.

## Nouveautés de la 1.3.0

- **Aide aux paramètres** : dans les parenthèses d'un appel, une bulle montre la signature avec le paramètre en cours
  en surbrillance et son explication en français (fonctions Arduino, Serial/Wire/String et tes propres fonctions,
  même déclarées dans un autre fichier du projet).
- **Fiche au survol** : passe la souris sur une variable, une fonction, une constante ou une fonction Arduino pour voir
  sa déclaration, son fichier, sa ligne et son commentaire. **Ctrl+clic** ouvre la définition.
- **Presets de couleurs par catégorie** (Affichage > Apparence > Couleurs du code) : 66 presets pour 11 catégories
  (variables, fonctions, constantes, classes, mots-clés, chaînes, nombres, commentaires, #include, fonctions
  Arduino), indépendants du thème, avec aperçu en direct.
- **Fluidité** : survols animés, fondus courts des fenêtres et des bulles, infobulles plus réactives, notifications
  discrètes (enregistrement, compilation, téléversement). Réglage Complètes / Réduites / Désactivées.
- **Compte Claude sans clé API** : l'assistant peut répondre via ton abonnement Claude (Pro, Max, Team, Enterprise)
  grâce à Claude Code, lancé sans aucun outil (il ne peut ni lire tes fichiers ni exécuter de commande).
- **Aide au montage** (Outils > Aide au montage, Ctrl+M, bouton ⚡ Montage) : 12 schémas de branchement dessinés
  (LED, bouton, potentiomètre, servo, buzzer, photorésistance, DHT22, HC-SR04, LCD I2C, relais, L298N, transistor +
  diode), avec matériel, consignes de sécurité et code d'exemple ; analyse des broches de ton projet (conflits
  Serial, I2C, PWM, interruptions) ; calcul de la résistance d'une LED avec ses anneaux de couleur.
