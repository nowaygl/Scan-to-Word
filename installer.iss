#define MyAppName "DocScan Pro 96"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Phạm Tiến Đạt - Tiểu đoàn 1 - Lữ đoàn 96"
#define MyAppExeName "DocScanPro96.exe"

[Setup]
AppId={{96D0C5CA-4196-4B7F-9A12-009601012026}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\DocScanPro96
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=release_output
OutputBaseFilename=DocScanPro96_Setup
SetupIconFile=assets\app_icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tao bieu tuong ngoai man hinh Desktop"; GroupDescription: "Tuy chon bo sung:"

[Files]
Source: "dist\DocScanPro96\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\assets\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\_internal\assets\app_icon.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Mo {#MyAppName} ngay bay gio"; Flags: nowait postinstall skipifsilent
