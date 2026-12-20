; Inno Setup script for the PlantEd Windows installer (plan step 3.6).
; Build the game first (uv run --group build python tools/build_windows.py), then:
;   iscc /DAppVersion=0.0.1 packaging\installer.iss
; Output: dist\PlantEd-<version>-setup.exe
;
; Installs for the current user only (no administrator rights needed, e.g. on school
; computers). Settings and game logs are kept in %LOCALAPPDATA%\PlantEd, not in the
; installation folder, and are left in place when the game is uninstalled.

#ifndef AppVersion
  #define AppVersion "0.0.1"
#endif

[Setup]
AppId={{6F3C8E2A-6A55-4B8E-9C1E-5D2B7A0F4E31}
AppName=PlantEd
AppVersion={#AppVersion}
AppPublisher=NAMlab
AppPublisherURL=https://github.com/NAMlab/PlantEd_27
DefaultDirName={localappdata}\Programs\PlantEd
DefaultGroupName=PlantEd
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=PlantEd-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\LICENSE
UninstallDisplayIcon={app}\PlantEd.exe
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\PlantEd\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PlantEd"; Filename: "{app}\PlantEd.exe"
Name: "{group}\{cm:UninstallProgram,PlantEd}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\PlantEd"; Filename: "{app}\PlantEd.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PlantEd.exe"; Description: "{cm:LaunchProgram,PlantEd}"; Flags: nowait postinstall skipifsilent
