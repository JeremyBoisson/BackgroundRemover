; BackgroundRemover - installeur Windows (Inno Setup 6)
; Compilé par build.ps1 :  ISCC /DAppVersion=1.2.0 /DSourceDir=...\build\dist\BackgroundRemover installer.iss
;
; - Installation pour l'utilisateur courant, sans droits administrateur (%LOCALAPPDATA%\Programs\BackgroundRemover).
;   Au lancement, l'installeur propose aussi « pour tous les utilisateurs » (droits administrateur demandés).
; - Raccourcis menu Démarrer (+ Bureau en option), entrée dans « Applications installées » avec désinstallation.
; - Remplace proprement l'ancienne installation par script (Installer.bat), en gardant les modèles téléchargés.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\dist\BackgroundRemover"
#endif
#ifndef OutputDir
  #define OutputDir "..\build\output"
#endif

[Setup]
; Ne jamais changer AppId : c'est lui qui relie les mises à jour à l'installation existante
AppId={{4160B42B-78AF-4CD0-87F6-2ACA6CFAFC9B}
AppName=BackgroundRemover
AppVersion={#AppVersion}
AppVerName=BackgroundRemover {#AppVersion}
AppPublisher=OSG
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\BackgroundRemover
DefaultGroupName=BackgroundRemover
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=BackgroundRemover-Setup-{#AppVersion}
SetupIconFile=..\app\icon.ico
UninstallDisplayIcon={app}\BackgroundRemover.exe
UninstallDisplayName=BackgroundRemover
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=auto
UsePreviousLanguage=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
french.AppDescription=Enlever le fond des images et des GIF
english.AppDescription=Remove the background from images and GIFs

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; anciens fichiers de la version précédente (évite les restes d'une bibliothèque mise à jour)
Type: filesandordirs; Name: "{app}\_internal"
; ancienne installation par script (Installer.bat) : Python portable et application ; les modèles restent
Type: filesandordirs; Name: "{localappdata}\BackgroundRemover\python"
Type: filesandordirs; Name: "{localappdata}\BackgroundRemover\app"
Type: files; Name: "{userdesktop}\BackgroundRemover.lnk"
Type: files; Name: "{userprograms}\BackgroundRemover.lnk"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\BackgroundRemover"; Filename: "{app}\BackgroundRemover.exe"; Comment: "{cm:AppDescription}"; AppUserModelID: "OSG.BackgroundRemover"
Name: "{autodesktop}\BackgroundRemover"; Filename: "{app}\BackgroundRemover.exe"; Comment: "{cm:AppDescription}"; AppUserModelID: "OSG.BackgroundRemover"; Tasks: desktopicon

[Run]
; installation normale : case « Lancer BackgroundRemover » à la fin
Filename: "{app}\BackgroundRemover.exe"; Description: "{cm:LaunchProgram,BackgroundRemover}"; Flags: nowait postinstall skipifsilent
; mise à jour lancée depuis l'application (mode silencieux) : on la rouvre automatiquement
Filename: "{app}\BackgroundRemover.exe"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
; modèles téléchargés, images collées, journal d'erreurs
Type: filesandordirs; Name: "{localappdata}\BackgroundRemover"

[Registry]
; réglages de l'application (thème, profils...) supprimés à la désinstallation
Root: HKCU; Subkey: "Software\OSG\BackgroundRemover"; ValueType: none; Flags: uninsdeletekey dontcreatekey
