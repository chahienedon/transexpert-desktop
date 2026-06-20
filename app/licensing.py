"""الترخيص واشتراك التحديث | licensing & update-subscription gate.

الترخيص ملفٌّ موقّع رقميًّا (Ed25519) يصدره الناشر لكلّ زبون. يحمل التيير
(الباقة) وتاريخ انتهاء اشتراك التحديث `tariff_updates_until` وربطًا اختياريًّا
بالجهاز `machine_id`. هذا هو **القفل التجاري**: عند تطبيق إصدار تعريفة جديد،
يرفض المُحدِّث تطبيق إصدارٍ يسري بعد انتهاء الاشتراك — فالنسخة بلا اشتراكٍ سارٍ
تبقى على تعريفةٍ قديمة، عديمة القيمة قانونيًّا.

صيغة الملفّ (`license.tcl`): JSON يحوي `payload` (base64 لمحتوى الترخيص
المُوقَّع حرفيًّا) و`signature` (base64). التحقّق يفكّ payload ويتثبّت من توقيعه
بالمفتاح العامّ المشحون مع التطبيق، ثمّ يقرأ الحقول.
"""
from __future__ import annotations

import base64
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from . import _signing

TIERS = ("solo", "office", "pro")


def machine_id() -> str:
    """مُعرّف جهاز مستقرّ (غير عكوس) لربط الترخيص | stable machine fingerprint."""
    return hashlib.sha256(f"tc:{uuid.getnode()}".encode()).hexdigest()[:16]


def issue(private_pem: bytes, license_data: dict[str, Any]) -> str:
    """يصدر محتوى ملفّ ترخيصٍ موقّع (للناشر فقط). يُرجع نصّ JSON للكتابة."""
    payload = json.dumps(license_data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    sig = _signing.sign_bytes(private_pem, payload)
    return json.dumps(
        {"payload": base64.b64encode(payload).decode("ascii"), "signature": sig},
        ensure_ascii=False,
        indent=2,
    )


def load_license(path, public_pem: bytes | None) -> tuple[dict[str, Any] | None, list[str]]:
    """يقرأ ترخيصًا ويتحقّق من توقيعه. يُرجع (الترخيص أو None، مشاكل)."""
    p = Path(path)
    if not p.exists():
        return None, ["لا يوجد ملفّ ترخيص | no license file"]
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        payload = base64.b64decode(obj["payload"])
    except Exception as e:
        return None, [f"ملفّ ترخيص تالف | malformed license: {e}"]

    problems: list[str] = []
    if public_pem:
        if not _signing.verify_bytes(public_pem, payload, obj.get("signature", "")):
            return None, ["توقيع الترخيص غير صالح — مرفوض | invalid license signature"]
    else:
        problems.append("⚠ لا مفتاح عامّ للتحقّق من توقيع الترخيص")

    try:
        lic = json.loads(payload)
    except Exception as e:
        return None, [f"محتوى ترخيص غير صالح: {e}"]
    return lic, problems


def machine_ok(lic: dict[str, Any]) -> bool:
    """هل الترخيص مربوطٌ بهذا الجهاز (أو غير مربوط أصلًا)؟"""
    bound = lic.get("machine_id")
    return not bound or bound == machine_id()


def subscription_allows_edition(lic: dict[str, Any], manifest: dict[str, Any]) -> tuple[bool, str]:
    """بوّابة الاشتراك: هل يُسمح بتطبيق هذا الإصدار وفق تاريخ انتهاء التحديث؟

    القاعدة: تاريخ سريان الإصدار (`effective_from`، أو تاريخ بنائه) يجب ألّا
    يتجاوز `tariff_updates_until` في الترخيص.
    """
    if not machine_ok(lic):
        return False, "الترخيص مربوطٌ بجهازٍ آخر | license bound to a different machine"
    until = lic.get("tariff_updates_until")
    if not until:
        return True, ""  # ترخيص بلا قيد تحديث = مسموح
    eff = manifest.get("effective_from") or (manifest.get("created_at") or "")[:10]
    if eff and eff > until:
        return (
            False,
            f"اشتراك التحديث ينتهي في {until}؛ هذا الإصدار يسري من {eff} — "
            f"جدّد الاشتراك لتطبيقه | update subscription expired",
        )
    return True, ""


def describe(lic: dict[str, Any]) -> dict[str, Any]:
    """ملخّصٌ آمن للعرض (بلا أسرار) | safe summary for display."""
    return {
        "customer_id": lic.get("customer_id"),
        "customer_name": lic.get("customer_name"),
        "tier": lic.get("tier"),
        "tariff_updates_until": lic.get("tariff_updates_until"),
        "machine_bound": bool(lic.get("machine_id")),
        "machine_ok": machine_ok(lic),
        "issued_at": lic.get("issued_at"),
    }
