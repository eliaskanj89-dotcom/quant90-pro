# QUANT90 local preview: one-time setup on Windows 10/11 (PowerShell).
# Research and paper-testing only. Installs into this folder; nothing is sent anywhere except the data downloads below.
# Requires: Python 3.11+ and Node.js 20+ (see docs/14-windows-preview.md for winget commands).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev,mcp,dashboard,web,payments]"

Push-Location web
npm ci
npm run build
Pop-Location

if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\quant90.exe init-db

# Football-Data.co.uk top-five leagues from 2018/19 (about 40 small CSV downloads), then the multi-sport sources.
.\.venv\Scripts\quant90.exe fetch --from-season 2018 --football-data-only
.\.venv\Scripts\quant90.exe ingest
.\.venv\Scripts\quant90.exe sync
# Flagged demo members, picks and results (labelled DEMO everywhere in the site).
.\.venv\Scripts\quant90.exe seed-demo
Write-Host ""
Write-Host "Setup finished. Start the site with:  .\scripts\windows\start.ps1"
Write-Host "Demo logins are in data\demo_credentials.txt (demo-free, demo-vip, demo-admin)."
