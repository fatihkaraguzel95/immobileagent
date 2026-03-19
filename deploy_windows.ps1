# ImmoBilgi - Windows Deploy Script
# PowerShell'de çalıştır: .\deploy_windows.ps1
# Gereksinim: Windows 10/11 built-in OpenSSH (ssh.exe & scp.exe)

$SERVER_IP = "178.104.56.53"
$SERVER_USER = "root"
$PROJECT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$REMOTE_TMP = "/tmp/immobile-agent"

Write-Host ""
Write-Host "╔══════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║    ImmoBilgi - Sunucu Deploy Scripti        ║" -ForegroundColor Cyan
Write-Host "╚══════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""
Write-Host "Sunucu: $SERVER_USER@$SERVER_IP" -ForegroundColor Yellow
Write-Host "SSH şifresi sorulacak (birkaç kez)" -ForegroundColor Yellow
Write-Host ""

# 1. Dosyaları sunucuya kopyala
Write-Host "[1/3] Proje dosyaları sunucuya kopyalanıyor..." -ForegroundColor Green

# Önce remote klasör oluştur
ssh -o StrictHostKeyChecking=no "${SERVER_USER}@${SERVER_IP}" "mkdir -p $REMOTE_TMP/backend/scrapers $REMOTE_TMP/frontend"

# Backend dosyaları
$backendFiles = @(
    "backend/main.py",
    "backend/database.py",
    "backend/models.py",
    "backend/scheduler.py",
    "backend/scraper_service.py",
    "backend/requirements.txt",
    "backend/scrapers/__init__.py",
    "backend/scrapers/base.py",
    "backend/scrapers/immoscout24.py",
    "backend/scrapers/immowelt.py",
    "backend/scrapers/kleinanzeigen.py"
)

foreach ($file in $backendFiles) {
    $localPath = Join-Path $PROJECT_DIR $file
    $remotePath = "$REMOTE_TMP/$file"
    scp -o StrictHostKeyChecking=no $localPath "${SERVER_USER}@${SERVER_IP}:${remotePath}"
}

# Frontend
scp -o StrictHostKeyChecking=no "$PROJECT_DIR/frontend/index.html" "${SERVER_USER}@${SERVER_IP}:${REMOTE_TMP}/frontend/index.html"

# Deploy script ve SQL
scp -o StrictHostKeyChecking=no "$PROJECT_DIR/deploy.sh" "${SERVER_USER}@${SERVER_IP}:/tmp/deploy.sh"
scp -o StrictHostKeyChecking=no "$PROJECT_DIR/setup_db.sql" "${SERVER_USER}@${SERVER_IP}:/tmp/setup_db.sql"

Write-Host "[2/3] Dosyalar kopyalandı." -ForegroundColor Green
Write-Host ""
Write-Host "[3/3] Sunucuda kurulum başlatılıyor..." -ForegroundColor Green
Write-Host "(Bu işlem 3-5 dakika sürebilir)" -ForegroundColor Yellow
Write-Host ""

# Deploy scriptini çalıştır
ssh -o StrictHostKeyChecking=no "${SERVER_USER}@${SERVER_IP}" "bash /tmp/deploy.sh"

Write-Host ""
Write-Host "Deploy tamamlandı!" -ForegroundColor Green
Write-Host "Uygulama: http://${SERVER_IP}:8080" -ForegroundColor Cyan
