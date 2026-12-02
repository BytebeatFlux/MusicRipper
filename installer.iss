#define MyAppName "MusicRipper"
#define MyAppVersion "0.61"
#define MyPublisher "Bytebeat Flux"
[Setup]
; Die Release-Pipeline muss vor ISCC den Quellcode und dist mit model_asset_guard.py pruefen.
AppId={{C8E04D2A-70AE-4E8D-94E2-8D38A6A43A41}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyPublisher}
DefaultDirName={autopf}\MusicRipper
DefaultGroupName=MusicRipper
OutputDir=installer_output
OutputBaseFilename=MusicRipper-Setup-{#MyAppVersion}
ArchitecturesInstallIn64BitMode=x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=LICENSE
InfoBeforeFile=THIRD_PARTY_NOTICES.txt
UninstallDisplayIcon={app}\MusicRipper.exe
[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknuepfung erstellen"; GroupDescription: "Zusatzoptionen:"; Flags: unchecked
[Files]
Source: "dist\MusicRipper\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\MusicRipper"; Filename: "{app}\MusicRipper.exe"
Name: "{autodesktop}\MusicRipper"; Filename: "{app}\MusicRipper.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\MusicRipper.exe"; Description: "MusicRipper starten"; Flags: postinstall nowait skipifsilent
