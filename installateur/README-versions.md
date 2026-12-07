# Cuivre Studio

Environnement de programmation en C++ pour cartes compatibles Arduino® et ESP, pensé pour protéger ta carte,
ton PC et tes composants. Windows 10 / 11 (64 bits). *Anciennement ArduForge Studio.*

## Installer

1. Ouvre la dernière version dans **Releases** (à droite).
2. Télécharge **`CuivreStudio-Setup-x.y.z.exe`** et lance-le : installation pour ton compte, sans droits administrateur.
3. Windows peut afficher « Windows a protégé votre ordinateur » (l'installateur n'est pas signé) :
   clique sur **Informations complémentaires → Exécuter quand même**. Tu peux vérifier le fichier avec
   l'empreinte SHA-256 publiée à côté (`.sha256`).
4. Au premier lancement, l'appli vérifie **arduino-cli** et propose de l'installer.

Les mises à jour se font ensuite depuis l'appli, qui vérifie l'empreinte de chaque installateur.

Les fichiers `ArduForge-Setup-…` sont des copies destinées aux anciennes versions de l'appli ; utilise `CuivreStudio-Setup-…`.

## Confidentialité

Aucune statistique ni télémétrie. L'appli ne contacte que GitHub (mises à jour) et, si tu l'utilises avec ta
propre clé, l'API Anthropic pour l'assistant Claude.

---
Arduino® est une marque déposée d'Arduino SA. Cuivre Studio est un logiciel indépendant, ni affilié à Arduino,
ni approuvé par Arduino.
