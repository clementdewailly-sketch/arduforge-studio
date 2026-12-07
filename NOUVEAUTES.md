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
