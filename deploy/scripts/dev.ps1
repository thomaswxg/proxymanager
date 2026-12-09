#Requires -Version 7
param([switch]$SkipInstall)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "backend\.venv")) {
    python -m venv backend\.venv
}
if (-not $SkipInstall) {
    backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
}
if (-not (Test-Path "frontend\node_modules")) {
    Push-Location frontend
    npm install
    Pop-Location
}
Write-Host "启动后端: http://127.0.0.1:8000" -ForegroundColor Cyan
Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000","--reload" `
    -WorkingDirectory "$root\backend" -WindowStyle Hidden
Start-Sleep -Seconds 2
Write-Host "启动前端: http://127.0.0.1:5173" -ForegroundColor Cyan
Start-Process -FilePath "npm.cmd" -ArgumentList "run","dev" -WorkingDirectory "$root\frontend" -WindowStyle Hidden
Write-Host "默认管理员: admin@proxymanager.com / Admin@123456" -ForegroundColor Yellow
