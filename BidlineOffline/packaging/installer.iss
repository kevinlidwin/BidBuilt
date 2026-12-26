; Inno Setup script - wraps dist\BidlineOffline.exe into a single installer: BidlineOffline-Setup.exe.
; Build it by installing Inno Setup (https://jrsoftware.org/isdl.php) and running build.bat, which calls ISCC on this file.

#define AppName "Bidline Offline"
#define AppVer "1.5.0"
#define AppExe "BidlineOffline.exe"
#define Pub "Bidline"

[Setup]
AppId={{6F9A2C14-8B3D-4E7A-9C21-2F5A7E0B4D88}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher={#Pub}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=BidlineOffline-Setup
SetupIconFile=..\app\static\bidline.ico
LicenseFile=..\LICENSE.txt
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "setupai"; Description: "Set up the local AI model now (Ollama, about 6 GB - only needed for scanned drawings)"; GroupDescription: "Optional:"; Flags: unchecked

[Files]
Source: "dist\BidlineOffline.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\source\*"; DestDir: "{app}\source"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Parameters: "--setup-ai"; Description: "Set up the local AI model"; Flags: nowait postinstall skipifsilent; Tasks: setupai
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent
