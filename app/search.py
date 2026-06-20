"""محرك البحث الجمركي الهجين | hybrid customs-tariff search engine.

عند إدخال اسم منتج (عربي/فرنسي) أو كود، يرتّب المحرك المطابقات وفق
استراتيجية متدرّجة، ثم يجمّع "البطاقة الجمركية الكاملة" لكل نتيجة:
الكود (10 أرقام) + مفتاح التحقق، الفصل/البند، الرسوم، القيود، الاتفاقيات،
الملاحظات القانونية — مع **المصدر ورقم الصفحة** لكل معلومة.

ترتيب المطابقة | matching cascade (highest confidence first):
    1) كود مباشر         exact / prefix HS-code lookup
    2) اسم شائع مطابق     exact normalized alias match
    3) تطابق نصّي كامل    full-text token match on description/aliases
    4) تطابق ضبابي        fuzzy (rapidfuzz token_set_ratio, fallback difflib)
    [الإنتاج] 5) دلالي     pgvector cosine on embeddings (see note below)

هذا الملف يعمل فوق أي اتصال DB-API (sqlite3 في النموذج، أو psycopg).
البحث الضبابي يتم في بايثون لمرونة العربية؛ في الإنتاج تُسرّعه فهارس
pg_trgm/GIN وtsvector وHNSW المعرّفة في db/schema_postgres.sql.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .hs_code import digits_only, format_dotted
from .normalize import normalize_query, tokenize

# scorer ضبابي: rapidfuzz إن توفّر (الأفضل)، وإلا بديل token-aware على difflib
try:  # pragma: no cover - اختياري
    from rapidfuzz import fuzz

    def _ratio(a: str, b: str) -> float:
        return float(fuzz.token_set_ratio(a, b))
except Exception:  # pragma: no cover
    from difflib import SequenceMatcher

    def _seq(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio() * 100.0

    def _ratio(a: str, b: str) -> float:
        """بديل واعٍ بالكلمات: لا نقارن الاستعلام بالنص الطويل كاملًا فحسب،
        بل نطابق كل كلمة استعلام بأقرب كلمة في النص (يعالج الأخطاء المطبعية)."""
        full = _seq(a, b)
        at, bt = a.split(), b.split()
        if not at or not bt:
            return full
        token_avg = sum(max(_seq(t, w) for w in bt) for t in at) / len(at)
        return max(full, token_avg)


# أوزان الترتيب | confidence weights per match type
WEIGHTS = {
    "code": 100.0,
    "alias_exact": 96.0,
    "fulltext": 88.0,
    "fuzzy": 0.0,        # = درجة rapidfuzz نفسها (0..100)
}

# كلمات وظيفية تُستبعد من بوابة الترشيح | stopwords excluded from candidate gating
# (فرنسية + عربية مطبّعة). تبقى مستعملة في التقييم الضبابي.
STOPWORDS = {
    # français
    "de", "des", "du", "la", "le", "les", "l", "d", "et", "ou", "en", "a", "au",
    "aux", "un", "une", "pour", "par", "sur", "dans", "avec", "sans", "the", "of",
    "ne", "ni", "se", "y", "compris", "autre", "autres", "meme",
    # عربي (بعد التطبيع)
    "من", "في", "علي", "الي", "و", "او", "عن", "مع", "ال", "التي", "الذي", "اخري",
    "غير", "ذلك", "هذه", "هذا",
}


@dataclass
class SearchResult:
    item_id: int
    code: str
    code_dotted: str
    check_key: str | None
    chapter_code: str
    heading_code: str
    description_ar: str | None
    description_fr: str | None
    score: float
    match_type: str               # code | alias_exact | fulltext | fuzzy
    matched_on: str               # النص الذي طابق
    source_page: int | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "code": self.code,
            "code_dotted": self.code_dotted,
            "check_key": self.check_key,
            "chapter_code": self.chapter_code,
            "heading_code": self.heading_code,
            "description_ar": self.description_ar,
            "description_fr": self.description_fr,
            "score": round(self.score, 1),
            "match_type": self.match_type,
            "matched_on": self.matched_on,
            "source_page": self.source_page,
        }


@dataclass
class ItemIntelligence:
    """البطاقة الجمركية الكاملة لسطر تعريفة | full dossier for one tariff line."""
    item: dict[str, Any]
    chapter: dict[str, Any] | None
    heading: dict[str, Any] | None
    duties: list[dict[str, Any]] = field(default_factory=list)        # رسوم محلية | domestic levies
    preferences: list[dict[str, Any]] = field(default_factory=list)   # إجراءات تفضيلية | preferential
    restrictions: list[dict[str, Any]] = field(default_factory=list)
    agreements: list[dict[str, Any]] = field(default_factory=list)
    legal_notes: list[dict[str, Any]] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)


class TariffSearchEngine:
    """محرك بحث فوق اتصال DB-API (sqlite3 / psycopg).

    Pass a connection whose cursor returns rows accessible by column name
    (sqlite3.Row, or psycopg dict rows). `active_version_id` scopes every
    query to the currently-active tariff edition (dynamic updates).
    """

    def __init__(self, conn: Any, active_version_id: int):
        self.conn = conn
        self.version_id = active_version_id

    # -- أدوات | helpers -----------------------------------------------------
    def _rows(self, sql: str, params: tuple = ()) -> list[Any]:
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall()

    @staticmethod
    def _g(row: Any, key: str, default=None):
        """قراءة عمود سواء كان row قابلاً للفهرسة بالاسم أو كان dict."""
        try:
            val = row[key]
            return default if val is None else val
        except (KeyError, IndexError, TypeError):
            return default

    # -- البحث | search ------------------------------------------------------
    def search(self, query: str, limit: int = 10, min_score: float = 55.0) -> list[SearchResult]:
        q_norm = normalize_query(query)
        if not q_norm:
            return []

        # هل المدخل كود؟ (أغلبه أرقام) | is the input a code?
        q_digits = digits_only(query)
        if q_digits and len(q_digits) >= 2 and len(q_digits) >= len(q_norm.replace(" ", "")) - 1:
            results = self._search_by_code(q_digits)
            if results:
                return results[:limit]

        return self._search_by_text(q_norm, query, limit, min_score)

    def _search_by_code(self, q_digits: str) -> list[SearchResult]:
        # مطابقة دقيقة ثم بادئة | exact, then prefix
        rows = self._rows(
            """
            SELECT * FROM tariff_item
            WHERE version_id = ? AND (code = ? OR code LIKE ?)
            ORDER BY (code = ?) DESC, length(code), code
            LIMIT 50
            """,
            (self.version_id, q_digits, q_digits + "%", q_digits),
        )
        out = []
        for r in rows:
            exact = self._g(r, "code") == q_digits
            out.append(self._to_result(r, WEIGHTS["code"] if exact else 99.0,
                                        "code", self._g(r, "code")))
        return out

    def _search_by_text(self, q_norm: str, raw: str, limit: int, min_score: float) -> list[SearchResult]:
        tokens = tokenize(raw)
        best: dict[int, SearchResult] = {}

        def consider(r: Any, score: float, mtype: str, matched_on: str):
            iid = self._g(r, "id")
            prev = best.get(iid)
            if prev is None or score > prev.score:
                best[iid] = self._to_result(r, score, mtype, matched_on)

        # (2) مطابقة اسم شائع دقيقة | exact alias
        for a in self._rows(
            """SELECT pa.alias, ti.* FROM product_alias pa
               JOIN tariff_item ti ON ti.id = pa.tariff_item_id
               WHERE pa.version_id = ? AND pa.alias_norm = ?""",
            (self.version_id, q_norm),
        ):
            consider(a, WEIGHTS["alias_exact"], "alias_exact", self._g(a, "alias"))

        # المرشّحون: أي سطر يشارك في رمز/كلمة واحدة على الأقل | candidate set via token LIKE
        candidates = self._candidate_rows(tokens)

        for r in candidates:
            hay = self._g(r, "search_text") or normalize_query(
                f"{self._g(r,'description_ar','')} {self._g(r,'description_fr','')}"
            )
            # (3) تطابق كامل: كل الكلمات موجودة | all query tokens present
            if tokens and all(t in hay for t in tokens):
                consider(r, WEIGHTS["fulltext"] + min(len(tokens), 5), "fulltext", hay[:60])
            # (4) ضبابي | fuzzy
            score = _ratio(q_norm, hay)
            if score >= min_score:
                consider(r, score, "fuzzy", hay[:60])

        ranked = sorted(best.values(), key=lambda x: x.score, reverse=True)
        return ranked[:limit]

    def _candidate_rows(self, tokens: list[str], limit: int = 4000) -> list[Any]:
        if not tokens:
            return self._rows(
                "SELECT * FROM tariff_item WHERE version_id = ? LIMIT ?",
                (self.version_id, limit),
            )
        # نُسقط الكلمات الوظيفية من بوابة الترشيح (لكن نُبقيها في التقييم) كي
        # لا تُغرِق "de/la/في/من" المرشّحين وتُقصّ النتائج البعيدة في الكتاب.
        content = [t for t in tokens if t not in STOPWORDS and len(t) > 1] or tokens
        like = " OR ".join(["search_text LIKE ?"] * len(content))
        # نرتّب حسب عدد الكلمات المطابِقة تنازليًا قبل القصّ (relevance before LIMIT)
        match = " + ".join(["(search_text LIKE ?)"] * len(content))
        likes = [f"%{t}%" for t in content]
        params = [self.version_id, *likes, *likes, limit]
        return self._rows(
            f"""SELECT * FROM tariff_item WHERE version_id = ? AND ({like})
                ORDER BY ({match}) DESC LIMIT ?""",
            tuple(params),
        )

    def _to_result(self, r: Any, score: float, mtype: str, matched_on: str) -> SearchResult:
        code = self._g(r, "code", "")
        return SearchResult(
            item_id=self._g(r, "id"),
            code=code,
            code_dotted=format_dotted(code),
            check_key=self._g(r, "check_key"),
            chapter_code=self._g(r, "chapter_code", ""),
            heading_code=self._g(r, "heading_code", ""),
            description_ar=self._g(r, "description_ar"),
            description_fr=self._g(r, "description_fr"),
            score=score,
            match_type=mtype,
            matched_on=matched_on or "",
            source_page=self._g(r, "source_page"),
        )

    # -- الذكاء الجمركي: البطاقة الكاملة | full customs dossier ---------------
    def intelligence(self, item_id: int) -> ItemIntelligence | None:
        items = self._rows(
            "SELECT * FROM tariff_item WHERE id = ? AND version_id = ?",
            (item_id, self.version_id),
        )
        if not items:
            return None
        item = self._row_to_dict(items[0])

        chapter = self._first(
            "SELECT * FROM hs_chapter WHERE version_id = ? AND code = ?",
            (self.version_id, item.get("chapter_code")),
        )
        heading = self._first(
            "SELECT * FROM hs_heading WHERE version_id = ? AND code = ?",
            (self.version_id, item.get("heading_code")),
        )

        # الرسوم المحلية بترتيب الاحتساب | domestic levies in cascade order
        duties = [self._row_to_dict(x) for x in self._rows(
            """SELECT dr.*, dt.code AS duty_code, dt.name_ar AS duty_name_ar,
                      dt.name_fr AS duty_name_fr
               FROM duty_rate dr
               JOIN duty_type dt ON dt.id = dr.duty_type_id
               WHERE dr.tariff_item_id = ?
               ORDER BY COALESCE(dr.cascade_order, 99), dt.code""",
            (item_id,),
        )]

        # الإجراءات التفضيلية + شرط إثبات المنشأ | preferential measures + proof condition
        preferences = []
        for p in self._rows(
            """SELECT pm.*, ta.code AS agreement_code, ta.name_ar AS agreement_name_ar,
                      ta.name_fr AS agreement_name_fr, ga.name_ar AS origin_name_ar,
                      ga.name_fr AS origin_name_fr, ga.code AS origin_code
               FROM preference_measure pm
               JOIN trade_agreement ta ON ta.id = pm.agreement_id
               JOIN geographical_area ga ON ga.id = pm.origin_area_id
               WHERE pm.tariff_item_id = ?
               ORDER BY COALESCE(pm.precedence, 99)""",
            (item_id,),
        ):
            row = self._row_to_dict(p)
            row["conditions"] = [self._row_to_dict(c) for c in self._rows(
                "SELECT condition_type, document_code FROM measure_condition WHERE preference_measure_id = ?",
                (row.get("id"),),
            )]
            preferences.append(row)

        restrictions = [self._row_to_dict(x) for x in self._rows(
            "SELECT * FROM restriction WHERE tariff_item_id = ?", (item_id,),
        )]

        # الاتفاقيات المرتبطة (من الإجراءات التفضيلية) | agreements (derived from measures)
        agreements = [self._row_to_dict(x) for x in self._rows(
            """SELECT DISTINCT ta.* FROM trade_agreement ta
               JOIN preference_measure pm ON pm.agreement_id = ta.id
               WHERE pm.tariff_item_id = ?""",
            (item_id,),
        )]

        legal_notes = [self._row_to_dict(x) for x in self._rows(
            """SELECT * FROM legal_note
               WHERE version_id = ? AND (
                    (scope='item'    AND ref_code = ?) OR
                    (scope='heading' AND ref_code = ?) OR
                    (scope='chapter' AND ref_code = ?) OR
                     scope='general')""",
            (self.version_id, item.get("code"), item.get("heading_code"),
             item.get("chapter_code")),
        )]

        # تجميع المصادر للمراجعة | gather source citations
        sources = self._collect_sources(item, duties, preferences, restrictions, legal_notes)

        return ItemIntelligence(
            item=item, chapter=chapter, heading=heading, duties=duties,
            preferences=preferences, restrictions=restrictions, agreements=agreements,
            legal_notes=legal_notes, sources=sources,
        )

    # -- أدوات داخلية | internals --------------------------------------------
    def _first(self, sql: str, params: tuple) -> dict[str, Any] | None:
        rows = self._rows(sql, params)
        return self._row_to_dict(rows[0]) if rows else None

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        if isinstance(row, dict):
            return row
        try:
            return {k: row[k] for k in row.keys()}  # sqlite3.Row
        except AttributeError:
            return dict(row)

    @staticmethod
    def _collect_sources(item, duties, preferences, restrictions, legal_notes) -> list[dict[str, Any]]:
        seen, out = set(), []
        def add(label, page, ref):
            if page is None and not ref:
                return
            key = (label, page, ref)
            if key in seen:
                return
            seen.add(key)
            out.append({"label": label, "page": page, "reference": ref})
        add("سطر التعريفة | tariff line", item.get("source_page"), item.get("source_ref"))
        for d in duties:
            add("رسم | duty", d.get("source_page"), d.get("legal_reference"))
        for p in preferences:
            add("إجراء تفضيلي | preference", p.get("source_page"), p.get("legal_base"))
        for r in restrictions:
            add("قيد | restriction", r.get("source_page"), r.get("legal_reference"))
        for n in legal_notes:
            add("ملاحظة | note", n.get("source_page"),
                n.get("legal_reference") or n.get("source_article"))
        return out
