; Jarvis for Windows. Copies the program and a small private Python, then opens the launcher,
; which downloads and checks everything else where it can show what it does.
#define Root SourcePath + "..\..\"
#define SourceApp Root + "musicle\"
#define Runtime SourceApp + "runtime\"
#define EnvDir "{app}\JarvisRuntime\jarvis-runtime"
#define Python "cpython-3.11.18-windows-x86_64-none"

[Setup]
#ifdef LayoutTest
AppId=MusicleLayoutTest
#else
AppId={{B2FF69FD-8D36-45A9-909A-6812A14BF499}
#endif
AppName=Jarvis
AppVersion={#Version}
AppVerName=Jarvis {#Version}
AppPublisher=KefCore
#ifndef LayoutTest
AppMutex=KefCore.Musicle.Running
#endif
SetupMutex=KefCore.Musicle.Setup
#ifdef LayoutTest
DefaultDirName={#TestDir}
#else
DefaultDirName={localappdata}\Programs\Musicle
#endif
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableReadyPage=yes
DisableFinishedPage=yes
SetupIconFile={#SourceApp}Musicle.ico
UninstallDisplayIcon={app}\musicle\Musicle.ico
UninstallDisplayName=Jarvis
WizardStyle=modern dark
WizardSizePercent=110
#ifdef LayoutTest
; Thrown away after the test, so no time is spent on making it small
Compression=none
#else
Compression=lzma2/normal
LZMANumBlockThreads=4
SolidCompression=yes
#endif
OutputDir={#Output}
#ifdef LayoutTest
OutputBaseFilename=LayoutTest
CreateUninstallRegKey=no
#else
OutputBaseFilename=Jarvis-Setup
#endif
VersionInfoVersion={#Version}.0
VersionInfoDescription=Jarvis · Windows setup
VersionInfoCompany=KefCore
VersionInfoProductName=Jarvis

[Messages]
WelcomeLabel1=Jarvis
WelcomeLabel2=Your personal intelligence, running on your own PC.%n%nSetup copies the launcher and opens it. The launcher then looks at this PC, recommends a model and installs the rest, about 9 GB, while you watch. You can pause at any time.%n%nYour memory, music library and settings from an earlier version are kept. Some voice and wake-word models are for personal, noncommercial use.
ButtonInstall=&Begin
ButtonNext=&Begin

[InstallDelete]
; Files of the earlier interface, and its icons under the old name
Type: files; Name: "{app}\musicle\runtime\orb.js"
Type: files; Name: "{app}\musicle\runtime\visuals.js"
#ifndef LayoutTest
Type: files; Name: "{userprograms}\Musicle.lnk"
Type: files; Name: "{userdesktop}\Musicle.lnk"
#endif

[Files]
Source: "{#Cache}\VC_redist.x64.exe"; Flags: dontcopy
Source: "{#Cache}\uv.exe"; DestDir: "{app}\JarvisRuntime"; Flags: ignoreversion
Source: "{#Cache}\LICENSE-MIT"; DestDir: "{app}\notices"; DestName: "uv-MIT.txt"; Flags: ignoreversion
Source: "{#SourceApp}fonts\*OFL.txt"; DestDir: "{app}\notices"; Flags: ignoreversion
Source: "{#Payload}\python\{#Python}\*"; DestDir: "{app}\JarvisRuntime\python\{#Python}"; Excludes: "__pycache__,*.pdb,\Lib\test,\Lib\idlelib,\Lib\tkinter,\tcl"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\site\*"; DestDir: "{#EnvDir}\Lib\site-packages"; Excludes: "__pycache__,\bin,\PySide6\qml,\PySide6\metatypes,\PySide6\include,\PySide6\typesystems,\PySide6\glue,\PySide6\support,\PySide6\doc,\PySide6\scripts,\PySide6\translations\*.qm,*.debug.pak,*.debug.bin,*.pyi,\PySide6\assistant.exe,\PySide6\designer.exe,\PySide6\linguist.exe,\PySide6\lrelease.exe,\PySide6\lupdate.exe,\PySide6\qmlls.exe,\PySide6\qmlformat.exe,\PySide6\qmllint.exe,\PySide6\balsam*.exe,\PySide6\Qt6Designer*,\PySide6\Qt6Quick3D*,\PySide6\Qt63D*,\PySide6\Qt3D*,\PySide6\Qt6Charts*,\PySide6\QtCharts*,\PySide6\Qt6Graphs*,\PySide6\QtGraphs*,\PySide6\Qt6DataVisualization*,\PySide6\QtDataVisualization*,\PySide6\Qt6Location*,\PySide6\QtLocation*,\PySide6\Qt6QuickControls2*,\PySide6\Qt6QuickDialogs2*,\PySide6\opengl32sw.dll"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Brain}"; DestDir: "{app}\JarvisRuntime\target\release"; Flags: ignoreversion
Source: "{#Atlas}"; DestDir: "{app}\JarvisRuntime\target\release"; Flags: ignoreversion
Source: "{#SourceApp}Musicle.ico"; DestDir: "{app}\musicle"; Flags: ignoreversion
Source: "{#SourceApp}radio.mjs"; DestDir: "{app}\musicle"; Flags: ignoreversion
Source: "{#SourceApp}server\services\ytMusicMapper.ts"; DestDir: "{app}\musicle\server\services"; Flags: ignoreversion
Source: "{#SourceApp}fonts\Onest.woff2"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#SourceApp}fonts\MartianMono.woff2"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#SourceApp}fonts\Outfit.woff2"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#SourceApp}fonts\InstrumentSerif-Regular.ttf"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#SourceApp}fonts\InstrumentSerif-Italic.ttf"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#SourceApp}fonts\Outfit-LICENSE.txt"; DestDir: "{app}\notices"; Flags: ignoreversion
Source: "{#SourceApp}fonts\LICENSE.txt"; DestDir: "{app}\notices"; DestName: "InstrumentSerif-LICENSE.txt"; Flags: ignoreversion
Source: "{#Runtime}*.py"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}model_list.json"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}models3d.json"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}pictures.zip"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}shapes.zip"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}ui\*.js"; DestDir: "{app}\musicle\runtime\ui"; Flags: ignoreversion
Source: "requirements.txt"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "package*.json"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion

#ifndef LayoutTest
[Icons]
Name: "{userprograms}\Jarvis"; Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\musicle\Musicle.ico"
Name: "{userprograms}\Jarvis Launcher"; Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\launcher.py"" --manage"; WorkingDir: "{app}"; IconFilename: "{app}\musicle\Musicle.ico"
Name: "{userdesktop}\Jarvis"; Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\musicle\Musicle.ico"
#endif

[UninstallDelete]
Type: filesandordirs; Name: "{app}\JarvisRuntime\jarvis-runtime"
Type: filesandordirs; Name: "{app}\JarvisRuntime\python"
Type: filesandordirs; Name: "{app}\JarvisRuntime\musicle"
Type: filesandordirs; Name: "{app}\JarvisRuntime\llama"
Type: filesandordirs; Name: "{app}\JarvisRuntime\llama.part"
Type: filesandordirs; Name: "{app}\JarvisRuntime\llama.old"
Type: filesandordirs; Name: "{app}\musicle"
Type: dirifempty; Name: "{app}\JarvisRuntime"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
  Minor, Installed: Cardinal;
begin
  Result := '';
#ifndef LayoutTest
  if not RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed)
    or (Installed <> 1) or not RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Minor', Minor)
    or (Minor < 44) then begin
    ExtractTemporaryFile('VC_redist.x64.exe');
    if not ShellExec('runas', ExpandConstant('{tmp}\VC_redist.x64.exe'), '/install /passive /norestart',
        '', SW_SHOW, ewWaitUntilTerminated, Code) or ((Code <> 0) and (Code <> 3010) and (Code <> 1638)) then
      Result := 'The Microsoft Visual C++ runtime could not be installed. Jarvis needs it.'
    else if Code = 3010 then begin
      NeedsRestart := True;
      Result := 'Restart Windows to finish installing the Microsoft runtime, then run this setup again.';
    end;
  end;
#endif
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Base: String;
begin
  if CurStep <> ssPostInstall then Exit;
  Base := ExpandConstant('{app}\JarvisRuntime');
  WizardForm.StatusLabel.Caption := 'Preparing the launcher';
  if not Exec(Base + '\python\{#Python}\python.exe', '-I -m venv --without-pip "' + Base + '\jarvis-runtime"', Base, SW_HIDE, ewWaitUntilTerminated, Code)
    or (Code <> 0) then
    RaiseException('The private Python runtime could not be prepared (' + IntToStr(Code) + ').');
  // Compiled once here, instead of again at every start. Without it Jarvis still works, only slower.
  WizardForm.StatusLabel.Caption := 'Making Jarvis start faster';
  Exec(ExpandConstant('{#EnvDir}\Scripts\python.exe'), ExpandConstant('-I -m compileall -q -j 4 "{#EnvDir}\Lib\site-packages" "{app}\musicle\runtime" "') + Base + '\python\{#Python}\Lib"', Base, SW_HIDE, ewWaitUntilTerminated, Code);
#ifndef LayoutTest
  if not WizardSilent then
    Exec(ExpandConstant('{#EnvDir}\Scripts\pythonw.exe'), ExpandConstant('-B -X utf8 "{app}\musicle\runtime\launcher.py" --manage'), ExpandConstant('{app}'), SW_SHOW, ewNoWait, Code);
#endif
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command, Key: String;
begin
  Key := 'Software\Microsoft\Windows\CurrentVersion\Run';
  if (CurUninstallStep = usUninstall) and RegQueryStringValue(HKCU, Key, 'Musicle', Command)
    and (Pos(Lowercase(ExpandConstant('{#EnvDir}\Scripts\pythonw.exe')), Lowercase(Command)) > 0) then
    RegDeleteValue(HKCU, Key, 'Musicle');
end;
