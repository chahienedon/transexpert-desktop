"""مُحلِّل تعريفة الجمارك الجزائرية (PDF الرسمي) | parser for the Algerian DGD tariff PDF.

مبني على بنية "Tarif Douanier" الرقمي للمديرية العامة للجمارك (نسخة SH2022/2024):
الجدول أعمدة ثابتة لكن مواضعها (x) تتغيّر بين الفصول، لذا **نكتشف مواضع
الأعمدة لكل صفحة من سطر العناوين** (D.D / T.V.A / G.U / U.Q.N / F.A.P)، ثم
نُسنِد كل كلمة إلى عمودها حسب إحداثي x. هذا يعالج الخلايا الملتفّة (وصف/DAPS/
رموز رقابة تمتدّ على أسطر إضافية).

لكل سطر تعريفة (10 أرقام) نستخرج:
    code(10) · clé(حرف G.U) · UQN(وحدة) · désignation(FR) · D.D٪ · T.V.A٪
    · DAPS٪ (من عمود "Autres") · رموز F.A.P (C.C/I.S.V/D.S.V → قيود)

⚠️ النِسب تُنقل حرفيًا من الكتاب؛ مفتاح التحقق (clé) حرفٌ يُخزَّن كما هو ولا
   يُحسب. رموز F.A.P تُخزَّن حرفيًا مع شرح للمؤكَّد منها فقط (انظر FAP_LEGEND).

التشغيل | run:
    python -m app.ingestion.dz_tarif_pdf "Tarif-2024.pdf" --code DZ-2024 \\
        --country الجزائر --pages 48-52 --activate
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings           # noqa: E402
from app.hs_code import digits_only       # noqa: E402
from app.normalize import normalize_query  # noqa: E402

LEAF_RE = re.compile(r"^\d{4}\.\d{2}\.\d{2}\.\d{2}$")   # 10 أرقام منقّطة
HEADING_RE = re.compile(r"^\d{2}\.\d{2}$")              # بند 4 أرقام
DAPS_PCT_RE = re.compile(r"\(?\s*(\d{1,3})\s*%\s*\)?")
NUM_RE = re.compile(r"^\d{1,3}$")
# رمز إجراء إداري (Formalité): حروف مفصولة بنقاط مثل C.C / I.S.V / D.S.V
# نشترط نقطةً واحدة على الأقل كي لا نخلط كلمات الوصف بأحرف كبيرة (USB, ADN) برموز FAP
FAP_CODE_RE = re.compile(r"^[A-Z](?:\.\s?[A-Z])+\.?;?$")

# حدود الأعمدة اليسرى الثابتة | stable left-column x bounds (code/clé/UQN don't shift)
X_CLE = 110.0     # code < 110 ; clé in [110,128)
X_UQN = 128.0     # UQN in [128,178)
X_BODY = 178.0    # désignation + duties + FAP start here

# شرح رموز F.A.P المؤكَّدة فقط | confident FAP expansions (others stored verbatim)
FAP_LEGEND = {
    "C.C": ("technical", "مراقبة المطابقة | Contrôle de conformité"),
    "I.S.V": ("sanitary", "تفتيش صحي بيطري | Inspection sanitaire vétérinaire"),
    "I.S.P": ("phytosanitary", "تفتيش صحي نباتي | Inspection sanitaire phytosanitaire"),
}


def _has_lower(t: str) -> bool:
    """هل يحوي حرفًا صغيرًا؟ يميّز كلمات الوصف عن الأرقام ورموز FAP (كلها كبيرة)."""
    return any(c.islower() for c in t)


def _is_int(t: str) -> bool:
    return bool(NUM_RE.fullmatch(t))


def _is_cell(t: str) -> bool:
    """خلية رسم صالحة: رقم أو شرطة (معفى/لا قيمة) أو 'ex' (مُعفى/exonéré)."""
    return _is_int(t) or t == "-" or t.strip().lower() == "ex"


def _split_body(tokens: list[str]) -> tuple[list[str], float | None, float | None, list[str]]:
    """يفصل سطر الكود إلى (وصف, DD, TVA, بقية) دون الاعتماد على مواضع الأعمدة.

    القاعدة المستقلّة عن الإحداثيات: بعد **آخر كلمة من الوصف** (الكلمات تحوي
    أحرفًا صغيرة) تأتي خلايا الرسوم بالترتيب: [D.D][T.V.A][Autres]… كلٌّ منها
    رقمٌ أو شرطة "-" (تعني معفى/لا قيمة). نقرأها **موضعيًّا مع احترام الشُرَط**
    كي لا نُسند قيمة T.V.A إلى D.D حين تكون D.D شرطة. ثابت مهما انزاحت الأعمدة.
    """
    last_word = -1
    for i, t in enumerate(tokens):
        if _has_lower(t) and not _is_aux(t) and not _is_cell(t):  # 'ex' ليس كلمة وصف
            last_word = i
    desig = [t for t in tokens[: last_word + 1] if t != "-"]   # نُسقط شُرَط التفرّع (قبل الوصف)
    duty = tokens[last_word + 1:]                               # نُبقي "-"/"ex" كعلامات مواضع

    def cell(tok):  # قيمة الخلية: رقم، أو 0 لـ 'ex'/معفى، أو None لشرطة
        if _is_int(tok):
            return float(tok)
        if tok.strip().lower() == "ex":
            return 0.0
        return None

    i = 0
    # تخطّ ذيل وصفٍ بأحرف كبيرة قبل أول خلية رسم | skip uppercase desc tail before DD cell
    while i < len(duty) and not _is_cell(duty[i]):
        if _is_aux(duty[i]):
            break
        i += 1
    dd = tva = None
    if i < len(duty) and _is_cell(duty[i]):    # خلية D.D
        dd = cell(duty[i])
        i += 1
    if i < len(duty) and _is_cell(duty[i]):    # خلية T.V.A
        tva = cell(duty[i])
        i += 1
    rest = duty[i:]                            # Autres/DAPS/TIC/FAP
    return desig, dd, tva, rest


def _group_lines(words: list[dict]) -> list[list[dict]]:
    """تجميع الكلمات إلى أسطر بصرية حسب الإحداثي العمودي (top)."""
    buckets: dict[int, list[dict]] = {}
    for w in words:
        buckets.setdefault(round(w["top"] / 3), []).append(w)
    lines = []
    for key in sorted(buckets):
        row = sorted(buckets[key], key=lambda w: w["x0"])
        lines.append(row)
    return lines


def _printed_page(text: str) -> int | None:
    # رقم الصفحة في التذييل مثل "- 49 -" — نتجاهل سنة الترويسة "- 2024 -"
    cands = [int(m) for m in re.findall(r"-\s*(\d{1,4})\s*-", text or "")]
    cands = [c for c in cands if c != 2024 and c < 1500]
    return cands[-1] if cands else None


def _finalize(rec: dict, records: list, headings: dict) -> None:
    if not rec:
        return
    if rec["type"] == "leaf":
        rec["designation"] = re.sub(r"\s+", " ", " ".join(rec["desig"]).strip())
        records.append(rec)
    else:  # heading
        desc = re.sub(r"\s+", " ", " ".join(rec["desig"]).strip())
        if rec["code"] not in headings:
            headings[rec["code"]] = desc


def parse_pdf(path: Path, page_range: tuple[int, int] | None = None) -> tuple[list, dict, dict]:
    """يحلّل الكتاب ويُرجع (records, headings, stats). page_range بأرقام صفحات 1-based."""
    import pdfplumber

    records: list[dict] = []
    headings: dict[str, str] = {}
    stats = {"pages": 0, "leaves": 0}
    section = chapter = None

    def band(x: float) -> str:
        if x < X_CLE:
            return "code"
        if x < X_UQN:
            return "cle"
        if x < X_BODY:
            return "uqn"
        return "body"

    with pdfplumber.open(str(path)) as pdf:
        lo, hi = (page_range or (1, len(pdf.pages)))
        for pidx in range(lo - 1, min(hi, len(pdf.pages))):
            page = pdf.pages[pidx]
            words = page.extract_words(use_text_flow=False, keep_blank_chars=False)
            if not words:
                continue
            printed = _printed_page(page.extract_text() or "") or (pidx + 1)
            stats["pages"] += 1

            for i, w in enumerate(words):
                if w["text"] == "SECTION" and i + 1 < len(words):
                    section = words[i + 1]["text"]
                if w["text"] == "CHAPITRE" and i + 1 < len(words):
                    chapter = words[i + 1]["text"]

            current: dict = {}
            for line in _group_lines(words):
                line = [w for w in line if 100 < w["top"] < 805]   # تجاهل الترويسة/التذييل
                if not line:
                    continue
                first = line[0]["text"]
                line_text = " ".join(w["text"] for w in line)
                if (line_text.startswith("(*")
                        or first in ("DOUANES", "DIRECTION", "SECTION", "CHAPITRE")
                        or "FISCALIT" in line_text
                        or re.fullmatch(r"[-\s]*\d{1,4}[-\s]*", line_text)):
                    continue

                # وزّع الكلمات: كود/مفتاح/وحدة (يسار ثابت) + جسم (وصف+رسوم+FAP)
                cle = [w["text"] for w in line if band(w["x0"]) == "cle"]
                uqn = [w["text"] for w in line if band(w["x0"]) == "uqn"]
                body = [w["text"] for w in line if band(w["x0"]) == "body"]

                is_leaf = LEAF_RE.match(first) and line[0]["x0"] < X_CLE
                is_heading = HEADING_RE.match(first) and line[0]["x0"] < X_CLE

                if is_leaf:
                    _finalize(current, records, headings)
                    code = digits_only(first)
                    desig, dd, tva, rest = _split_body(body)
                    current = {
                        "type": "leaf", "code": code, "chapter": code[:2],
                        "heading": code[:4], "hs6": code[:6],
                        "cle": " ".join(cle).strip() or None,
                        "unit": _clean_unit(uqn),
                        "desig": desig, "dd": dd, "tva": tva, "right": rest,
                        "section": section, "page": printed,
                    }
                    stats["leaves"] += 1
                elif is_heading:
                    _finalize(current, records, headings)
                    current = {"type": "heading", "code": digits_only(first),
                               "desig": [t for t in body if t != "-"], "page": printed}
                else:
                    # عنوان تفرّع (يبدأ بـ "-" وينتهي بـ ":") → تجاهل
                    if first == "-" and line_text.rstrip().endswith(":"):
                        continue
                    if current:  # امتداد: وصف ملتفّ يسارًا، DAPS/FAP يمينًا
                        for t in body:
                            if t == "-":
                                continue
                            if _is_aux(t):
                                if current["type"] == "leaf":
                                    current["right"].append(t)   # DAPS/TIC/FAP ملتفّ
                            else:
                                current["desig"].append(t)       # وصف ملتفّ
            _finalize(current, records, headings)

    return records, headings, stats


def _is_aux(t: str) -> bool:
    """رمز DAPS/TIC/FAP أو نسبة بين قوسين | a DAPS/TIC/FAP/percent token (not designation)."""
    u = t.strip()
    return (u.upper().startswith(("DAPS", "TIC")) or "%" in u or u.startswith("(")
            or bool(FAP_CODE_RE.match(u)))


def _clean_unit(tokens: list[str]) -> str | None:
    toks = [t for t in tokens if t not in ("1", "-")]
    return " ".join(toks).strip() or None


def _num(tokens: list[str]):
    for t in tokens:
        if NUM_RE.match(t):
            return float(t)
    return None


def parse_right(right_tokens: list[str]) -> tuple[float | None, float | None, list[str]]:
    """يفصل عمود 'Autres' (DAPS/TIC) عن رموز F.A.P | split the right region.

    يجمع الرموز المجزّأة (مثل "C." + "C" → "C.C" و"I.S .V" → "I.S.V") قبل
    الاستخراج كي لا تضيع.
    """
    joined = " ".join(right_tokens)
    daps = tic = None
    m = re.search(r"DAPS\s*\(?\s*(\d{1,3})\s*%", joined)
    if m:
        daps = float(m.group(1))
    m = re.search(r"TIC\s*\(?\s*(\d{1,3})\s*%", joined)
    if m:
        tic = float(m.group(1))
    cleaned = re.sub(r"(DAPS|TIC)\s*\([^)]*\)", " ", joined)   # احذف DAPS/TIC (..)
    cleaned = re.sub(r"[()%]", " ", cleaned)
    compact = re.sub(r"\s*\.\s*", ".", cleaned)               # ادمج الرموز المجزّأة
    fap, seen = [], set()
    for code in re.findall(r"[A-Z](?:\.[A-Z])+", compact):
        if code not in seen:
            seen.add(code)
            fap.append(code)
    return daps, tic, fap


# ---- التحميل إلى قاعدة البيانات | load into DB ------------------------------

def load_records(conn, version_id: int, records: list, headings: dict, doc_id: int,
                 filename: str = "") -> dict:
    cur = conn.cursor()
    stats = {"items": 0, "duties": 0, "restrictions": 0}

    def duty_type_id(code, nar, nfr):
        row = cur.execute("SELECT id FROM duty_type WHERE code=?", (code,)).fetchone()
        return row[0] if row else cur.execute(
            "INSERT INTO duty_type (code, name_ar, name_fr) VALUES (?,?,?)", (code, nar, nfr)
        ).lastrowid

    dd_t = duty_type_id("DD", "الرسوم الجمركية", "Droits de Douane")
    tva_t = duty_type_id("TVA", "الرسم على القيمة المضافة", "TVA")
    daps_t = duty_type_id("DAPS", "الرسم الإضافي المؤقت للوقاية", "Droit Additionnel Provisoire de Sauvegarde")
    tic_t = duty_type_id("TIC", "الرسم الداخلي على الاستهلاك", "Taxe Intérieure de Consommation")
    ch_cache, hd_cache = {}, {}

    for r in records:
        ch, hd = r["chapter"], r["heading"]
        if ch not in ch_cache:
            row = cur.execute("SELECT id FROM hs_chapter WHERE version_id=? AND code=?", (version_id, ch)).fetchone()
            ch_cache[ch] = row[0] if row else cur.execute(
                "INSERT INTO hs_chapter (version_id, code) VALUES (?,?)", (version_id, ch)).lastrowid
        if hd not in hd_cache:
            row = cur.execute("SELECT id FROM hs_heading WHERE version_id=? AND code=?", (version_id, hd)).fetchone()
            hd_cache[hd] = row[0] if row else cur.execute(
                "INSERT INTO hs_heading (version_id, chapter_id, code, title_fr) VALUES (?,?,?,?)",
                (version_id, ch_cache[ch], hd, headings.get(hd))).lastrowid

        desig = r["designation"] or headings.get(hd) or ""
        search = normalize_query(f"{desig} {headings.get(hd, '')}")
        try:
            iid = cur.execute(
                """INSERT INTO tariff_item (version_id, heading_id, code, check_key, chapter_code,
                   heading_code, hs6, description_fr, unit_qty, search_text, source_page, source_ref)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (version_id, hd_cache[hd], r["code"], r["cle"], ch, hd, r["hs6"],
                 desig, r["unit"], search, r["page"], f"{filename} p.{r['page']}"),
            ).lastrowid
        except sqlite3.IntegrityError:
            continue  # كود مكرّر | duplicate code in source
        stats["items"] += 1

        order = 1
        if r["dd"] is not None:
            cur.execute("""INSERT INTO duty_rate (version_id, tariff_item_id, duty_type_id, rate_type,
                        rate_percent, assiette_base, cascade_order, source_page, notes)
                        VALUES (?,?,?, 'ad_valorem', ?, 'القيمة الجمركية CIF', ?, ?, 'من الكتاب الرسمي')""",
                        (version_id, iid, dd_t, r["dd"], order, r["page"]))
            stats["duties"] += 1
        daps, tic, fap = parse_right(r["right"])
        if daps is not None:
            order += 1
            cur.execute("""INSERT INTO duty_rate (version_id, tariff_item_id, duty_type_id, rate_type,
                        rate_percent, assiette_base, cascade_order, source_page, notes)
                        VALUES (?,?,?, 'ad_valorem', ?, 'القيمة الجمركية CIF', ?, ?, 'DAPS')""",
                        (version_id, iid, daps_t, daps, order, r["page"]))
            stats["duties"] += 1
        if tic is not None:
            order += 1
            cur.execute("""INSERT INTO duty_rate (version_id, tariff_item_id, duty_type_id, rate_type,
                        rate_percent, assiette_base, cascade_order, source_page, notes)
                        VALUES (?,?,?, 'ad_valorem', ?, 'القيمة الجمركية + DD', ?, ?, 'TIC')""",
                        (version_id, iid, tic_t, tic, order, r["page"]))
            stats["duties"] += 1
        if r["tva"] is not None:
            cur.execute("""INSERT INTO duty_rate (version_id, tariff_item_id, duty_type_id, rate_type,
                        rate_percent, assiette_base, cascade_order, source_page, notes)
                        VALUES (?,?,?, 'ad_valorem', ?, 'القيمة الجمركية + الرسوم', 9, ?, 'من الكتاب الرسمي')""",
                        (version_id, iid, tva_t, r["tva"], r["page"]))
            stats["duties"] += 1
        for code in fap:
            kind, desc = FAP_LEGEND.get(code, ("control", f"رمز إجراء إداري | Formalité: {code}"))
            cur.execute("""INSERT INTO restriction (version_id, tariff_item_id, direction, kind,
                        authority, description_fr, legal_reference, source_page)
                        VALUES (?,?, 'import', ?, ?, ?, ?, ?)""",
                        (version_id, iid, kind, "DGD", f"{desc} ({code})",
                         "Tarif Douanier — F.A.P", r["page"]))
            stats["restrictions"] += 1
    conn.commit()
    return stats


