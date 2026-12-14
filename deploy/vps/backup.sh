#!/usr/bin/env bash
# ============================================================
#  نسخة احتياطية من بيانات الوكالة (volume) | backup agency data
#  التشغيل:  bash deploy/vps/backup.sh   ->  ينشئ ملف .tar.gz مؤرّخ
# ============================================================
set -euo pipefail
cd "$(dirname "$0")"

STAMP="$(date +%F_%H%M)"
OUT="transexpert_backup_${STAMP}.tar.gz"

# اسم الـ volume كما يراه Docker (اسم المشروع + tc_data)
VOL="$(docker volume ls --format '{{.Name}}' | grep -E 'tc_data$' | head -n1)"
if [ -z "$VOL" ]; then echo "[!] لم يُعثر على volume البيانات (tc_data). شغّل المنصة أولًا."; exit 1; fi

docker run --rm -v "${VOL}":/data -v "$(pwd)":/backup alpine \
  sh -c "cd /data && tar czf /backup/${OUT} ."

echo "تم إنشاء النسخة الاحتياطية: $(pwd)/${OUT}"
echo "للاستعادة: أوقف المنصة ثم فُكّ ضغط الأرشيف داخل نفس الـ volume."
