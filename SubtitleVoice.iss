; Скрипт установщика для Inno Setup (https://jrsoftware.org/isdl.php)
; Использование: сначала запустите build_exe.bat, затем откройте этот файл в Inno Setup и нажмите Compile (F9).
; Результат: installer\SubtitleVoice_Setup.exe

[Setup]
AppName=Subtitle Voice
AppVersion=1.19.1
AppId={{6F2C1A4E-5B7D-4E0A-9C31-A1B2C3D4E5F6}
DefaultDirName={localappdata}\Programs\SubtitleVoice
DefaultGroupName=Subtitle Voice
PrivilegesRequired=lowest
OutputDir=installer
OutputBaseFilename=SubtitleVoice_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\SubtitleVoice.exe

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "polish"; MessagesFile: "compiler:Languages\Polish.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: checkedonce

[Files]
Source: "dist\SubtitleVoice\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Subtitle Voice"; Filename: "{app}\SubtitleVoice.exe"
Name: "{autodesktop}\Subtitle Voice"; Filename: "{app}\SubtitleVoice.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SubtitleVoice.exe"; Description: "{cm:LaunchProgram,Subtitle Voice}"; Flags: postinstall nowait skipifsilent

[InstallDelete]
Type: files; Name: "{autodesktop}\Озвучка субтитров.lnk"
Type: filesandordirs; Name: "{autoprograms}\Озвучка субтитров"

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\SubtitleVoice"
