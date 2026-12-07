# Cuivre Studio

*Anciennement ArduForge Studio.* Logiciel indépendant pour cartes compatibles Arduino® (Arduino® est une marque d'Arduino SA ; Cuivre Studio n'y est pas affilié).

Environnement de bureau (Windows) pour programmer des cartes Arduino/ESP en C++ :
projets, en-têtes `.h`, compilation, téléversement sécurisé, moniteur série,
et consultation des projets depuis l'iPhone.

## Installation (Windows) — recommandé

Télécharge et lance **CuivreStudio-Setup-x.y.z.exe** depuis
https://github.com/clementdewailly-sketch/arduforge-releases/releases/latest :
icône sur le Bureau, pas besoin de Python. Les nouvelles versions sont proposées par un bandeau
dans l'appli (ou menu **Aide > Rechercher les mises à jour**) ; rien ne s'installe sans ton accord,
ni pendant un téléversement. Publication des versions : voir `MISE_EN_PLACE.md`.

## Installation pour le développement

1. Installer **Python 3.11+** (python.org, cocher « Add to PATH »).
2. Installer **arduino-cli** (outil officiel) : `winget install ArduinoSA.CLI`
3. Dans ce dossier : `pip install -r requirements.txt` puis `python main.py`
   (PySide6, anthropic, keyring, qrcode)
4. Premier lancement : panneau **Carte** > « Installer le support d'une carte… » > `arduino:avr`
   (Uno, Nano, Mega). Pour ESP32/ESP8266 : Outils > Paramètres > « Ajouter ESP32 / ESP8266 », puis installer `esp32:esp32`.

L'installateur `.exe` est construit automatiquement par GitHub (voir `MISE_EN_PLACE.md`).

## Fonctions

| Raccourci | Action |
|---|---|
| Ctrl+Maj+N | Nouveau projet |
| Ctrl+Maj+H | Nouvel en-tête `.h` (+ `.cpp` optionnel, à la racine ou dans `src/`) |
| Ctrl+R | Vérifier / compiler |
| Ctrl+U | Téléverser |
| Ctrl+S | Enregistrer |

- **Interface modulable** : tous les panneaux (Projets, Carte, Notes, Sortie, Moniteur) se déplacent,
  s'empilent en onglets, se détachent ou se masquent (menu Affichage). La disposition est mémorisée.
- **Détection auto** : brancher/débrancher une carte met à jour la liste des ports.
- **Erreurs** : double-clic sur une ligne d'erreur dans « Sortie » → ouvre le fichier à la bonne ligne.
- **Notes du projet** : câblage, à faire… enregistrées dans `projet.json`.

## Sécurité

- Compilation **puis** téléversement du binaire exact qui vient d'être compilé, avec **relecture** (`--verify`).
- Nouvelle détection juste avant l'envoi : alerte bloquante si la carte branchée ne correspond pas à la carte choisie.
- Checklist matérielle (câblage, tensions, alimentation) avant téléversement.
- Le moniteur série est fermé automatiquement pendant l'envoi (puis rouvert).
- Sauvegarde zip automatique avant chaque téléversement (`.sauvegardes/`, 20 dernières).
- Suppression = déplacement vers `.corbeille/` ; le `.ino` principal est protégé.
- Noms de fichiers validés (pas de `..`, pas de noms réservés Windows), écritures atomiques.
- Aucune commande passée par un shell ; délais maximum sur chaque opération.

## Complétion automatique

Pendant la frappe, une liste propose tes variables, fonctions, constantes et classes (de tous les fichiers
du projet), l'API Arduino avec ses paramètres, les mots-clés C++ et les raccourcis de code.
**Tab / Entrée** = valider, **↑ ↓** = choisir, **Échap** = fermer, **Ctrl+Espace** = ouvrir à la demande.
Après `Serial.` ou `Wire.`, la liste montre leurs fonctions.

## Accueil : projets et bibliothèque de modules

**⌂ Accueil** (Ctrl+Maj+O) ouvre le menu principal en plein écran :
- **Projets** : nouveau, ouvrir, renommer (dossier et .ino renommés ensemble), dupliquer, importer un sketch
  existant (copie), supprimer (vers `.corbeille`).
- **Modules** : ta bibliothèque de modules `.h` / `.cpp` hors projets (dossier `_Modules` du dossier des projets).
  « Ajouter au projet » copie le module dans le projet ouvert et peut ajouter le `#include`.

