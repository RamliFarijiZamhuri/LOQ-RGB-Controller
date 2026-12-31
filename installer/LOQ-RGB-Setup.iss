; Inno Setup 6 per-user Windows Installer for LOQ RGB Controller (native Rust build)
; Compiles target\release\loq-rgb-controller.exe into dist\LOQ-RGB-Controller-v<ver>-Setup.exe
; Requires no Administrator privileges (installs into %LOCALAPPDATA%\Programs\LOQ-RGB-Controller).

#ifndef MyAppVersion
  #define MyAppVersion "2.2.0"
#endif

#ifndef SourceExe
  #define SourceExe "..\target\release\loq-rgb-controller.exe"
#endif

[Setup]
AppId={{B4F8A61C-9E73-4F2A-8C19-5E2B7A1D9042}
AppName=LOQ RGB Controller
AppVersion={#MyAppVersion}
AppVerName=LOQ RGB Controller v{#MyAppVersion}
AppPublisher=RamliFarijiZamhuri
AppPublisherURL=https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller
AppSupportURL=https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/issues
AppUpdatesURL=https://github.com/RamliFarijiZamhuri/LOQ-RGB-Controller/releases
DefaultDirName={localappdata}\Programs\LOQ-RGB-Controller
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=LOQ-RGB-Controller-v{#MyAppVersion}-Setup
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\LOQ-RGB-Controller.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked
Name: "autostart"; Description: "Start silently in background with &Windows (--minimized)"; GroupDescription: "Startup:"

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; DestName: "LOQ-RGB-Controller.exe"; Flags: ignoreversion

[InstallDelete]
; Remove leftover Python --onedir runtime files and v2.0.0 "4-Zone" shortcuts on upgrade.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{userdesktop}\LOQ 4-Zone RGB Controller.lnk"
Type: files; Name: "{userprograms}\LOQ 4-Zone RGB Controller.lnk"

[Icons]
Name: "{userprograms}\LOQ RGB Controller"; Filename: "{app}\LOQ-RGB-Controller.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\LOQ RGB Controller"; Filename: "{app}\LOQ-RGB-Controller.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LOQ-RGB-Controller"; ValueData: """{app}\LOQ-RGB-Controller.exe"" --minimized"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\LOQ-RGB-Controller.exe"; Description: "Launch LOQ RGB Controller"; Flags: nowait postinstall skipifsilent
Filename: "{app}\LOQ-RGB-Controller.exe"; Flags: nowait skipifnotsilent; Check: HasRelaunchParam

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\LOQ-RGB-Controller\Updates"

[Code]
function HasRelaunchParam(): Boolean;
begin
  Result := ExpandConstant('{param:relaunch|0}') = '1';
end;
procedure StopRunningApp();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM LOQ-RGB-Controller.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(400);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRunningApp();
  Result := '';
end;

function InitializeUninstall(): Boolean;
var
  ResultCode: Integer;
begin
  StopRunningApp();
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/Delete /F /TN "LOQ-RGB-Controller-AutoStart"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'LOQ-RGB-Controller');
  Result := True;
end;
