"""توليد زوج مفاتيح ناشر التحديثات | generate the vendor update-signing keypair.

يُشغَّل مرّةً واحدة لدى الناشر. يكتب:
  - keys/vendor_private.pem      ← المفتاح الخاصّ (سرّيّ، لا يُشارَك ولا يُلتزَم في git)
  - app/keys/vendor_public.pem   ← المفتاح العامّ (يُشحن مع التطبيق ويُلتزَم)

⚠️ احتفظ بالمفتاح الخاصّ في مكانٍ آمن (نسخة احتياطية مشفّرة). فقدانُه يعني عدم
القدرة على توقيع تحديثاتٍ أو تراخيصَ مستقبلية بنفس الهويّة؛ تسرُّبه يعني أنّ
غيرك يستطيع تزوير تحديثاتٍ موثوقة.

التشغيل | run:
    python -m scripts.gen_keys
    python -m scripts.gen_keys --force      # استبدال مفاتيح موجودة
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import _signing  # noqa: E402
from app.console import enable_utf8  # noqa: E402


def main(argv=None) -> None:
    enable_utf8()
    ap = argparse.ArgumentParser(description="توليد مفاتيح ناشر التحديثات")
    ap.add_argument("--private", default=str(ROOT / "keys" / "vendor_private.pem"))
    ap.add_argument("--public", default=str(ROOT / "app" / "keys" / "vendor_public.pem"))
    ap.add_argument("--force", action="store_true", help="استبدل المفاتيح الموجودة")
    args = ap.parse_args(argv)

    priv_path, pub_path = Path(args.private), Path(args.public)
    if priv_path.exists() and not args.force:
        raise SystemExit(f"❌ المفتاح موجود مسبقًا: {priv_path}\n   استخدم --force للاستبدال (حذِرًا!).")

    if not _signing.HAVE_CRYPTO:
        raise SystemExit("❌ يتطلّب: pip install cryptography")

    priv_pem, pub_pem = _signing.generate_keypair()
    priv_path.parent.mkdir(parents=True, exist_ok=True)
    pub_path.parent.mkdir(parents=True, exist_ok=True)
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    try:  # تقييد صلاحيات المفتاح الخاصّ قدر الإمكان (POSIX) | best-effort chmod
        priv_path.chmod(0o600)
    except Exception:
        pass

    print(f"✅ مفتاح خاصّ | private (سرّيّ): {priv_path}")
    print(f"✅ مفتاح عامّ | public (يُشحن): {pub_path}")
    print("⚠️  انسخ المفتاح الخاصّ احتياطيًّا بأمان، ولا تلتزمه في git (مغطّى في .gitignore).")


if __name__ == "__main__":
    main()
