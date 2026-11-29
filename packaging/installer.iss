; Inno Setup Installer Script for Desktop Overlay Drawing Assistant
; Compatible with Inno Setup 6 and 7.
#define MyAppName "Desktop Overlay Drawing Assistant"
#define MyAppVersion "1.0.0"
#define MyAppExeName "DesktopOverlayDrawingAssistant.exe"

[Setup]
AppId={{8D4F6A2E-1B3C-4E9A-9D2B-7F1E5C8A0123}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=DesktopOverlayDrawingAssistant-{#MyAppVersion}-Setup
SetupIconFile=..\assets\app_icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoDescription={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\DesktopOverlayDrawingAssistant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} (Diagnostic Mode)"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--diagnostic"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

; Note: User projects, preferences, autosave recovery snapshots, and logs live in
; %LOCALAPPDATA%\DesktopOverlayDrawingAssistant and user-selected folders, and are
; intentionally preserved across upgrades and uninstallation.
