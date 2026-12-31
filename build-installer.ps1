# Build the one-file Windows x64 installer. No installed profile or model files are packaged.
[CmdletBinding()]
param([switch]$CheckLayout)
$ErrorActionPreference = 'Stop'
$cache = Join-Path $env:LOCALAPPDATA 'DJKefka-build'
$compiler = Join-Path $cache 'inno-6.6.1'
$output = Join-Path $PSScriptRoot 'dist'
$spec = Join-Path $PSScriptRoot 'packaging\windows\Musicle.iss'
$version = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Cargo.toml') -Raw) -replace '(?s).*?version\s*=\s*"([\d.]+)".*','$1'
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid application version' }
New-Item -ItemType Directory -Force -Path $cache,$compiler,$output | Out-Null

function Get-VerifiedBuildFile($Name, $Url, $Sha256) {
    $path = Join-Path $cache $Name
    if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -LiteralPath $path).Hash -ne $Sha256) {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $path -TimeoutSec 180
    }
    if ((Get-FileHash -LiteralPath $path).Hash -ne $Sha256) { throw "Checksum failed for $Name" }
    return $path
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
function Expand-BuildTool($Archive, $Destination, $Pattern) {
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    try {
        foreach ($entry in $zip.Entries) {
            if ($entry.FullName -match $Pattern) {
                $path = Join-Path $Destination $entry.Name
                [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $path, $true)
            }
        }
    } finally { $zip.Dispose() }
}

$pkg = Get-VerifiedBuildFile 'tools.innosetup.6.6.1.nupkg' 'https://api.nuget.org/v3-flatcontainer/tools.innosetup/6.6.1/tools.innosetup.6.6.1.nupkg' '9C994256F6FB3ED7F28E9637B97A3A328C2A3D1D5BA57537AC6B7DCC414DDBE2'
Expand-BuildTool $pkg $compiler '^tools/(ISCC\.exe|islzma(32|64)\.exe|[^/]+\.(dll|issig|e32|iss|isl|bmp|ico)|license\.txt)$'
$uv = Get-VerifiedBuildFile 'uv.zip' 'https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip' '4599E5FCAB7F4EB1C1524C2EAD0A95F825971B5D32015CDC22477193B4B7E27F'
Expand-BuildTool $uv $cache '^uv\.exe$'
$null = Get-VerifiedBuildFile 'LICENSE-MIT' 'https://raw.githubusercontent.com/astral-sh/uv/0.14.0/LICENSE-MIT' '1CC45F0D9906624C92D834F7890C75F1F6FC6E5216743A8A26CB089DD0CA72B3'
$vc = Get-VerifiedBuildFile 'VC_redist.x64.exe' 'https://aka.ms/vs/17/release/vc_redist.x64.exe' 'CC0FF0EB1DC3F5188AE6300FAEF32BF5BEEBA4BDD6E8E445A9184072096B713B'
$signature = Get-AuthenticodeSignature -LiteralPath $vc
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike 'CN=Microsoft Corporation,*') {
    throw 'Microsoft runtime signature validation failed.'
}

Push-Location $PSScriptRoot
$oldTarget = $env:CARGO_TARGET_DIR
try {
    $env:CARGO_TARGET_DIR = Join-Path $env:LOCALAPPDATA 'DJKefka\target'
    cargo build --release --locked --bin brain -j 1
    if ($LASTEXITCODE) { throw 'Rust build failed' }
    $brain = Join-Path $env:CARGO_TARGET_DIR 'release\brain.exe'
    $iscc = Join-Path $compiler 'ISCC.exe'
    $options = @('/Qp', "/DCache=$cache", "/DBrain=$brain", "/DVersion=$version")
    if ($CheckLayout) {
        $check = Join-Path $cache ('check-' + [guid]::NewGuid().ToString('N'))
        $testDir = Join-Path $check 'Test install'
        New-Item -ItemType Directory -Path $check | Out-Null
        & $iscc @options '/DLayoutTest' "/DTestDir=$testDir" "/DOutput=$check" $spec
        if ($LASTEXITCODE) { throw 'Installer layout build failed' }
        $trial = Start-Process -FilePath (Join-Path $check 'LayoutTest.exe') -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',('/LOG="' + $check + '\test.log"') -WindowStyle Hidden -Wait -PassThru
        if ($trial.ExitCode) { throw "Test install failed. See $check\test.log" }
        foreach ($file in 'musicle\runtime\desktop.py','musicle\runtime\orb.js','musicle\runtime\localai.py','musicle\fonts\Outfit.woff2','musicle\radio.mjs','musicle\server\services\ytMusicMapper.ts','JarvisRuntime\target\release\brain.exe') {
            if (-not (Test-Path -LiteralPath (Join-Path $testDir $file))) { throw "Package missing $file" }
        }
        $removed = Start-Process -FilePath (Join-Path $testDir 'unins000.exe') -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -WindowStyle Hidden -Wait -PassThru
        if ($removed.ExitCode -or (Test-Path -LiteralPath (Join-Path $testDir 'musicle\runtime\desktop.py'))) { throw 'Layout uninstall failed' }
        Write-Output 'Isolated layout installation and removal passed.'
    }
    # Patch executable resources on a local build volume before copying into a synced checkout.
    $stage = Join-Path $cache 'release'
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    & $iscc @options "/DOutput=$stage" $spec
    if ($LASTEXITCODE) { throw 'Installer build failed' }
    $exe = Join-Path $output 'Musicle-Setup.exe'
    Copy-Item -LiteralPath (Join-Path $stage 'Musicle-Setup.exe') -Destination $exe -Force
    $hash = (Get-FileHash -LiteralPath $exe).Hash
    Set-Content -Encoding Ascii -LiteralPath ($exe + '.sha256') -Value "$hash  Musicle-Setup.exe"
    Write-Output "$exe ($([math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)) MiB)"
} finally {
    $env:CARGO_TARGET_DIR = $oldTarget
    Pop-Location
}
