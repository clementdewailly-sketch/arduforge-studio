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
