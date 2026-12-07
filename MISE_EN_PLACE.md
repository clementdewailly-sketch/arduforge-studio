# Mise en place des versions et des mises à jour (une seule fois)

Deux dépôts GitHub sur le compte **clementdewailly-sketch** :

| Dépôt | Visibilité | Contenu |
|---|---|---|
| `arduforge-studio` | **Privé** | le code (ce dossier) + la construction automatique |
| `arduforge-releases` | **Public** | uniquement les installateurs `.exe` (là où l'appli cherche ses mises à jour) |

## 1. Créer les deux dépôts

Sur github.com → **New repository** :

1. `arduforge-studio` → **Private** → ne rien cocher d'autre → Create.
2. `arduforge-releases` → **Public** → cocher **Add a README file** → Create.

## 2. Autoriser la publication des versions

1. GitHub → photo de profil → **Settings** → **Developer settings** → **Personal access tokens** →
   **Fine-grained tokens** → **Generate new token**.
2. Nom : `ArduForge releases` · Expiration : 1 an.
3. **Repository access** → *Only select repositories* → `arduforge-releases` (uniquement celui-là).
4. **Permissions** → *Repository permissions* → **Contents : Read and write**.
5. **Generate token** → copie-le (il ne s'affiche qu'une fois).
6. Dépôt `arduforge-studio` → **Settings** → **Secrets and variables** → **Actions** →
   **New repository secret** → nom `RELEASES_TOKEN`, valeur : le jeton copié → Add secret.

Le jeton ne peut écrire que dans `arduforge-releases` : même en cas de fuite, ton code reste protégé.

## 3. Publier une version

1. Mettre à jour `__version__` dans `forge/__init__.py` (ex. `1.1.0`) et le texte de `NOUVEAUTES.md`.
2. Commit puis `git push` sur `main`.
3. GitHub voit la nouvelle version, construit l'appli sur Windows, la teste, crée l'installateur et le publie
   (~10 min, onglet *Actions* de `arduforge-studio`). Une version déjà publiée n'est jamais refaite.
4. Les applis installées affichent le bandeau « Cuivre Studio 1.5.0 est disponible ».

## 4. Première installation sur le PC

Télécharge `CuivreStudio-Setup-x.y.z.exe` sur
https://github.com/clementdewailly-sketch/arduforge-releases/releases/latest et lance-le.

Windows affiche « Windows a protégé votre ordinateur » (l'installateur n'est pas signé par un certificat payant) :
**Informations complémentaires → Exécuter quand même**. Ensuite les mises à jour s'installent depuis l'appli.

Tes projets (Documents\ArduForge, ou Documents\Cuivre Studio pour une nouvelle installation), réglages, thèmes et raccourcis perso sont conservés à chaque mise à jour.

## Nom de l'appli (depuis 1.5.0)

L'appli s'appelle **Cuivre Studio**. Les noms internes restent ceux d'ArduForge pour ne rien casser :
dépôts GitHub, identifiant d'installation (AppId), emplacement des réglages et des thèmes perso.
Chaque version publie aussi une copie `ArduForge-Setup-x.y.z.exe` pour que les anciennes installations
se mettent à jour d'elles-mêmes.
