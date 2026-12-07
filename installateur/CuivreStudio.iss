; Installateur Windows de Cuivre Studio (anciennement ArduForge Studio) — Inno Setup 6
; Construit automatiquement par GitHub Actions : iscc /DVersion=1.2.3 installateur\CuivreStudio.iss
; notes.txt (nouveautés affichées pendant l'installation) est généré par installateur\notes.py

#ifndef Version
  #define Version "0.0.0"
#endif
#define Nom "Cuivre Studio"
#define Exe "Cuivre Studio.exe"

[Setup]
; Identifiant fixe (hérité d'ArduForge) : chaque nouvelle version remplace la précédente, réglages conservés
AppId={{41E8099E-81F3-4981-A51F-61545660C0E8}
AppName={#Nom}
AppVersion={#Version}
AppVerName={#Nom} {#Version}
AppPublisher=clementdewailly-sketch
AppPublisherURL=https://github.com/clementdewailly-sketch/arduforge-releases
AppCopyright=Cuivre Studio — logiciel indépendant, non affilié à Arduino
; Installation pour l'utilisateur courant : pas besoin des droits administrateur
PrivilegesRequired=lowest
; Les installations existantes gardent leur dossier (UsePreviousAppDir) ; les nouvelles vont ici
DefaultDirName={localappdata}\Programs\{#Nom}
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
OutputDir=sortie
OutputBaseFilename=CuivreStudio-Setup-{#Version}
SetupIconFile=..\assets\cuivre.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Nom}
InfoBeforeFile=notes.txt
#if VER >= 0x06060000
; Thème sombre aux couleurs de l'appli (Inno Setup 6.6+), images avec transparence
WizardStyle=modern dark hidebevels includetitlebar
WizardImageFile=images\grand-100.png,images\grand-150.png,images\grand-250.png
WizardSmallImageFile=images\petit-100.png,images\petit-150.png,images\petit-250.png
#else
WizardStyle=modern
WizardImageFile=images\grand-100.bmp,images\grand-150.bmp,images\grand-250.bmp
WizardSmallImageFile=images\petit-100.bmp,images\petit-250.bmp
#endif
Compression=lzma2/max
SolidCompression=yes
; Ferme l'appli si elle est encore ouverte pendant une mise à jour
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.WelcomeLabel1=Bienvenue dans l'installation de [name]
fr.WelcomeLabel2=Cuivre Studio va être installé sur cet ordinateur, pour ton compte uniquement (aucun droit administrateur nécessaire).%n%nTes projets, réglages et thèmes sont conservés lors des mises à jour.
fr.WizardInfoBefore=Nouveautés
fr.InfoBeforeLabel=Voici ce qui change dans cette version :
fr.InfoBeforeClickLabel=Clique sur Suivant pour continuer.
fr.FinishedHeadingLabel=Cuivre Studio est prêt
fr.FinishedLabelNoIcons=L'installation est terminée.
fr.FinishedLabel=L'installation est terminée. Tu peux lancer Cuivre Studio depuis le menu Démarrer.

[Tasks]
Name: "bureau"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Raccourcis :"

[InstallDelete]
; Retire les bibliothèques de l'ancienne version avant de copier la nouvelle
Type: filesandordirs; Name: "{app}\_internal"
; Ancien nom de l'appli (ArduForge Studio) : exécutable et raccourcis remplacés par ceux de Cuivre Studio
Type: files; Name: "{app}\ArduForge Studio.exe"
Type: files; Name: "{autoprograms}\ArduForge Studio.lnk"
Type: files; Name: "{autodesktop}\ArduForge Studio.lnk"

[Files]
Source: "..\dist\{#Nom}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Nom}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Nom}"; Filename: "{app}\{#Exe}"; Tasks: bureau

[Run]
; Relance l'appli à la fin (y compris après une mise à jour silencieuse)
Filename: "{app}\{#Exe}"; Description: "Lancer Cuivre Studio"; Flags: nowait postinstall
