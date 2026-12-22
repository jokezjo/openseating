; Inno Setup script: the Windows installer (OpenSeating-Setup-<version>.exe).
; Built by .github/workflows/release.yml after PyInstaller has made dist\OpenSeating\:
;   iscc /DAppVersion=1.2.3 packaging\openseating.iss
;
; What it does:
; - installs for the current user only (no admin rights) into %LOCALAPPDATA%\Programs\OpenSeating
; - downloads the language model in two parts from the GitHub release "model-qwen3.5-4b"
;   (GitHub allows at most 2 GB per file), joins them and checks the SHA-256
; - skips the download when an intact model is already installed (updates) or when the
;   settings point to a custom model that exists
; - the uninstaller removes the program folder (with the model) and the settings folder.
;   Files the user chose themselves (saved plans, a custom model) are never touched.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "OpenSeating"
#define ModelFile "Qwen3.5-4B-Q4_K_M.gguf"
#define ModelSize 2740937888
#define ModelSHA256 "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
#define ModelURL "https://github.com/jokezjo/OpenSeating/releases/download/model-qwen3.5-4b/"

[Setup]
AppId={{6E0C7A52-3F4B-4D7E-9B1A-5C2E8F9D4A61}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Johannes Jeutner
AppPublisherURL=https://github.com/jokezjo/OpenSeating
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
UninstallDisplayIcon={app}\OpenSeating.exe
OutputDir=..\dist
OutputBaseFilename=OpenSeating-Setup-{#AppVersion}
LicenseFile=..\LICENSE
Compression=lzma2
SetupIconFile=icon\setup.ico
SolidCompression=yes
WizardStyle=modern
; the model needs room too: 2.7 GB parts + 2.7 GB joined file while joining
ExtraDiskSpaceRequired=5500000000
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.DesktopIcon=Create a desktop shortcut
de.DesktopIcon=Verknüpfung auf dem Desktop erstellen
en.Downloading=Downloading the language model (2.7 GB). This can take a while.
de.Downloading=Das Sprachmodell wird heruntergeladen (2,7 GB). Das kann eine Weile dauern.
en.Joining=Putting the language model together…
de.Joining=Sprachmodell wird zusammengesetzt…
en.BadModel=The downloaded language model is damaged (checksum does not match). Please run the installer again.
de.BadModel=Das heruntergeladene Sprachmodell ist beschädigt (Prüfsumme stimmt nicht). Bitte das Installationsprogramm erneut starten.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"

[Files]
Source: "..\dist\OpenSeating\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\OpenSeating.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\OpenSeating.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OpenSeating.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; everything the program created: its folder (program + model) and its settings
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{userappdata}\{#AppName}"

[Code]
var
  DownloadPage: TDownloadWizardPage;
  ModelNeeded: Boolean;

function InstalledModel: String;
begin
  Result := ExpandConstant('{app}\models\{#ModelFile}');
end;

{ The "model" entry of settings.json, or '' (a path with special characters may not be read
  correctly here; then the default model is downloaded, which is the safe side). }
function CustomModel: String;
var
  Text: AnsiString;
  Start, Stop: Integer;
begin
  Result := '';
  if not LoadStringFromFile(ExpandConstant('{userappdata}\{#AppName}\settings.json'), Text) then
    Exit;
  Start := Pos('"model": "', Text);
  if Start = 0 then
    Exit;
  Result := Copy(Text, Start + Length('"model": "'), MaxInt);
  Stop := Pos('"', Result);
  Result := Copy(Result, 1, Stop - 1);
  StringChangeEx(Result, '\\', '\', True);
end;

function ModelIntact(Path: String): Boolean;
var
  Size: Int64;
begin
  Result := FileSize64(Path, Size) and (Size = {#ModelSize})
    and (GetSHA256OfFile(Path) = '{#ModelSHA256}');
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(SetupMessage(msgWizardPreparing), CustomMessage('Downloading'), nil);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Custom: String;
begin
  Result := True;
  if CurPageID <> wpReady then
    Exit;
  Custom := CustomModel;
  ModelNeeded := not ((Custom <> '') and FileExists(Custom)) and not ModelIntact(InstalledModel);
  if not ModelNeeded then
    Exit;
  DownloadPage.Clear;
  DownloadPage.Add('{#ModelURL}{#ModelFile}.part1', '{#ModelFile}.part1', '');
  DownloadPage.Add('{#ModelURL}{#ModelFile}.part2', '{#ModelFile}.part2', '');
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
    except
      if not DownloadPage.AbortedByUser then
        SuppressibleMsgBox(AddPeriod(GetExceptionMessage), mbCriticalError, MB_OK, IDOK);
      Result := False;
    end;
  finally
    DownloadPage.Hide;
  end;
end;

{ Append the downloaded parts to the model file, deleting each part when done (saves disk space). }
procedure JoinModel;
var
  Target, Part: TFileStream;
  I: Integer;
  PartName: String;
begin
  WizardForm.StatusLabel.Caption := CustomMessage('Joining');
  ForceDirectories(ExpandConstant('{app}\models'));
  Target := TFileStream.Create(InstalledModel, fmCreate);
  try
    for I := 1 to 2 do
    begin
      PartName := ExpandConstant('{tmp}\{#ModelFile}.part') + IntToStr(I);
      Part := TFileStream.Create(PartName, fmOpenRead);
      try
        Target.CopyFrom(Part, Part.Size, 4 * 1024 * 1024);  { 4 MB at a time }
      finally
        Part.Free;
      end;
      DeleteFile(PartName);
    end;
  finally
    Target.Free;
  end;
  if GetSHA256OfFile(InstalledModel) <> '{#ModelSHA256}' then
  begin
    DeleteFile(InstalledModel);
    RaiseException(CustomMessage('BadModel'));
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and ModelNeeded then
    JoinModel;
end;
