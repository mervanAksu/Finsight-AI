# FinSight AI — kullanıcı testi için herkese açık oturum (NFR-11, docs/kullanici-testi-yayin.md).
#
# Sunucuyu YALNIZCA bu bilgisayara (127.0.0.1:8000) açar; dışarıya erişimi Cloudflare tüneli
# sağlar. Tünel adresi (https://<ad>.trycloudflare.com) Host / Origin izin listesine eklenir;
# eklenmezse sunucu dış istekleri 400 (Host) veya 403 (Origin) ile reddeder (SEC-01, SEC-03).
#
# Kullanım (depo kökünden, ikinci terminalde; ilk terminalde cloudflared çalışıyor olmalı):
#   .\scripts\kullanici-testi-sunucu.ps1 -PublicUrl https://ornek-ad.trycloudflare.com
#
# Sınırlar test oturumu için düşük tutulur: soru-cevap dakikada 20 (tüm katılımcılar toplamı),
# günlük LLM sorusu 150, aynı anda tek veri çekme işi. Sorular varsayılan olarak kaydedilmez.

param(
    [Parameter(Mandatory = $true)]
    [string]$PublicUrl,
    [int]$LlmDailyLimit = 150,
    [int]$AskPerMinute = 20,
    [switch]$LogQuestions
)

$ErrorActionPreference = "Stop"

$url = $PublicUrl.Trim().TrimEnd("/")
if ($url -notmatch '^https://([A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+)$') {
    Write-Error "PublicUrl 'https://ad.alan-adi' biçiminde olmalı (yol yok, sonda / yok). Verilen: $PublicUrl"
}
$publicHost = $Matches[1]

$repo = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $repo "frontend\dist\index.html"
if (-not (Test-Path $dist)) {
    Write-Error "Arayüz derlenmemiş: cd frontend; npm install; npm run build"
}

# Bu oturuma özgü ayarlar (.env'deki değerleri ezmez; .env yalnızca tanımsız olanları doldurur).
$env:FINSIGHT_ALLOWED_HOSTS = $publicHost
$env:FINSIGHT_CORS_ORIGINS = $url
$env:FINSIGHT_ASK_PER_MINUTE = "$AskPerMinute"
$env:FINSIGHT_LLM_DAILY_LIMIT = "$LlmDailyLimit"
$env:FINSIGHT_MAX_CONCURRENT_JOBS = "1"
$env:FINSIGHT_MAX_QUEUED_JOBS = "2"
$env:FINSIGHT_QA_LOG = $(if ($LogQuestions) { "1" } else { "0" })

Write-Host "Herkese açık adres : $url"
Write-Host "İzinli Host        : $publicHost (+ 127.0.0.1, localhost)"
Write-Host "Soru/dk, LLM/gün   : $AskPerMinute, $LlmDailyLimit"
Write-Host "Soru kaydı         : $($env:FINSIGHT_QA_LOG)"
Write-Host "Durdurmak için Ctrl+C; ardından cloudflared penceresini de kapatın."

Set-Location (Join-Path $repo "backend")
python -m uvicorn finsight.api:app --host 127.0.0.1 --port 8000
