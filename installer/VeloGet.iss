#define MyAppName "VeloGet"
#define MyAppVersion "1.3.1"
#define MyAppPublisher "Tony-Ngo85"
#define MyAppExeName "VeloGet.exe"

[Setup]
AppId={{8F4C7B2E-9D31-4E56-A289-51F7C0E9D412}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=VeloGet-Setup-v{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked
Name: "autostart"; Description: "Start VeloGet automatically with Windows"; GroupDescription: "Startup:"

[Files]
Source: "..\dist\VeloGet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\icon.ico"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\icon.ico"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch VeloGet now"; Flags: nowait postinstall skipifsilent
Filename: "{autopf}\Mozilla Firefox\firefox.exe"; Parameters: """{app}\extension_firefox\veloget-firefox.xpi"""; Description: "Install VeloGet button in Firefox (1-click signed add-on)"; Flags: nowait postinstall skipifsilent; Check: FileExists(ExpandConstant('{autopf}\Mozilla Firefox\firefox.exe'))
