; Installateur Windows d'ArduForge Studio (Inno Setup 6)
; Construit automatiquement par GitHub Actions : iscc /DVersion=1.2.3 installateur\ArduForge.iss

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
; Identifiant fixe : chaque nouvelle version remplace la précédente
AppId={{41E8099E-81F3-4981-A51F-61545660C0E8}
AppName=ArduForge Studio
AppVersion={#Version}
AppVerName=ArduForge Studio {#Version}
AppPublisher=clementdewailly-sketch
AppPublisherURL=https://github.com/clementdewailly-sketch/arduforge-releases
; Installation pour l'utilisateur courant : pas besoin des droits administrateur
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\ArduForge Studio
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
OutputDir=sortie
OutputBaseFilename=ArduForge-Setup-{#Version}
SetupIconFile=..\assets\arduforge.ico
UninstallDisplayIcon={app}\ArduForge Studio.exe
UninstallDisplayName=ArduForge Studio
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; Ferme l'appli si elle est encore ouverte pendant une mise à jour
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer une icône sur le Bureau"; GroupDescription: "Raccourcis :"

[InstallDelete]
; Retire les bibliothèques de l'ancienne version avant de copier la nouvelle
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ArduForge Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ArduForge Studio"; Filename: "{app}\ArduForge Studio.exe"
Name: "{autodesktop}\ArduForge Studio"; Filename: "{app}\ArduForge Studio.exe"; Tasks: bureau

[Run]
; Relance l'appli à la fin (y compris après une mise à jour silencieuse)
Filename: "{app}\ArduForge Studio.exe"; Description: "Lancer ArduForge Studio"; Flags: nowait postinstall
