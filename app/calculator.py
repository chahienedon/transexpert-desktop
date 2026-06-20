"""حاسبة التكلفة الجمركية | landed-cost calculator.

تحسب إجمالي الرسوم والضرائب على سطر تعريفة انطلاقًا من القيمة الجمركية (CIF)،
محترمةً **ترتيب الاحتساب والوعاء** المخزَّنين في duty_rate:

النموذج القياسي الجزائري (تحقّق من الوعاء الدقيق لكل رسم في نصّك):
    القيمة الجمركية (VD) = CIF
    DD   = VD × نسبة DD
    DAPS = VD × نسبة DAPS            (الوعاء = VD، كالـ DD، بلا إعفاء)
    TIC  = VD × نسبة TIC (قيمي)  أو  مبلغ نوعي × الكمية
    TVA  = (VD + DD + DAPS + TIC) × نسبة TVA     ← تُحتسب على المجموع
    إجمالي الرسوم = DD + DAPS + TIC + TVA
    التكلفة النهائية = CIF + إجمالي الرسوم

القاعدة العامة المطبَّقة برمجيًا: رسمُ القيمة المضافة (TVA) وعاؤه = CIF + بقية
الرسوم؛ وبقية الرسوم وعاؤها = CIF (إلا إن نصّ الوعاء على "+ DD"). نوعُ الرسم
(قيمي/نوعي) من rate_type. لا يخترع النظام أي نسبة — يأخذها كما خُزّنت من الكتاب.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class CostLine:
    code: str                 # DD | TVA | DAPS | TIC ...
    name: str
    rate_type: str            # ad_valorem | specific
    rate: float | None        # ٪ أو مبلغ نوعي | percent or specific amount
    base: float               # الوعاء | the base the rate applied to
    amount: float             # المبلغ المستحقّ | computed amount
    source_page: int | None = None
    note: str | None = None


@dataclass
class CostBreakdown:
    cif: float
    currency: str
    quantity: float | None
    lines: list[CostLine] = field(default_factory=list)
    total_duties: float = 0.0       # مجموع كل الرسوم والضرائب | sum of all levies
    total_tax: float = 0.0          # ضريبة القيمة المضافة TVA فقط | VAT only
    landed_cost: float = 0.0        # CIF + الرسوم
    eur_rate: float | None = None   # سعر الصرف: 1 EUR = eur_rate DZD | rate to convert to EUR
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = {
            "cif": round(self.cif, 2), "currency": self.currency,
            "quantity": self.quantity,
            "lines": [{
                "code": x.code, "name": x.name, "rate_type": x.rate_type,
                "rate": x.rate, "base": round(x.base, 2), "amount": round(x.amount, 2),
                "source_page": x.source_page, "note": x.note,
            } for x in self.lines],
            "total_customs_duty": round(_sum_code(self, "DD"), 2),  # الرسم الجمركي DD
            "total_tax": round(self.total_tax, 2),                  # الضريبة TVA
            "total_duties": round(self.total_duties, 2),            # إجمالي الرسوم والضرائب
            "landed_cost": round(self.landed_cost, 2),
            "effective_rate_pct": round(100 * self.total_duties / self.cif, 2) if self.cif else 0,
            "warnings": self.warnings,
        }
        # تحويل إلى اليورو إن تَوفّر سعر صرف (والعملة الأصل دج) | EUR conversion
        if self.eur_rate and self.eur_rate > 0 and self.currency != "EUR":
            r = float(self.eur_rate)
            d["eur"] = {
                "rate": r,                                   # 1 EUR = r DZD
                "cif": round(self.cif / r, 2),
                "total_tax": round(self.total_tax / r, 2),
                "total_duties": round(self.total_duties / r, 2),
                "landed_cost": round(self.landed_cost / r, 2),
            }
        return d


def compute_landed_cost(duties: list[dict[str, Any]], cif: float,
                        quantity: float | None = None, currency: str = "DZD",
                        eur_rate: float | None = None) -> CostBreakdown:
    """يحسب التفصيل من قائمة الرسوم (كما تُعيدها intelligence().duties).

    duties: عناصر تحوي duty_code, rate_type, rate_percent, rate_specific,
            per_unit, assiette_base, cascade_order, source_page.
    eur_rate: سعر صرف اختياري (1 EUR = eur_rate DZD) لعرض الإجماليات باليورو.
    """
    bd = CostBreakdown(cif=float(cif), currency=currency, quantity=quantity, eur_rate=eur_rate)
    ordered = sorted(duties, key=lambda d: (d.get("cascade_order") or 99))
    other_duties_sum = 0.0       # مجموع الرسوم غير الـ TVA (وعاء الـ TVA)

    for d in ordered:
        code = (d.get("duty_code") or "").upper()
        name = d.get("duty_name_ar") or d.get("duty_name_fr") or code
        rtype = d.get("rate_type") or "ad_valorem"
        page = d.get("source_page")
        is_tva = code == "TVA"

        if rtype == "specific" and d.get("rate_specific") is not None:
            rate = float(d["rate_specific"])
            if quantity is None:
                bd.warnings.append(f"{code}: رسم نوعي يتطلّب الكمية — تجاهلناه | specific duty needs quantity")
                continue
            base = quantity
            amount = rate * quantity
            line_note = f"نوعي: {rate}/{d.get('per_unit') or 'وحدة'} × {quantity}"
        else:
            rate = d.get("rate_percent")
            if rate is None:
                continue
            rate = float(rate)
            if is_tva:
                base = bd.cif + other_duties_sum            # وعاء الـ TVA = CIF + الرسوم
            elif "DD" in (d.get("assiette_base") or "") and code != "DD":
                base = bd.cif + _sum_code(bd, "DD")          # وعاء ينصّ على "+ DD"
            else:
                base = bd.cif                                # الوعاء = القيمة الجمركية
            amount = base * rate / 100.0
            line_note = None

        bd.lines.append(CostLine(code, name, rtype, rate, base, amount, page, line_note))
        if not is_tva:
            other_duties_sum += amount

    bd.total_duties = sum(x.amount for x in bd.lines)
    bd.total_tax = _sum_code(bd, "TVA")          # الضريبة على القيمة المضافة
    bd.landed_cost = bd.cif + bd.total_duties
    if not any((x.code == "TVA") for x in bd.lines):
        bd.warnings.append("لا توجد TVA في البيانات لهذا الصنف — تحقّق من الكتاب.")
    return bd


def _sum_code(bd: CostBreakdown, code: str) -> float:
    return sum(x.amount for x in bd.lines if x.code == code)
