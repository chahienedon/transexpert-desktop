#!/usr/bin/env bash
# ============================================================
#  TRANSEXPERT — تهيئة خادم VPS (Ubuntu) بأمر واحد
#  يثبّت Docker، يضبط الجدار الناري، يبني ويشغّل المنصة.
#  التشغيل (كـ root):  sudo bash deploy/vps/bootstrap_vps.sh
# ============================================================
set -euo pipefail

cd "$(dirname "$0")"

echo "============================================================"
echo "  تهيئة خادم TRANSEXPERT"
echo "============================================================"

# --- 1) التحقق من .env ---
if [ ! -f .env ]; then
  echo "[!] لم يُعثر على .env"
  echo "    أنشئه أولًا:  cp .env.vps.example .env  ثم عدّل DOMAIN"
  exit 1
fi
# shellcheck disable=SC1091
set -a; . ./.env; set +a
if [ -z "${DOMAIN:-}" ] || [ "${DOMAIN}" = "app.example.com" ]; then
  echo "[!] عيّن DOMAIN في ملف .env إلى نطاقك الحقيقي أولًا."
  exit 1
fi
echo "النطاق: $DOMAIN"

# --- 2) تثبيت Docker إن لزم | install Docker ---
if ! command -v docker >/dev/null 2>&1; then
  echo "[1/3] تثبيت Docker ..."
  curl -fsSL https://get.docker.com | sh
else
  echo "[1/3] Docker مثبّت مسبقًا."
fi

# --- 3) الجدار الناري | firewall (SSH + HTTP + HTTPS) ---
if command -v ufw >/dev/null 2>&1; then
  echo "[2/3] ضبط الجدار الناري (22/80/443) ..."
  ufw allow OpenSSH  >/dev/null 2>&1 || ufw allow 22/tcp >/dev/null 2>&1 || true
  ufw allow 80/tcp   >/dev/null 2>&1 || true
  ufw allow 443/tcp  >/dev/null 2>&1 || true
  yes | ufw enable   >/dev/null 2>&1 || true
fi

# --- 4) البناء والتشغيل | build & run ---
echo "[3/3] بناء وتشغيل المنصة (قد يستغرق دقائق) ..."
docker compose up -d --build

echo ""
echo "============================================================"
echo "  المنصة تعمل الآن."
echo "  أنشئ حساب المدير (مرة واحدة):"
echo "      docker compose exec app python deploy/create_admin.py"
echo ""
echo "  ثم افتح:  https://$DOMAIN"
echo "  (قد تستغرق شهادة HTTPS دقيقة عند أول وصول.)"
echo "============================================================"
