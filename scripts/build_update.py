"""بناء حزمة تحديث ونشرها في القناة | build a signed update package + channel entry.

يُشغَّل لدى الناشر عند صدور تعريفةٍ جديدة (مثلًا قانون المالية في جانفي):
  1) حمّل التعريفة الجديدة إلى قاعدة العمل تحت رمز إصدار جديد (DZ-2025) — عبر
     محمّل Excel/PDF الموجود — دون تفعيلها لديك بالضرورة.
  2) شغّل هذا السكربت لاستخراج ذلك الإصدار في حزمة `.tcu` موقّعة + تحديث latest.json.
  3) ارفع الحزمة و latest.json إلى قناتك (GitHub Releases / خادم / مشاركة ملفّات).

التشغيل | run:
    python -m scripts.build_update --src tariff_dz_2024.sqlite3 --code DZ-2025 \\
        --download-url https://updates.example.dz/transit-cadet-update-DZ-2025.tcu
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import update as updater  # noqa: E402
from app.console import enable_utf8  # noqa: E402


def main(argv=None) -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="بناء حزمة تحديث ونشرها في القناة")
    ap.add_argument("--src", required=True, help="قاعدة المصدر (sqlite) التي تحوي الإصدار الجديد")
    ap.add_argument("--code", required=True, help="رمز الإصدار، مثل DZ-2025")
    ap.add_argument("--out", default=str(ROOT / "dist"), help="مجلّد الإخراج")
    ap.add_argument("--private", default=str(ROOT / "keys" / "vendor_private.pem"))
    ap.add_argument("--app-min", default="0.1.0", help="أدنى نسخة تطبيق مطلوبة")
    ap.add_argument("--download-url", default="", help="رابط تنزيل الحزمة (يُكتب في latest.json)")
    args = ap.parse_args(argv)

    priv = Path(args.private)
    if not priv.exists():
        raise SystemExit(f"❌ المفتاح الخاصّ غير موجود: {priv}\n   ولّده بـ: python -m scripts.gen_keys")

    res = updater.export_edition(args.src, args.code, args.out,
                                 private_pem=priv.read_bytes(), app_min_version=args.app_min)
    pkg = Path(res["package"])
    manifest = res["manifest"]
    print(f"✅ حزمة | package: {pkg.name}  ·  {manifest['items']} صنفًا  ·  موقّعة={res['signed']}")

    # تحديث/إنشاء قناة latest.json | upsert the channel manifest
    channel = Path(args.out) / "latest.json"
    data = {"product": "Transit Cadet", "history": []}
    if channel.exists():
        try:
            data = json.loads(channel.read_text(encoding="utf-8"))
            data.setdefault("history", [])
        except Exception:
            pass
    entry = {
        "version_code": manifest["version_code"],
        "country": manifest["country"],
        "edition_year": manifest["edition_year"],
        "app_min_version": manifest["app_min_version"],
        "payload_sha256": manifest["payload_sha256"],
        "package": pkg.name,
        "download_url": args.download_url or pkg.name,
        "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    data["latest"] = entry
    data["history"] = [e for e in data["history"] if e.get("version_code") != entry["version_code"]]
    data["history"].insert(0, entry)
    channel.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ قناة | channel: {channel}  (latest = {entry['version_code']})")
    print("ℹ️  ارفع الحزمة و latest.json إلى قناتك العلنية، وحدّث UPDATE_CHANNEL لدى الزبائن.")


if __name__ == "__main__":
    main()
