[Setup]
#define AppName "Dota2-Minify"
#include "version_info.iss"

AppName={#AppName}
AppVersion={#AppVersion}

; "PrivilegesRequired=lowest" ensures the installer doesn't require admin rights
; and defaults to a user-writable folder (Local AppData).
PrivilegesRequired=lowest
; Upgrades reuse the folder of the previous installation (`UsePreviousAppDir`, which
; defaults to yes) so an update is applied in place instead of silently landing in a
; second, empty folder. `DisableDirPage=auto` then skips the directory page on upgrades.
DefaultDirName={localappdata}\{#AppName}
DefaultGroupName={#AppName}
UninstallDisplayIcon={app}\Minify.exe
Compression=lzma2
SolidCompression=yes
OutputDir=.
OutputBaseFilename=Minify-Setup-v{#AppVersion}
; Ensure the app is closed before installing/updating
CloseApplications=yes
AppMutex=MinifyMutex
; Suppress the Start Menu folder page, and the directory page on upgrades
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableFinishedPage=yes
DisableDirPage=auto
AllowNoIcons=yes

; Version Info (FFI) for the setup executable itself
VersionInfoVersion={#NumericVersion}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#NumericVersion}
VersionInfoCopyright=Copyright (C) 2026 Egezenn

[InstallDelete]
; Only throw away leftovers of an interrupted patch run. Everything the user owns
; (mods/, config/, cache/, logs/, backup/, downloaded tools) is kept untouched.
Type: filesandordirs; Name: "{app}\vpk_build"
Type: filesandordirs; Name: "{app}\vpk_replace"
Type: filesandordirs; Name: "{app}\vpk_merge"

[UninstallDelete]
; Scratch artifacts left by a patch run or by "Create debug zip". They are not user
; data, so they are removed unconditionally; everything the user owns is handled by
; DeleteUserData() in [Code].
Type: files; Name: "{app}\minify_debug_*.zip"
Type: filesandordirs; Name: "{app}\vpk_build"
Type: filesandordirs; Name: "{app}\vpk_replace"
Type: filesandordirs; Name: "{app}\vpk_merge"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startmenuicon"; Description: "Create a &Start Menu shortcut"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; Files are upgraded over the previous installation: nothing else is removed, so user
; mods, settings and downloaded tools survive. `Random Tweaks/styling.css` is the one
; shipped file that users are supposed to edit, so it is excluded here and only
; installed when it does not exist yet (see the entry below).
Source: "dist\Minify\*"; DestDir: "{app}"; Excludes: "mods\Random Tweaks\styling.css"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\Minify\mods\Random Tweaks\styling.css"; DestDir: "{app}\mods\Random Tweaks"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
; Create a folder in the Start Menu and put the shortcut inside it if the task is selected
Name: "{autoprograms}\{#AppName}\{#AppName}"; Filename: "{app}\Minify.exe"; Tasks: startmenuicon
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Minify.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Minify.exe"; Description: "{cm:LaunchProgram,Dota2-Minify}"; Flags: nowait

[Code]
var
  KeptUserDataDir: String;

function DirHasEntries(const Dir: String): Boolean;
var
  FindRec: TFindRec;
begin
  Result := False;
  if FindFirst(Dir + '\*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
          Result := True;
      until Result or not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;
end;

procedure DeleteUserData();
var
  Path: string;
begin
  Path := ExpandConstant('{app}\config');
  DelTree(Path, True, True, True);
  Path := ExpandConstant('{app}\cache');
  DelTree(Path, True, True, True);
  Path := ExpandConstant('{app}\logs');
  DelTree(Path, True, True, True);
  Path := ExpandConstant('{app}\backup');
  DelTree(Path, True, True, True);
  Path := ExpandConstant('{app}\mods');
  DelTree(Path, True, True, True);
  { Backups left behind by installers that used to move the mods folder away. }
  DelTree(ExpandConstant('{app}\mods_old_*'), False, True, True);
  Path := ExpandConstant('{app}\Source2Viewer-CLI.exe');
  DeleteFile(Path);
  Path := ExpandConstant('{app}\rg.exe');
  DeleteFile(Path);
  { Leftovers of an uninstall that was interrupted between parking and restoring. }
  DelTree(ExpandConstant('{app}\.minify_kept_*'), False, True, True);
end;

{ Setups of earlier versions recorded `config`, `mods`, `cache`, `logs` and `backup` in the
  uninstall log, and Inno Setup appends to that log instead of replacing it. Those records
  delete the folders at uninstall time no matter what this script declares, so on "keep my
  data" the folders are moved aside first and put back once the uninstaller is finished. }
function ParkUserData(): Boolean;
var
  Names: array[0..4] of String;
  Index, Failures: Integer;
  Source, Target: String;
  FindRec: TFindRec;
begin
  if KeptUserDataDir <> '' then
  begin
    Result := True;
    Exit;
  end;
  Result := True;
  Failures := 0;
  KeptUserDataDir := ExpandConstant('{app}\.minify_kept_') + GetDateTimeString('yyyymmdd_hhnnss', #0, #0);

  Names[0] := 'config';
  Names[1] := 'cache';
  Names[2] := 'logs';
  Names[3] := 'backup';
  Names[4] := 'mods';
  for Index := 0 to 4 do
  begin
    Source := ExpandConstant('{app}\') + Names[Index];
    if DirExists(Source) then
    begin
      if not DirExists(KeptUserDataDir) then
        ForceDirectories(KeptUserDataDir);
      Target := KeptUserDataDir + '\' + Names[Index];
      if not RenameFile(Source, Target) then
      begin
        Log('Could not park ' + Source);
        Failures := Failures + 1;
      end
      else
        Log('Parked ' + Source);
    end;
  end;

  { `mods_old_*` folders are still listed in that log as well. }
  if FindFirst(ExpandConstant('{app}\mods_old_*'), FindRec) then
  begin
    repeat
      if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and
         (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        if not DirExists(KeptUserDataDir) then
          ForceDirectories(KeptUserDataDir);
        if not RenameFile(ExpandConstant('{app}\') + FindRec.Name, KeptUserDataDir + '\' + FindRec.Name) then
        begin
          Log('Could not park ' + FindRec.Name);
          Failures := Failures + 1;
        end;
      end;
    until not FindNext(FindRec);
    FindClose(FindRec);
  end;

  Result := Failures = 0;
end;

procedure RestoreUserData();
var
  Source: String;
  FindRec: TFindRec;
begin
  if KeptUserDataDir = '' then
    Exit;
  if not DirExists(KeptUserDataDir) then
    Exit;

  if FindFirst(KeptUserDataDir + '\*', FindRec) then
  begin
    repeat
      if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        Source := ExpandConstant('{app}\') + FindRec.Name;
        if not RenameFile(KeptUserDataDir + '\' + FindRec.Name, Source) then
          Log('Could not restore ' + FindRec.Name);
      end;
    until not FindNext(FindRec);
    FindClose(FindRec);
  end;
  RemoveDir(KeptUserDataDir);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Answer: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Runtime data is not listed in [UninstallDelete] so that an update never touches it,
      and so the user gets a say here. Deleting stays the default, exactly like before.
      An unattended uninstall cannot ask, so it keeps the previous behaviour. }
    if UninstallSilent then
      DeleteUserData()
    else
    begin
      Answer := MsgBox(
        'Do you also want to remove your mods, settings, logs and downloaded tools?' + #13#10 +
        'Choose No to keep them for a future reinstall.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON1);
      if Answer = IDYES then
        DeleteUserData()
      else if not ParkUserData() then
      begin
        { The historical delete records would now remove data that is still in place, so
          the uninstall has to stop instead of quietly losing it. }
        RestoreUserData();
        MsgBox('Minify could not move your data out of the way, and uninstalling would delete it.' + #13#10 +
               'The uninstall was cancelled. Close everything that uses these files and try again.',
               mbError, MB_OK);
        Abort;
      end;
    end;
  end;
end;

{ Runs last, after the uninstaller has processed every recorded deletion. }
procedure DeinitializeUninstall();
begin
  RestoreUserData();
end;

{ Moves everything below SrcDir into DstDir that is not there yet, so an install can pick
  up parked data even when the folder itself was recreated by the install. Anything that
  already exists is left alone and stays in SrcDir for a manual merge. }
function MergeTree(const SrcDir, DstDir: String): Boolean;
var
  FindRec: TFindRec;
  Src, Dst: String;
begin
  Result := True;
  if not FindFirst(SrcDir + '\*', FindRec) then
    Exit;
  try
    repeat
      if (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        Src := SrcDir + '\' + FindRec.Name;
        Dst := DstDir + '\' + FindRec.Name;
        if DirExists(Src) and DirExists(Dst) then
        begin
          if not MergeTree(Src, Dst) then
            Result := False;
        end
        else if DirExists(Dst) or FileExists(Dst) then
        begin
          Log('Kept data conflicts with an installed file, leaving ' + Src);
          Result := False;
        end
        else if RenameFile(Src, Dst) then
          Log('Restored kept data: ' + Dst)
        else
        begin
          Log('Could not restore kept data: ' + Src);
          Result := False;
        end;
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

{ Data parked by an uninstall that never got to restore it (interrupted, or the app was
  still running) is put back before the new files land. Existing files are never replaced,
  so a fresh default copy always wins over an older one. }
procedure RestoreParkedUserData();
var
  KeepDir: String;
  FindRec: TFindRec;
begin
  if not DirExists(ExpandConstant('{app}')) then
    Exit;
  if not FindFirst(ExpandConstant('{app}\.minify_kept_*'), FindRec) then
    Exit;
  try
    repeat
      if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and
         (FindRec.Name <> '.') and (FindRec.Name <> '..') then
      begin
        KeepDir := ExpandConstant('{app}\') + FindRec.Name;
        MergeTree(KeepDir, ExpandConstant('{app}'));
        if DirHasEntries(KeepDir) then
          Log('Kept ' + KeepDir + ' for a manual merge')
        else
          RemoveDir(KeepDir);
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    RestoreParkedUserData();
end;
