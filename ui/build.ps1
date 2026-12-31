# Checks the types and bundles the interface into musicle/runtime/ui. Packages live outside the synced project folder.
$ErrorActionPreference = 'Stop'
$work = Join-Path $env:LOCALAPPDATA 'DJKefka-build\ui'
New-Item -ItemType Directory -Force $work | Out-Null
$locked = Join-Path $PSScriptRoot 'package-lock.json'
$fresh = -not (Test-Path "$work\node_modules\esbuild") -or (Get-FileHash $locked).Hash -ne (Get-FileHash "$work\package-lock.json").Hash
Copy-Item "$PSScriptRoot\package.json", $locked, "$PSScriptRoot\tsconfig.json" $work -Force
if (Test-Path "$work\src") { Remove-Item "$work\src" -Recurse -Force }
Copy-Item "$PSScriptRoot\src" "$work\src" -Recurse
Push-Location $work
try {
    if ($fresh) { npm ci --no-audit --no-fund; if ($LASTEXITCODE) { throw 'Interface packages could not be installed' } }
    & node node_modules\typescript\bin\tsc -p .
    if ($LASTEXITCODE) { throw 'Type check failed' }
    $out = Join-Path $PSScriptRoot '..\musicle\runtime\ui'
    & node node_modules\esbuild\bin\esbuild src\app.tsx src\launcher.tsx src\scene.ts --bundle --minify --format=iife --target=chrome122 --loader:.css=text --jsx=automatic --jsx-import-source=preact --charset=utf8 --legal-comments=eof "--outdir=$out" --log-level=warning
    if ($LASTEXITCODE) { throw 'Bundling failed' }
    Get-ChildItem $out | ForEach-Object { '{0} {1:N0} KB' -f $_.Name, ($_.Length / 1KB) }
} finally { Pop-Location }
