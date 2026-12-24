; Installateur de Véy out kouran. Pour l'utilisateur courant, sans droits d'administrateur.
#ifndef Version
  #define Version "1.0.0"
#endif
[Setup]
AppId={{7D0C5B0E-6B0B-4B7E-9C57-3A1F0E5C9A74}
AppName=Véy out kouran
AppVersion={#Version}
AppVerName=Véy out kouran {#Version}
AppPublisher=kaniar-lab
AppPublisherURL=https://github.com/kaniar-lab/vey-out-kouran
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\VeyOutKouran
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SetupIconFile=..\eclair-euro.ico
UninstallDisplayIcon={app}\app\eclair-euro.ico
UninstallDisplayName=Véy out kouran
OutputDir=..\sortie
OutputBaseFilename=Installer-VeyOutKouran-{#Version}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer un raccourci sur le Bureau"

[InstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\sortie\paquet\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Véy out kouran"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\VeyOutKouran.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\eclair-euro.ico"
Name: "{userdesktop}\Véy out kouran"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\VeyOutKouran.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\eclair-euro.ico"; Tasks: bureau

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\VeyOutKouran.pyw"""; WorkingDir: "{app}\app"; Description: "Ouvrir Véy out kouran"; Flags: nowait postinstall skipifsilent

[Code]
const
  Cle = 'Software\Microsoft\Windows\CurrentVersion\Run';

{ Demande au logiciel de s'arrêter proprement : il enregistre avant de quitter. }
function Arreter(): Boolean;
var
  I: Integer;
begin
  for I := 1 to 40 do
  begin
    if FindWindowByClassName('VeyOutKouran') = 0 then
      Break;
    if I mod 10 = 1 then
      PostMessage(FindWindowByClassName('VeyOutKouran'), 16, 0, 0);
    Sleep(250);
  end;
  Result := FindWindowByClassName('VeyOutKouran') = 0;
  Sleep(1000);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not Arreter() then
    Result := 'Véy out kouran est encore ouvert. Quitte-le avec l''icône près de l''horloge, puis réessaie.';
end;

{ Une ancienne version lancée avec Windows : on la remplace par celle-ci. }
procedure CurStepChanged(Etape: TSetupStep);
var
  Avant: String;
begin
  if (Etape = ssPostInstall) and RegQueryStringValue(HKCU, Cle, 'VeyOutKouran', Avant) then
    RegWriteStringValue(HKCU, Cle, 'VeyOutKouran', ExpandConstant('"{app}\python\pythonw.exe" "{app}\app\VeyOutKouran.pyw" --discret'));
end;

function InitializeUninstall(): Boolean;
begin
  Result := Arreter();
  if not Result then
    SuppressibleMsgBox('Véy out kouran est encore ouvert. Quitte-le, puis recommence.', mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(Etape: TUninstallStep);
begin
  if Etape <> usPostUninstall then
    Exit;
  RegDeleteValue(HKCU, Cle, 'VeyOutKouran');
  if SuppressibleMsgBox('Supprimer aussi ton historique de consommation ?' + #13#10 + 'Réponds Non si tu comptes réinstaller le logiciel.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
  begin
    DelTree(ExpandConstant('{localappdata}\VeyOutKouran'), True, True, True);
    DelTree(ExpandConstant('{userappdata}\VeyOutKouran'), True, True, True);
  end;
end;
