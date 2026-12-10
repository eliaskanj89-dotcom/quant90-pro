# QUANT90 local preview: start the website at http://127.0.0.1:8000 (Ctrl+C to stop).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")
$env:QUANT90_DEMO_MODE = "1"      # shows the DEMO banner and the labelled demo selections; never set this in production
$env:QUANT90_NO_WARM = "0"
Start-Process "http://127.0.0.1:8000"
.\.venv\Scripts\quant90.exe serve --host 127.0.0.1 --port 8000
