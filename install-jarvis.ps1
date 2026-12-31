$ErrorActionPreference='Stop'
$homeDir=Join-Path $env:LOCALAPPDATA 'DJKefka'
$py=Join-Path $homeDir 'venv\Scripts\python.exe'
$overlay=Join-Path $homeDir 'f5'
$assets=Join-Path $homeDir 'dj-api\voices\f5'
# Resolve against the installed CUDA runtime, then install additions into an isolated directory.
$packages = @('f5-tts==1.1.15','torch==2.8.0+cu128','torchaudio==2.8.0+cu128','transformers==4.49.0','numpy==1.26.4','pyarrow==19.0.1','datasets<4','x-transformers<3')
$changes = & $py -c "import subprocess,sys; p=subprocess.run(['uv','pip','install','--dry-run','--python',sys.executable]+sys.argv[1:],capture_output=True,text=True);print(p.stderr);sys.exit(p.returncode)" @packages
if($LASTEXITCODE){throw ($changes -join [Environment]::NewLine)}
$add = @($changes | ForEach-Object { if($_ -match '^\s*\+ ([a-z0-9-]+==\S+)$'){ $Matches[1] } })
if($add.Count){
    uv pip install --python $py --no-deps --target $overlay @add
    if($LASTEXITCODE){throw "Voice dependencies failed"}
}
& $py -c "from huggingface_hub import hf_hub_download; import sys; [hf_hub_download('praharshbhatt/jarvis-f5-tts', f, local_dir=sys.argv[1]) for f in ('reference/jarvis_ref_synthetic.wav','checkpoints/jarvis-f5tts-v1-ft-u0800.safetensors')]" $assets
if($LASTEXITCODE){throw "Request access on Hugging Face and sign in with hf auth login."}


