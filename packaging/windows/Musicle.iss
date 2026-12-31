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
AppName=Musicle
AppVersion={#Version}
AppVerName=Musicle {#Version} with Jarvis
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
SetupIconFile={#SourceApp}Musicle.ico
UninstallDisplayIcon={app}\musicle\Musicle.ico
WizardStyle=modern
Compression=lzma2/normal
LZMANumBlockThreads=1
SolidCompression=no
OutputDir={#Output}
#ifdef LayoutTest
OutputBaseFilename=LayoutTest
CreateUninstallRegKey=no
#else
OutputBaseFilename=Musicle-Setup
#endif
VersionInfoVersion={#Version}.0
VersionInfoDescription=Musicle with Jarvis · Windows setup
VersionInfoCompany=KefCore
VersionInfoProductName=Musicle

[Messages]
WelcomeLabel1=Install Musicle with Jarvis
WelcomeLabel2=Jarvis runs on this PC. Setup downloads the local AI, voice and music components over the internet. Allow about 20 GB of free space for the first install.%n%nKeep this window open while the downloads finish. Some voice and wake models are for personal, noncommercial use. You can change listening and activity settings inside Musicle.
FinishedLabel=Musicle is ready. Open System > Local AI to choose a model or turn chat off.

[Tasks]
Name: "jarvismodels"; Description: "Download the default Qwen chat and screen models (about 7.5 GB)"; GroupDescription: "Local AI"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts"

[Files]
Source: "{#Cache}\uv.exe"; Flags: dontcopy
Source: "{#Cache}\VC_redist.x64.exe"; Flags: dontcopy
Source: "provision.py"; Flags: dontcopy
Source: "requirements.txt"; Flags: dontcopy
Source: "package*.json"; Flags: dontcopy
Source: "{#Cache}\LICENSE-MIT"; DestDir: "{app}\notices"; DestName: "uv-MIT.txt"; Flags: ignoreversion
Source: "{#Brain}"; DestDir: "{app}\JarvisRuntime\target\release"; Flags: ignoreversion
Source: "{#SourceApp}Musicle.ico"; DestDir: "{app}\musicle"; Flags: ignoreversion
Source: "{#SourceApp}radio.mjs"; DestDir: "{app}\musicle"; Flags: ignoreversion
Source: "{#SourceApp}server\services\ytMusicMapper.ts"; DestDir: "{app}\musicle\server\services"; Flags: ignoreversion
Source: "{#SourceApp}fonts\Outfit*"; DestDir: "{app}\musicle\fonts"; Flags: ignoreversion
Source: "{#Runtime}*.py"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion
Source: "{#Runtime}*.js"; DestDir: "{app}\musicle\runtime"; Flags: ignoreversion

#ifndef LayoutTest
[Icons]
Name: "{userprograms}\Musicle"; Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\musicle\Musicle.ico"; AppUserModelID: "KefCore.Musicle"
Name: "{userdesktop}\Musicle"; Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\musicle\Musicle.ico"; Tasks: desktopicon; AppUserModelID: "KefCore.Musicle"

[Run]
Filename: "{#EnvDir}\Scripts\pythonw.exe"; Parameters: "-B -X utf8 ""{app}\musicle\runtime\desktop.py"""; WorkingDir: "{app}"; Description: "Open Musicle"; Flags: nowait postinstall skipifsilent
#endif

[UninstallDelete]
Type: filesandordirs; Name: "{app}\JarvisRuntime\jarvis-runtime"
Type: filesandordirs; Name: "{app}\JarvisRuntime\python"
Type: filesandordirs; Name: "{app}\JarvisRuntime\musicle"
Type: filesandordirs; Name: "{app}\JarvisRuntime\llama"
Type: filesandordirs; Name: "{app}\JarvisRuntime\llama.part"
Type: dirifempty; Name: "{app}\JarvisRuntime"

[Code]
var
  Progress: TOutputProgressWizardPage;

procedure InitializeWizard;
begin
  Progress := CreateOutputProgressPage('Preparing Musicle', 'Installing private components for this Windows account');
end;

function RunStage(const ProgramFile, Arguments, Title: String; Step: Integer): Boolean;
var
  Code: Integer;
begin
  Progress.SetText(Title, 'Step ' + IntToStr(Step) + ' of 9. Large downloads may take several minutes.');
  Progress.SetProgress(Step - 1, 9);
  Log(Title);
  Result := Exec(ProgramFile, Arguments, ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, Code);
  if not Result or (Code <> 0) then begin
    Log(Title + ' failed with exit code ' + IntToStr(Code));
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Base, UV, Python, Stage, ErrorInfo, ModelStage, ModelTitle: String;
  Code: Integer;
  Minor, Installed: Cardinal;
begin
  Result := '';
  Progress.Show;
  try
    Progress.SetText('Checking the installation files', '');
    ExtractTemporaryFile('uv.exe');
    ExtractTemporaryFile('provision.py');
    ExtractTemporaryFile('requirements.txt');
    ExtractTemporaryFile('package.json');
    ExtractTemporaryFile('package-lock.json');
    ExtractTemporaryFile('assets.py');
    ExtractTemporaryFile('models.py');
    ExtractTemporaryFile('install_engine.py');
    ExtractTemporaryFile('install_media.py');
    ExtractTemporaryFile('encoder.py');
    ExtractTemporaryFile('voice.py');
    ExtractTemporaryFile('hearing.py');
    ExtractTemporaryFile('russian.py');
    ExtractTemporaryFile('install_wake.py');
#ifdef LayoutTest
    Exit;
#endif
    Base := ExpandConstant('{app}\JarvisRuntime');
    UV := ExpandConstant('{tmp}\uv.exe');
    Stage := '-B -X utf8 "' + ExpandConstant('{tmp}\provision.py') + '" ';
    ErrorInfo := ' Retry setup to continue. Details in ' + ExpandConstant('{localappdata}\DJKefka\setup.log');
    if not RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed)
      or (Installed <> 1) or not RegQueryDWordValue(HKLM64, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Minor', Minor)
      or (Minor < 44) then begin
      Progress.SetText('Installing the Microsoft Visual C++ runtime', 'Windows may request permission.');
      ExtractTemporaryFile('VC_redist.x64.exe');
      if not ShellExec('runas', ExpandConstant('{tmp}\VC_redist.x64.exe'), '/install /passive /norestart',
          '', SW_SHOW, ewWaitUntilTerminated, Code) or ((Code <> 0) and (Code <> 3010) and (Code <> 1638)) then begin
        Result := 'Microsoft Visual C++ installation did not finish.';
        Exit;
      end;
      if Code = 3010 then begin
        NeedsRestart := True;
        Result := 'Restart Windows to finish installing the Microsoft runtime, then run setup again.';
        Exit;
      end;
    end;
    if not ForceDirectories(Base) then begin
      Result := 'Could not create the Musicle program folder.';
      Exit;
    end;
    if not RunStage(UV, '--no-config --no-progress python install --no-registry --no-bin --install-dir "' +
        Base + '\python" 3.11.18', 'Downloading the Python runtime', 2) then begin
      Result := 'Could not install the private Python runtime. Check internet access and free disk space.';
      Exit;
    end;
    Python := Base + '\python\{#Python}\python.exe';
    if not RunStage(UV, '--no-config --no-progress venv --allow-existing --python "' + Python + '" "' +
        Base + '\jarvis-runtime"', 'Preparing the app environment', 3) then begin
      Result := 'Could not create the private application environment.';
      Exit;
    end;
    Python := ExpandConstant('{#EnvDir}\Scripts\python.exe');
    if WizardIsTaskSelected('jarvismodels') then begin
      ModelStage := 'models';
      ModelTitle := 'Downloading Jarvis and vision models (about 7.5 GB)';
    end else begin
      ModelStage := 'voices-only';
      ModelTitle := 'Downloading the English voice';
    end;
    if not RunStage(Python, Stage + 'dependencies', 'Installing the desktop and speech libraries', 4) then
      Result := 'Could not install the libraries.' + ErrorInfo
    else if not RunStage(Python, Stage + 'engine', 'Installing the local model engine', 5) then
      Result := 'Could not install the AI engine.' + ErrorInfo
    else if not RunStage(Python, Stage + 'media', 'Installing the player and radio', 6) then
      Result := 'Could not install the media runtime.' + ErrorInfo
    else if not RunStage(Python, Stage + ModelStage, ModelTitle, 7) then
      Result := 'Could not install the model files.' + ErrorInfo
    else if not RunStage(Python, Stage + 'speech', 'Installing voices and speech recognition', 8) then
      Result := 'Could not install speech support.' + ErrorInfo
    else if not RunStage(Python, Stage + 'encoder', 'Preparing music recommendations', 9) then
      Result := 'Could not prepare music recommendations.' + ErrorInfo;
  finally
    Progress.Hide;
  end;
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
