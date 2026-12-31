$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = "1"
$root = Join-Path $env:LOCALAPPDATA 'DJKefka'
$env:CARGO_TARGET_DIR = Join-Path $root 'target'
$env:UV_PROJECT_ENVIRONMENT = Join-Path $root 'venv'
$python = Join-Path $env:UV_PROJECT_ENVIRONMENT 'Scripts\python.exe'
$runtime = Join-Path $PSScriptRoot 'musicle\runtime'
$lab = Join-Path $root 'lab'
$env:PYTHONDONTWRITEBYTECODE = '1'
if ($args[0] -eq 'talk') {
    $rest = @($args | Select-Object -Skip 1)
    & $python "$runtime\console.py" @rest
    exit $LASTEXITCODE
}
if ($args[0] -eq 'api') {
    & $python "$runtime\api.py"
    exit $LASTEXITCODE
}
if ($args[0] -eq 'setup') {
    Push-Location $PSScriptRoot
    try {
        cargo build --release -j 2
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        uv sync --locked --python 3.11
        exit $LASTEXITCODE
    } finally { Pop-Location }
}
if ($args[0] -eq "lab") {
    $commands = @{
        autonomous="engine7";
        voices="voice10";
        song="song5"; installaudio="weights5";
        musicmodels="audio6"; trainfusion="fusion6";
        explore="explore4"; works="works4"; setupmodels="modal4"; pitchtest="pitch4";
        full="neural4"; knowledge="culture4"; discover="research4"; social="social4";
        media="archive4"; align="alignment4"; emotion="emotion4"; transcribe="transcribe4";
        features="features4"; meaning="meaning4"; pick="picker4"; coverage="coverage4";
        acquire="expand"; screen="screen"; cohort="cohort"; split="split3"; pool="pool3";
        mix="mixpool"; extract="extract3"; events="music"; judge="judge"; study="train3";
        listen="listen3"; verify="verify3"; browse="browse3"; audit="audit3"; report="report3"
    }
    if ($args.Count -lt 2 -or !$commands.ContainsKey($args[1])) {
        throw "Choose one of $($commands.Keys -join ', ')"
    }
    $scriptName = $commands[$args[1]] + ".py"
    $rest = @($args | Select-Object -Skip 2)
    if ($args[1] -eq 'voices') { & $python "$runtime\voice.py" @rest }
    else { & $python (Join-Path $lab $scriptName) @rest }
    exit $LASTEXITCODE
}
if ($args[0] -eq "research") {
    $rest = @($args | Select-Object -Skip 1)
    & $python "$lab\research.py" @rest
    exit $LASTEXITCODE
}
& $python "$lab\picker.py" @args
exit $LASTEXITCODE
