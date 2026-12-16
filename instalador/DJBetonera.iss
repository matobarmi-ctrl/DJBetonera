; Instalador de DJ Betonera (Inno Setup 6). Lo compila GitHub Actions.
#define AppVersion GetEnv("DJB_VERSION")
#if AppVersion == ""
  #define AppVersion "0.4.0"
#endif

[Setup]
AppId=DJBetonera-WilliamTobar
AppName=DJ Betonera
AppVersion={#AppVersion}
AppPublisher=Matías Tobar
DefaultDirName={localappdata}\Programs\DJ Betonera
DefaultGroupName=DJ Betonera
PrivilegesRequired=lowest
OutputDir=..\salida
OutputBaseFilename=DJBetonera-Instalador-{#AppVersion}
SetupIconFile=..\recursos\icono.ico
UninstallDisplayIcon={app}\DJBetonera.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\DJBetonera\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\DJ Betonera"; Filename: "{app}\DJBetonera.exe"
Name: "{autodesktop}\DJ Betonera"; Filename: "{app}\DJBetonera.exe"; Tasks: escritorio

[Run]
Filename: "{app}\DJBetonera.exe"; Description: "Abrir DJ Betonera ahora"; Flags: nowait postinstall skipifsilent
; Actualización automática (instalación silenciosa): volver a abrir la app al terminar
Filename: "{app}\DJBetonera.exe"; Flags: nowait postinstall skipifnotsilent
