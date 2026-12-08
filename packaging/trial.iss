#ifndef BuildSha
#define BuildSha "local"
#endif
[Setup]
AppId=AramSyntheticTrial
AppName=Aram Trial
AppVersion=0.1.1
AppPublisher=Aram
DefaultDirName={localappdata}\Programs\AramTrial
DefaultGroupName=Aram Trial
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=Aram-Trial-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Aram.exe
[Files]
Source: "..\dist\Aram\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "TRIAL_README.txt"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\Aram Trial"; Filename: "{app}\Aram.exe"; Parameters: "--demo"; WorkingDir: "{app}"
Name: "{group}\Trial instructions"; Filename: "{app}\TRIAL_README.txt"
[Run]
Filename: "{app}\Aram.exe"; Parameters: "--demo"; Description: "Open Aram Trial"; Flags: postinstall nowait skipifsilent