def main(argv=None) -> None:
    from app.console import enable_utf8
    enable_utf8()
    ap = argparse.ArgumentParser(description="تحميل تعريفة الجمارك الجزائرية من PDF الرسمي")
    ap.add_argument("pdf")
    ap.add_argument("--code", required=True, help="رمز الإصدار مثل DZ-2024")
    ap.add_argument("--country", default="الجزائر")
    ap.add_argument("--pages", help="نطاق صفحات 1-based مثل 48-52 (افتراضيًا الكل)")
    ap.add_argument("--db", default=str(settings.DEMO_DB_PATH))
    ap.add_argument("--activate", action="store_true")
    args = ap.parse_args(argv)

    page_range = None
    if args.pages:
        a, b = args.pages.split("-")
        page_range = (int(a), int(b))

    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA foreign_keys=ON")
    vid = conn.execute(
        """INSERT INTO tariff_version (code, country, title, hs_edition, status, source_note)
           VALUES (?,?,?, 'HS2022', 'draft', ?)""",
        (args.code, args.country, f"Tarif Douanier {args.code}",
         f"Imported from {Path(args.pdf).name}"),
    ).lastrowid
    doc = conn.execute(
        "INSERT INTO source_document (version_id, filename, file_type) VALUES (?,?,?)",
        (vid, Path(args.pdf).name, "pdf"),
    ).lastrowid
    conn.commit()

    print(f"… تحليل PDF | parsing {Path(args.pdf).name} …")
    records, headings, pstats = parse_pdf(Path(args.pdf), page_range)
    print(f"  صفحات: {pstats['pages']} | بنود 4 أرقام: {len(headings)} | أسطر 10 أرقام: {pstats['leaves']}")
    lstats = load_records(conn, vid, records, headings, doc, Path(args.pdf).name)
    print(f"  أصناف محمّلة | items: {lstats['items']} | رسوم: {lstats['duties']} | قيود: {lstats['restrictions']}")

    if args.activate:
        from app.ingestion.excel_loader import activate_version
        activate_version(conn, vid)
        print(f"✅ تم تفعيل الإصدار #{vid} | activated.")
    else:
        print(f"ℹ️ إصدار مسوّدة #{vid} — فعّله عند الجاهزية.")
    conn.close()


if __name__ == "__main__":
    main()
