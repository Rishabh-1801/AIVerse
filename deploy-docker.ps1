# AIVerse – One-Command Docker Production Stack Launcher
param(
    [switch]$WithHttps,
    [switch]$WithMLflow
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path ".env.docker")) {
    Write-Host "Generating .env.docker with strong random secrets..." -ForegroundColor Cyan
    backend\.venv\Scripts\python.exe -c "import secrets; from cryptography.fernet import Fernet; content = '\n'.join(['APP_ENV=production','DEBUG=false','DOMAIN=localhost','CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000','NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1','POSTGRES_USER=aiverse','POSTGRES_DB=aiverse',f'POSTGRES_PASSWORD={secrets.token_urlsafe(24)}',f'REDIS_PASSWORD={secrets.token_urlsafe(24)}',f'SECRET_KEY={secrets.token_urlsafe(48)}',f'ENCRYPTION_KEY={Fernet.generate_key().decode()}','ENABLE_DEMO_MODE=false','SEED_DEMO_DATA=false','ALLOW_GLOBAL_ENV_KEYS_FOR_ALL_ORGS=false','']); open('.env.docker','w',encoding='utf-8').write(content)"
}

$argsList = @("compose", "--env-file", ".env.docker")
if ($WithHttps) { $argsList += @("--profile", "https") }
if ($WithMLflow) { $argsList += @("--profile", "ml") }
$argsList += @("up", "--build", "-d")

Write-Host "Running: docker $($argsList -join ' ')" -ForegroundColor Cyan
& docker @argsList
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Compose failed. Ensure Docker Desktop is running and try again." -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "Checking backend health..." -ForegroundColor Cyan
Start-Sleep -Seconds 5
& docker compose --env-file .env.docker ps
try {
    $res = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 10
    Write-Host "Backend healthy: $($res | ConvertTo-Json -Compress)" -ForegroundColor Green
} catch {
    Write-Host "Backend starting up — check logs with: docker compose --env-file .env.docker logs -f backend" -ForegroundColor Yellow
}
