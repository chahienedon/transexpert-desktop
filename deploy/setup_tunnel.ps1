# ============================================================
#  TRANSEXPERT - اعداد نفق Cloudflare للنطاق الخاص
#  Cloudflare Tunnel setup (named tunnel -> your domain)
#
#  ينشر الخادم المحلي (127.0.0.1:8000) على نطاقك عبر رابط HTTPS آمن،
#  بلا فتح اي منفذ في الراوتر وبلا كشف عنوان IP لمنزلك.
#
#  المتطلب المسبق: نطاقك مُدار على Cloudflare (خوادم اسمائه تشير الى Cloudflare).
# ============================================================
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try { chcp 65001 > $null } catch {}

$TunnelName = "transexpert"
$LocalUrl   = "http://localhost:8000"

$Deploy = Split-Path -Parent $MyInvocation.MyCommand.Path
$CfDir  = Join-Path $Deploy "cloudflared"
New-Item -ItemType Directory -Force -Path $CfDir | Out-Null
$Cf = Join-Path $CfDir "cloudflared.exe"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  اعداد نفق Cloudflare لمنصة TRANSEXPERT" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# --- 1) تنزيل cloudflared ان لزم | download cloudflared ---
if (-not (Test-Path $Cf)) {
    Write-Host "`n[1/7] تنزيل cloudflared ..." -ForegroundColor Yellow
    $url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    Invoke-WebRequest -Uri $url -OutFile $Cf
    Write-Host "      تم." -ForegroundColor Green
} else {
    Write-Host "`n[1/7] cloudflared موجود مسبقًا." -ForegroundColor Green
}

# --- 2) تسجيل الدخول واختيار النطاق | login (opens browser) ---
Write-Host "`n[2/7] سيفتح المتصفح لتسجيل الدخول الى Cloudflare." -ForegroundColor Yellow
Write-Host "      اختر النطاق الذي تريد استخدامه، ثم عُد الى هذه النافذة." -ForegroundColor Yellow
& $Cf tunnel login
if ($LASTEXITCODE -ne 0) { throw "فشل تسجيل الدخول. تأكد ان نطاقك مُضاف الى حساب Cloudflare." }

# --- 3) العنوان الكامل للمنصة | full hostname ---
Write-Host ""
$Hostname = Read-Host "[3/7] ادخل العنوان الكامل للمنصة (مثال: app.example.com او transexpert.example.dz)"
$Hostname = $Hostname.Trim()
if ([string]::IsNullOrWhiteSpace($Hostname)) { throw "لم يُدخَل عنوان." }

# --- 4) انشاء النفق (ان لم يكن موجودًا) | create tunnel (idempotent) ---
Write-Host "`n[4/7] انشاء النفق '$TunnelName' ..." -ForegroundColor Yellow
$list = & $Cf tunnel list --output json 2>$null | ConvertFrom-Json
$tunnel = $list | Where-Object { $_.name -eq $TunnelName } | Select-Object -First 1
if (-not $tunnel) {
    & $Cf tunnel create $TunnelName
    if ($LASTEXITCODE -ne 0) { throw "فشل انشاء النفق." }
    $list = & $Cf tunnel list --output json 2>$null | ConvertFrom-Json
    $tunnel = $list | Where-Object { $_.name -eq $TunnelName } | Select-Object -First 1
}
$Uuid = $tunnel.id
Write-Host "      معرّف النفق: $Uuid" -ForegroundColor Green

# --- 5) نسخ ملف الاعتماد وكتابة config.yml | credentials + config ---
Write-Host "`n[5/7] كتابة ملف الاعداد config.yml ..." -ForegroundColor Yellow
$SrcCred = Join-Path $env:USERPROFILE ".cloudflared\$Uuid.json"
if (-not (Test-Path $SrcCred)) { throw "لم يُعثر على ملف اعتماد النفق: $SrcCred" }
$Cred = Join-Path $CfDir "$Uuid.json"
Copy-Item $SrcCred $Cred -Force

$Config = Join-Path $CfDir "config.yml"
$yaml = @"
# TRANSEXPERT - اعداد نفق Cloudflare (مُولّد تلقائيًا)
tunnel: $Uuid
credentials-file: $Cred

ingress:
  - hostname: $Hostname
    service: $LocalUrl
  - service: http_status:404
"@
Set-Content -Path $Config -Value $yaml -Encoding UTF8
Write-Host "      $Config" -ForegroundColor Green

# --- 6) توجيه DNS للنطاق | route DNS ---
Write-Host "`n[6/7] توجيه $Hostname الى النفق ..." -ForegroundColor Yellow
& $Cf tunnel route dns $TunnelName $Hostname
# قد يفشل ان كان السجل موجودًا؛ هذا ليس خطأً حرجًا | non-fatal if record exists
if ($LASTEXITCODE -ne 0) {
    Write-Host "      تنبيه: قد يكون سجل DNS موجودًا مسبقًا (لا مشكلة)." -ForegroundColor DarkYellow
}

# --- 7) تثبيت النفق كخدمة ويندوز تعمل عند الاقلاع | install as Windows service ---
Write-Host "`n[7/7] تثبيت النفق كخدمة تعمل تلقائيًا عند تشغيل الجهاز ..." -ForegroundColor Yellow
& $Cf service uninstall 2>$null | Out-Null
& $Cf --config $Config service install
if ($LASTEXITCODE -ne 0) {
    Write-Host "      تعذّر تثبيت الخدمة. يمكنك تشغيل النفق يدويًا عبر: run_tunnel.bat" -ForegroundColor DarkYellow
} else {
    Start-Service cloudflared -ErrorAction SilentlyContinue
    Write-Host "      تم تثبيت الخدمة وتشغيلها." -ForegroundColor Green
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  اكتمل اعداد النفق." -ForegroundColor Green
Write-Host "  منصتك ستكون متاحة على:  https://$Hostname" -ForegroundColor Green
Write-Host ""
Write-Host "  تأكد ان الخادم يعمل ايضًا:  deploy\start_server.bat" -ForegroundColor White
Write-Host "  وللتشغيل التلقائي للخادم:   deploy\install_autostart.bat" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Cyan