Dans l'explorateur, **Importer ▾** ajoute un module depuis la bibliothèque ou depuis des fichiers du PC ;
clic droit sur un fichier → **Copier dans ma bibliothèque de modules**. Les fichiers sont vérifiés
(code texte, noms valides) et rien n'est remplacé sans confirmation (l'ancien part dans la corbeille).

## Couleurs du code

Affichage > Apparence > **Personnaliser les couleurs** : 31 couleurs réglables, plus le gras des mots-clés.

Onglet **Couleurs du code** : un preset par catégorie (variables, fonctions, constantes, classes, mots-clés, chaînes,
nombres, commentaires, #include, fonctions Arduino), qui garde sa couleur quel que soit le thème. Le même onglet
Général règle les animations (Complètes, Réduites, Désactivées), le profil de transition (Onde, Balayage
lumineux, Glissé, Zoom doux, Fondu), leur amplitude et l'onde au clic sur les boutons.
Les thèmes **VS Code sombre** et **VS Code clair** reprennent les couleurs de Visual Studio Code. Le groupe
**« Tes symboles et constantes »** colore à part les constantes (`OUTPUT`, `INPUT`, `HIGH`, `LED_BUILTIN`,
tes `#define` et `const`), tes variables, tes fonctions et tes classes — y compris celles des modules importés.

## Raccourcis de code

Panneau **Raccourcis** (Ctrl+J, ou bouton { } Raccourcis) : 31 morceaux de code prêts à l'emploi
(conditions, boucles, fonctions, Arduino, données/classes), avec recherche et aperçu. Double-clic ou Entrée = insérer.

Dans le code, tape un **déclencheur** puis **Tab** :

Les déclencheurs et le code inséré sont en anglais, comme le C++ ; les explications restent en français.

| Déclencheur | Insère |
|---|---|
| `if`, `ifelse`, `elseif`, `switch`, `ternary` | conditions |
| `for`, `forr`, `foreach`, `while`, `dowhile` | boucles |
| `fn`, `fnret`, `fnbool`, `proto` | fonctions, déclaration pour .h |
| `setup`, `pin`, `output`, `button`, `debounce` | bases Arduino |
| `every`, `blink`, `analog`, `print`, `isr`, `pwm` | temps, capteurs, série |
| `array`, `struct`, `enum`, `class`, `guard`, `doc` | données, classes, en-têtes |

Les champs à remplir sont surlignés : **Tab** = suivant, **Maj+Tab** = précédent, **Échap** = terminer.
Un même nom (ex. le `i` d'une boucle) se recopie partout pendant la frappe. Le bouton **＋** crée tes propres
raccourcis (`${1:nom}` = champ, `$0` = position finale) ; un raccourci perso peut remplacer un intégré.

## Assistant Claude

Panneau **Assistant Claude** (Ctrl+L, ou bouton ✦ Assistant). Deux façons de le faire répondre (menu « Réponses via ») :

- **Mon compte Claude (Claude Code)** — *mode personnel du développeur, caché par défaut* (Anthropic n'autorise pas
  une appli distribuée à proposer la connexion avec un abonnement Claude ; activable sur son propre PC par
  Ctrl+Alt+Maj+C dans Outils > Paramètres). Sans clé API, avec un abonnement Pro, Max, Team ou Enterprise.
  Installe Claude Code une fois (`winget install Anthropic.ClaudeCode` dans PowerShell), puis clique sur
  « Se connecter » dans le panneau : la connexion se fait dans ton navigateur. Cuivre Studio lance Claude Code
  **sans aucun outil** : il ne peut ni lire tes fichiers, ni exécuter de commande, il répond seulement.
  Usage personnel, avec ton propre compte.
- **Clé API Anthropic** — crée une clé sur console.anthropic.com, puis colle-la dans Outils > Paramètres
  (elle est rangée dans le gestionnaire d'identifiants de Windows).

Claude voit le fichier ouvert, les autres fichiers du projet (même non enregistrés) et la dernière compilation.
Chaque modification proposée s'affiche d'abord en différence ; rien n'est appliqué, enregistré ni téléversé sans toi.
Clic droit dans le code → « Demander à Claude » pour une sélection.

## Aide aux paramètres et fiche au survol

- Dans les parenthèses d'un appel, une bulle affiche la signature, le paramètre en cours et son rôle en français.
- Au survol d'un nom : déclaration, fichier, ligne et commentaire. **Ctrl+clic** : aller à la définition.
- Parenthèses, crochets, accolades et guillemets se ferment tout seuls (désactivable dans Apparence > Éditeur).

## Aide au montage

Outils > **Aide au montage** (Ctrl+M) :

- 12 montages avec schéma, tableau des fils, matériel, consignes de sécurité et code d'exemple
  (insérable dans le fichier ouvert, ou ajouté aux notes du projet).
- **Broches de mon projet** : liste les broches utilisées et signale les conflits (D0/D1 avec Serial, A4/A5 avec I2C,
  PWM, interruptions, pinMode manquant…) — règles Arduino Uno / Nano.
- **Calcul de résistance LED** : valeur normalisée, courant réel, puissance et anneaux de couleur.

## App iPhone

Outils > **App iPhone…** → Activer → scanne le QR code → dans Safari : Partager → **Sur l'écran d'accueil**.
L'icône Cuivre ouvre tes projets en plein écran : notes, cartes, état de la dernière compilation /
du dernier téléversement, et tout le code coloré.

- Ta **bibliothèque de modules** y est visible, avec le code coloré de chaque fichier.
- **Partager** depuis l'iPhone : un fichier (AirDrop, Messages, Notes…), le texte brut à copier, un e-mail,
  ou tout un projet / module en `.zip`.
- Lien fixe (l'icône reste valable) ; « Nouveau lien » le révoque.
- Coche « Démarrer automatiquement » pour qu'elle soit toujours disponible quand Cuivre Studio est ouvert.
- Le PC doit être allumé avec Cuivre Studio ouvert, sur le même Wi-Fi. Réserve une IP fixe au PC dans ta box.
- Hors de chez toi : Tailscale (gratuit) sur le PC et l'iPhone.
- Lecture seule, protégée par un jeton secret. Alternative sans PC allumé : dossier des projets dans iCloud Drive.

## Structure d'un projet

```
MonProjet/
  MonProjet.ino     ← fichier principal (même nom que le dossier, règle Arduino)
  Moteur.h / .cpp   ← tes dépendances
  src/...           ← sous-dossier compilé aussi
  projet.json       ← carte, port, description, notes
  .sauvegardes/  .corbeille/  .build/
```

## Plein écran, nouveautés

- **F11** (Affichage > Plein écran) : tout l'écran pour le code, la disposition des panneaux est conservée.
- Après chaque mise à jour, une fenêtre présente les nouveautés (aussi dans Aide > Nouveautés).
- Premier lancement : fenêtre de bienvenue qui vérifie arduino-cli et propose de l'installer (winget).

## Sessions à plusieurs

Bouton **👥 Session** (Ctrl+Maj+S) :

- **Ouvrir une session** : ton PC héberge le projet. Donne le code (`XXXX-XXXX-XXXX`) aux invités ; accepte
  chaque arrivée ; règle les droits (✎ modifier, 💬 chat, ⤓ copie à la fin) ; « Retirer » pour exclure.
- **Rejoindre** : choisis la session trouvée sur ton réseau, entre le code et ton prénom.
- Édition simultanée (curseurs colorés), chat, « Annuler » limité à tes propres modifications.
- Portée : réseau local par défaut ; réseaux privés / VPN (Tailscale…) ou Internet (port à rediriger sur la box)
  avec avertissement. Windows peut demander d'autoriser l'appli sur le réseau : accepte pour les réseaux privés.
- Sécurité : TLS, code jamais transmis (preuve HMAC liée au certificat), droits vérifiés par l'hôte, noms de
  fichiers reçus contrôlés, sauvegarde du projet avant l'ouverture de la session.

## App iPhone hors ligne

Outils > App iPhone → scanne le QR code avec l'iPhone (même Wi-Fi) et suis la page :

1. **Télécharger le profil** → Réglages → Profil téléchargé → Installer, puis Réglages → Général → Informations →
   Réglages des certificats → activer *Cuivre Studio* (compare l'empreinte affichée sur la page).
2. **Ouvrir l'app hors ligne** → Partager → Sur l'écran d'accueil.

L'icône garde une copie des projets sur l'iPhone (lisible PC éteint) ; ↻ l'actualise quand le PC est joignable.
Le certificat ne vaut que pour les adresses de réseau local (contrainte de noms critique) ; il se retire dans
Réglages → Général → VPN et gestion de l'appareil. Garde une IP fixe au PC (ou l'option .local) : l'adresse
fait partie de l'identité de l'app.
