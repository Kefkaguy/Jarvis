# Installs all of Jarvis: programs, engine, models, voices and icons. Safe to run again, finished parts are kept.
# Songs, memory and settings are never touched.
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$jarvisHome = Join-Path $env:LOCALAPPDATA 'DJKefka'
$python = Join-Path $jarvisHome 'venv\Scripts\python.exe'
$runtime = Join-Path $PSScriptRoot 'musicle\runtime'

$needs = [ordered]@{ uv = 'astral-sh.uv'; cargo = 'Rustlang.Rustup'; node = 'OpenJS.NodeJS'; ffmpeg = 'Gyan.FFmpeg' }
$missing = @($needs.Keys | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
if ($missing.Count) {
    $missing | ForEach-Object { "Missing $_. Install it with: winget install $($needs[$_])" }
    throw 'Install the missing programs, open a new PowerShell window and run this again.'
}
if (Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like '*musicle\runtime\*' }) {
    throw 'Jarvis is running. Right-click his tray icon, quit, then run this again.'
}

# Two installs at once break each other's downloads. Windows frees this when the first one ends.
$lock = New-Object Threading.Mutex($false, 'DJKefkaInstall')
try { $free = $lock.WaitOne(0) } catch [Threading.AbandonedMutexException] { $free = $true }
if (-not $free) { throw 'The installer is already running in another window. Wait for it to finish.' }

# An install or delete that stopped halfway leaves programs with missing files, so those start over.
$finished = Join-Path $jarvisHome 'venv\installed.txt'
if (Test-Path $finished) { Remove-Item $finished }
elseif (Test-Path (Join-Path $jarvisHome 'venv')) {
    'Clearing an unfinished install'
    Remove-Item (Join-Path $jarvisHome 'venv') -Recurse -Force
}

function Invoke-Step($title, [scriptblock]$work) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    "== $title"
    & $work
    if ($LASTEXITCODE) { throw "$title failed" }
    "   done in $([int]$clock.Elapsed.TotalSeconds) s"
}

Push-Location $PSScriptRoot
try {
    Invoke-Step 'Programs' { & "$PSScriptRoot\dj.ps1" setup }
    Invoke-Step 'Engine' { & $python -B "$runtime\install_engine.py" }
    Invoke-Step 'Language models (about 7.5 GB the first time)' { & $python -B "$runtime\assets.py" }
    Invoke-Step 'Music understanding' { & $python -B "$runtime\encoder.py" }
    Invoke-Step 'Spare voices' { & $python -B "$runtime\voice.py" }
    Invoke-Step 'Hearing, voices, player and icons' { & "$PSScriptRoot\build-musicle.ps1" }
    Set-Content $finished (Get-Date -Format s)
    'Jarvis is installed. Open Musicle from the Start menu or the desktop.'
} finally { Pop-Location; $lock.ReleaseMutex() }
