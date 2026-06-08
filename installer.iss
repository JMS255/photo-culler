[Setup]
AppName=Photo Culler
AppVersion=1.0
AppPublisher=James
AppPublisherURL=
DefaultDirName={autopf}\PhotoCuller
DefaultGroupName=Photo Culler
OutputDir=installer_output
OutputBaseFilename=PhotoCuller_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico
UninstallDisplayName=Photo Culler
UninstallDisplayIcon={app}\PhotoCuller.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "dist\PhotoCuller\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Photo Culler"; Filename: "{app}\PhotoCuller.exe"
Name: "{group}\Uninstall Photo Culler"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Photo Culler"; Filename: "{app}\PhotoCuller.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PhotoCuller.exe"; Description: "Launch Photo Culler"; Flags: nowait postinstall skipifsilent
