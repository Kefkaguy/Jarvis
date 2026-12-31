# Desktop and Start menu icons for a developer copy. Starting with Windows is a choice in Jarvis' settings.
$ErrorActionPreference = "Stop"
$python = Join-Path $env:LOCALAPPDATA "DJKefka\venv\Scripts\pythonw.exe"
$launcher = Join-Path $PSScriptRoot "musicle\runtime\launcher.py"
if (-not (Test-Path $python)) { throw "Run install.ps1 first" }
$shell = New-Object -ComObject WScript.Shell
$programs = [Environment]::GetFolderPath("Programs"); $desktop = [Environment]::GetFolderPath("Desktop")
# Only icons that start this very copy under its old name are replaced.
foreach ($old in (Join-Path $programs "Musicle.lnk"), (Join-Path $desktop "Musicle.lnk")) {
    if ((Test-Path $old) -and $shell.CreateShortcut($old).Arguments -like "*$PSScriptRoot*") { Remove-Item $old }
}
foreach ($item in @(@($programs, "Jarvis", ""), @($programs, "Jarvis Launcher", " --manage"), @($desktop, "Jarvis", ""))) {
    $link = $shell.CreateShortcut((Join-Path $item[0] "$($item[1]).lnk"))
    $link.TargetPath = $python
    $link.Arguments = "-B -X utf8 `"$launcher`"$($item[2])"
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = Join-Path $PSScriptRoot "musicle\Musicle.ico"
    $link.Description = $item[1]
    $link.Save()
    "$($link.FullName)"
}
