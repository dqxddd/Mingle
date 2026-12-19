[Setup]
AppId={{F42C2740-9D14-4FB3-84CA-979D88836087}
AppName=Mingle
AppVersion=1.0.0
AppPublisher=dqxddd
AppPublisherURL=https://github.com/dqxddd/Mingle
AppSupportURL=https://github.com/dqxddd/Mingle/issues
DefaultDirName={localappdata}\Programs\Mingle
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultGroupName=Mingle
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\Mingle.exe
SetupIconFile={#BuildDir}\wave.ico
OutputDir={#BuildDir}
OutputBaseFilename=Mingle-Setup-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
AppMutex=Local\MingleDesktopApp
MinVersion=10.0
VersionInfoVersion=1.0.0.0
VersionInfoDescription=Mingle for Windows x64

[Files]
Source: "{#BuildDir}\payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "models\*"
Source: "{#BuildDir}\payload\models\*"; DestDir: "{app}\models"; Flags: ignoreversion recursesubdirs nocompression

[Icons]
Name: "{autoprograms}\Mingle"; Filename: "{app}\Mingle.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Mingle"; Filename: "{app}\Mingle.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Run]
Filename: "{app}\Mingle.exe"; Description: "{cm:LaunchProgram,Mingle}"; Flags: postinstall nowait skipifsilent
