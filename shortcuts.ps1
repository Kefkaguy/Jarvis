# Desktop and Start menu icons for Musicle. Starting with Windows is a choice in its Settings.
$ErrorActionPreference = "Stop"
$python = Join-Path $env:LOCALAPPDATA "DJKefka\venv\Scripts\pythonw.exe"
$script = Join-Path $PSScriptRoot "musicle\runtime\desktop.py"
if (-not (Test-Path $python)) { throw "Run build-musicle.ps1 first" }
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in "Programs", "Desktop") {
    $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath($folder)) "Musicle.lnk"))
    $link.TargetPath = $python
    $link.Arguments = "-B -X utf8 `"$script`""
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = Join-Path $PSScriptRoot "musicle\Musicle.ico"
    $link.Description = "Jarvis"
    $link.Save()
    "$($link.FullName)"
}
