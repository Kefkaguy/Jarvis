$ErrorActionPreference="Stop"
Push-Location $PSScriptRoot
try {
 $env:CARGO_TARGET_DIR = Join-Path $env:LOCALAPPDATA 'DJKefka\target'
 cargo build --release --bin brain --bin atlas -j 2
 if ($LASTEXITCODE) { throw "Rust assistant build failed" }
 $python=Join-Path $env:LOCALAPPDATA "DJKefka\venv\Scripts\python.exe"
 uv pip install --python $python yt-dlp==2026.12.12 yt-dlp-ejs==0.9.0
 if ($LASTEXITCODE) { throw "Stream resolver setup failed" }
 uv pip install --python $python --no-deps openwakeword==0.6.0
 if ($LASTEXITCODE) { throw "Wake engine setup failed" }
 uv pip install --python $python sherpa-onnx==2.0.4 sentencepiece websocket-client==1.9.2 num2words==0.5.14 onnx-asr==0.13.0 uiautomation==2.0.29 pycaw winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Globalization winrt-Windows.Foundation winrt-Windows.Foundation.Collections
 if ($LASTEXITCODE) { throw "Phrase detector setup failed" }
 & $python -B musicle\runtime\install_wake.py
 if ($LASTEXITCODE) { throw "Wake model download failed" }
 & $python -B musicle\runtime\russian.py
 if ($LASTEXITCODE) { throw "Russian voice download failed" }
 & $python -B musicle\runtime\hearing.py
 if ($LASTEXITCODE) { throw "Speech recognition download failed" }
 & $python -B musicle\runtime\install_media.py
 if ($LASTEXITCODE) { throw "Media runtime setup failed" }
 & $python -c "from PySide6.QtGui import QImage;from PySide6.QtCore import Qt;assert QImage('musicle/orb.png').scaled(256,256,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation).copy(42,0,256,256).save('musicle/Musicle.ico')"
 if($LASTEXITCODE){throw "App icon unavailable"}
 & (Join-Path $PSScriptRoot "shortcuts.ps1")
} finally {Pop-Location}

