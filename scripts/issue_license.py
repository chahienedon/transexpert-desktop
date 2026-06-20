"""إصدار ترخيص زبون موقّع | issue a signed customer license (publisher only).

الترخيص يفعّل النسخة ويحدّد تاريخ انتهاء اشتراك التحديث — وهو القفل التجاري:
بعد التاريخ، يرفض المُحدِّث تطبيق الإصدارات الأحدث (انظر app/licensing.py).

التشغيل | run:
    python -m scripts.issue_license --customer AG-001 --name "مكتب عبور وهران" \\
        --tier office --until 2027-01-31
    # ربط بجهاز الزبون (اطلب منه: python -m app.licensing ثم machine_id):
    python -m scripts.issue_license --customer AG-001 --name "..." --tier pro \\
        --until 2027-01-31 --machine-id 3f9a1c2b4d5e6f70
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import licensing  # noqa: E402
from app.console import enable_utf8  # noqa: E402


def main(argv=None) -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="إصدار ترخيص زبون موقّع")
    ap.add_argument("--customer", required=True, help="مُعرّف الزبون، مثل AG-001")
    ap.add_argument("--name", required=True, help="اسم الزبون/المكتب")
    ap.add_argument("--tier", default="office", choices=licensing.TIERS)
    ap.add_argument("--until", required=True, help="انتهاء اشتراك التحديث YYYY-MM-DD")
    ap.add_argument("--machine-id", default="", help="ربط بجهاز محدّد (اختياري)")
    ap.add_argument("--private", default=str(ROOT / "keys" / "vendor_private.pem"))
    ap.add_argument("--out", default="", help="مسار الإخراج (افتراضي dist/license-<customer>.tcl)")
    args = ap.parse_args(argv)

    priv = Path(args.private)
    if not priv.exists():
        raise SystemExit(f"❌ المفتاح الخاصّ غير موجود: {priv}\n   ولّده بـ: python -m scripts.gen_keys")
    try:
        datetime.strptime(args.until, "%Y-%m-%d")
    except ValueError:
        raise SystemExit("❌ صيغة التاريخ يجب أن تكون YYYY-MM-DD")

    lic = {
        "product": "Transit Cadet",
        "customer_id": args.customer,
        "customer_name": args.name,
        "tier": args.tier,
        "tariff_updates_until": args.until,
        "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if args.machine_id:
        lic["machine_id"] = args.machine_id

    content = licensing.issue(priv.read_bytes(), lic)
    out = Path(args.out) if args.out else (ROOT / "dist" / f"license-{args.customer}.tcl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    print(f"✅ ترخيص | license: {out}")
    print(f"   الزبون | customer: {args.name} ({args.customer})  ·  تيير {args.tier}")
    print(f"   تحديثات حتى | updates until: {args.until}"
          + (f"  ·  مربوط بجهاز {args.machine_id}" if args.machine_id else ""))
    print("ℹ️  سلّم هذا الملفّ للزبون ليضعه باسم license.tcl في جذر التطبيق (أو حدّد LICENSE_FILE).")


if __name__ == "__main__":
    main()
