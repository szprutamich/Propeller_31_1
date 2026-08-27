# LLM Gateway - Windows PowerShell launcher
# Run from the project root: .\start-apps.ps1

$root = $PSScriptRoot

Write-Host ""
Write-Host " Starting LLM Gateway..." -ForegroundColor Cyan
Write-Host ""

# Terminal 1 - Backend server
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\apps\server'; .venv\Scripts\activate; uvicorn app.main:app --reload --app-dir src --port 8000"

# Wait for server to boot
Start-Sleep -Seconds 3

# Terminal 2 - Frontend client
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\apps\ui'; npm run dev"

Write-Host " Two PowerShell windows have been opened:" -ForegroundColor Green
Write-Host "   Server  -->  http://localhost:8000" -ForegroundColor Yellow
Write-Host "   Client  -->  http://localhost:5173" -ForegroundColor Yellow
Write-Host ""
