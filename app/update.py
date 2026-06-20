"""سلسلة تحديث التعريفة | tariff update supply-chain (build · verify · apply).

الفكرة الجوهرية: لا نستبدل ملفّ قاعدة البيانات (فيه بيانات العملاء PII)، بل
نستفيد من **العمود الفقري للإصدارات** (tariff_version): حزمة تحديث `.tcu`
تحمل *إصدار تعريفة واحدًا فقط* (كلّ الصفوف الموسومة بـ version_id). عند
التطبيق نستوردها إلى نفس القاعدة الحيّة تحت version_id جديد — مع إعادة ربط كلّ
المفاتيح الأجنبية — ثمّ نفعّلها ذرّيًّا. جداول `client/declaration/app_user`
(بلا version_id) لا تُمسّ إطلاقًا.

الحزمة `.tcu` = أرشيف ZIP يحوي:
  - manifest.json   : بيانات الإصدار + بصمة الحمولة (sha256) + أدنى نسخة تطبيق
  - manifest.sig    : توقيع Ed25519 على بايتات manifest.json (اختياري لكن موصى به)
  - edition.sqlite3 : قاعدة محمولة فيها صفوف الإصدار + الجداول المرجعية المشتركة

التحقّق متسلسل الثقة: التوقيع يغطّي البيان، والبيان يحمل بصمة الحمولة.

استخدام (الناشر):  python -m app.update build  --src tariff_dz_2024.sqlite3 --code DZ-2025 --private keys/vendor_private.pem
استخدام (الزبون):  python -m app.update apply  transit-cadet-update-DZ-2025.tcu --db tariff_dz_2024.sqlite3
                   python -m app.update verify <pkg.tcu>
                   python -m app.update status --db <db>
                   python -m app.update rollback DZ-2024 --db <db>
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import _signing
from .config import ROOT, settings

FORMAT_VERSION = 1


class UpdateError(RuntimeError):
    """خطأٌ في بناء/تطبيق التحديث | update build/apply failure."""


# ترتيب نسخ الجداول الموسومة بإصدار (الآباء قبل الأبناء) + الجداول المشتركة.
# عند التصدير: تُنسخ حرفيًّا (بنفس المعرّفات). عند التطبيق: تُعاد ربط المفاتيح.
# EXPORT: (table, where_clause_on_source)
_EXPORT_STEPS: list[tuple[str, str]] = [
    ("tariff_version", "code = :code"),
    ("duty_type", "1=1"),
    ("geographical_area", "1=1"),
    ("trade_agreement", "1=1"),
    ("source_document", "version_id = :vid"),
    ("hs_chapter", "version_id = :vid"),
    ("hs_heading", "version_id = :vid"),
    ("tariff_item", "version_id = :vid"),
    ("product_alias", "version_id = :vid"),
    ("duty_rate", "version_id = :vid"),
    ("preference_measure", "version_id = :vid"),
    ("measure_condition",
     "preference_measure_id IN (SELECT id FROM src.preference_measure WHERE version_id = :vid)"),
    ("restriction", "version_id = :vid"),
    ("legal_note", "version_id = :vid"),
    ("rag_chunk", "version_id = :vid"),
]

# APPLY: (table, {fk_column: source_table_for_id}, shared_unique_column_or_None)
_APPLY_PLAN: list[tuple[str, dict[str, str], str | None]] = [
    ("duty_type", {}, "code"),
    ("geographical_area", {}, "code"),
    ("trade_agreement", {}, "code"),
    ("source_document", {"version_id": "tariff_version"}, None),
    ("hs_chapter", {"version_id": "tariff_version"}, None),
    ("hs_heading", {"version_id": "tariff_version", "chapter_id": "hs_chapter"}, None),
    ("tariff_item", {"version_id": "tariff_version", "heading_id": "hs_heading"}, None),
    ("product_alias", {"version_id": "tariff_version", "tariff_item_id": "tariff_item"}, None),
    ("duty_rate",
     {"version_id": "tariff_version", "tariff_item_id": "tariff_item", "duty_type_id": "duty_type"}, None),
    ("preference_measure",
     {"version_id": "tariff_version", "tariff_item_id": "tariff_item",
      "origin_area_id": "geographical_area", "agreement_id": "trade_agreement"}, None),
    ("measure_condition", {"preference_measure_id": "preference_measure"}, None),
    ("restriction", {"version_id": "tariff_version", "tariff_item_id": "tariff_item"}, None),
    ("legal_note", {"version_id": "tariff_version"}, None),
    ("rag_chunk",
     {"version_id": "tariff_version", "document_id": "source_document", "tariff_item_id": "tariff_item"}, None),
]


# --- أدوات مساعدة | helpers ----------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _vtuple(v: str) -> tuple[int, ...]:
    parts = []
    for p in str(v or "0").split("."):
        digits = "".join(c for c in p if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def _schema_sql() -> str:
    from . import paths
    for base in (paths.resource_dir(), ROOT):   # المُجمَّد أولًا ثمّ التطوير
        p = base / "db" / "schema_sqlite.sql"
        if p.exists():
            return p.read_text(encoding="utf-8")
    return (ROOT / "db" / "schema_sqlite.sql").read_text(encoding="utf-8")


def _load_public_key() -> bytes | None:
    p = Path(settings.VENDOR_PUBLIC_KEY)
    return p.read_bytes() if p.exists() else None


def _insert(con: sqlite3.Connection, table: str, d: dict[str, Any]) -> int:
    cols = list(d.keys())
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    return con.execute(sql, [d[c] for c in cols]).lastrowid


# --- بناء الحزمة (الناشر) | build a package (publisher) ------------------------

def export_edition(src_db, version_code: str, out_dir,
                   private_pem: bytes | None = None,
                   app_min_version: str | None = None) -> dict[str, Any]:
    """يبني حزمة `.tcu` موقّعة لإصدارٍ واحد من قاعدة مصدر."""
    src_db = Path(src_db)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not src_db.exists():
        raise UpdateError(f"قاعدة المصدر غير موجودة | source DB not found: {src_db}")

    tmp_payload = out_dir / f"_edition_{version_code}.sqlite3"
    if tmp_payload.exists():
        tmp_payload.unlink()

    con = sqlite3.connect(tmp_payload)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(_schema_sql())
        con.execute("PRAGMA foreign_keys=OFF")
        con.execute("ATTACH DATABASE ? AS src", (str(src_db),))
        vrow = con.execute(
            "SELECT * FROM src.tariff_version WHERE code = :code", {"code": version_code}
        ).fetchone()
        if not vrow:
            raise UpdateError(f"الإصدار غير موجود في المصدر | version not found: {version_code}")
        params = {"code": version_code, "vid": vrow["id"]}
        counts: dict[str, int] = {}
        for table, where in _EXPORT_STEPS:
            cur = con.execute(
                f"INSERT INTO main.{table} SELECT * FROM src.{table} WHERE {where}", params
            )
            counts[table] = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        con.commit()
        fk_problems = [dict(r) for r in con.execute("PRAGMA foreign_key_check").fetchall()]
        con.execute("DETACH DATABASE src")
    finally:
        con.close()
    if fk_problems:
        tmp_payload.unlink(missing_ok=True)
        raise UpdateError(f"تكامل مرجعي في الحمولة | FK problems in payload: {fk_problems[:3]}")

    payload_sha = _signing.sha256_file(tmp_payload)
    manifest = {
        "format_version": FORMAT_VERSION,
        "product": "Transit Cadet",
        "kind": "tariff_edition",
        "version_code": vrow["code"],
        "country": vrow["country"],
        "edition_year": vrow["edition_year"],
        "title": vrow["title"],
        "effective_from": vrow["effective_from"],
        "app_min_version": app_min_version or "0.0.0",
        "payload": "edition.sqlite3",
        "payload_sha256": payload_sha,
        "items": counts.get("tariff_item", 0),
        "created_at": _now_iso(),
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    sig = _signing.sign_bytes(private_pem, manifest_bytes) if private_pem else None

    tcu = out_dir / f"transit-cadet-update-{version_code}.tcu"
    with zipfile.ZipFile(tcu, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", manifest_bytes)
        if sig:
            z.writestr("manifest.sig", sig)
        z.write(tmp_payload, "edition.sqlite3")
    tmp_payload.unlink(missing_ok=True)

    return {"package": str(tcu), "manifest": manifest, "counts": counts, "signed": bool(sig)}


# --- التحقّق | verification ----------------------------------------------------

def read_manifest(tcu_path) -> dict[str, Any]:
    with zipfile.ZipFile(tcu_path) as z:
        return json.loads(z.read("manifest.json"))


def verify_package(tcu_path, public_pem: bytes | None = None) -> tuple[bool, dict[str, Any] | None, list[str]]:
    """يتحقّق من سلامة الحزمة وأصالتها. يُرجع (ok، manifest، مشاكل/تحذيرات)."""
    problems: list[str] = []
    with zipfile.ZipFile(tcu_path) as z:
        names = set(z.namelist())
        if "manifest.json" not in names or "edition.sqlite3" not in names:
            return False, None, ["حزمة ناقصة (manifest/edition مفقود) | incomplete package"]
        manifest_bytes = z.read("manifest.json")
        manifest = json.loads(manifest_bytes)
        sig = z.read("manifest.sig").decode("ascii") if "manifest.sig" in names else None
        with z.open("edition.sqlite3") as f:
            payload_sha = _signing.sha256_stream(f)

    sha_ok = payload_sha == manifest.get("payload_sha256")
    if not sha_ok:
        problems.append("بصمة الحمولة (SHA-256) لا تطابق — الحزمة تالفة أو مُعدَّلة")

    sig_required = bool(sig and public_pem)
    sig_ok = _signing.verify_bytes(public_pem, manifest_bytes, sig) if sig_required else False
    if sig_required and not sig_ok:
        problems.append("التوقيع الرقمي غير صالح — الحزمة غير موثوقة")
    elif not sig:
        problems.append("⚠ الحزمة غير موقّعة (تحقّق بالبصمة فقط، بلا ضمان أصالة)")
    elif not public_pem:
        problems.append("⚠ لا مفتاح عامّ متاح للتحقّق من التوقيع")

    amv = manifest.get("app_min_version", "0.0.0")
    appver_ok = _vtuple(settings.APP_VERSION) >= _vtuple(amv)
    if not appver_ok:
        problems.append(f"يتطلّب إصدار تطبيق ≥ {amv} (الحالي {settings.APP_VERSION})")

    ok = sha_ok and appver_ok and (sig_ok if sig_required else True)
    return ok, manifest, problems


# --- النسخ الاحتياطي | backup --------------------------------------------------

def backup_db(db_path) -> str:
    """نسخة احتياطية حيّة قبل التطبيق (sqlite online backup)."""
    db_path = Path(db_path)
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    bkp = db_path.with_name(f"{db_path.stem}.backup-{ts}{db_path.suffix}")
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(bkp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return str(bkp)


# --- الدمج (إعادة ربط المفاتيح) | merge with FK remap -------------------------

def _copy_table(ed: sqlite3.Connection, dst: sqlite3.Connection, table: str,
                fks: dict[str, str], shared: str | None, idmaps: dict[str, dict[int, int]]) -> int:
    cur = ed.execute(f"SELECT * FROM {table}")
    cols = [c[0] for c in cur.description]
    m = idmaps.setdefault(table, {})
    n = 0
    for row in cur.fetchall():
        d = {c: row[c] for c in cols}
        old_id = d.pop("id")
        if shared is not None:  # جدول مرجعيّ مشترك: طابق بالعمود الفريد أو أدرج
            key = d.get(shared)
            ex = dst.execute(
                f"SELECT id FROM {table} WHERE {shared} IS ?", (key,)
            ).fetchone() if key is not None else None
            if ex:
                m[old_id] = ex[0]
                n += 1
                continue
        if table == "tariff_item":
            d["parent_id"] = None  # يُعاد ربطه في مرور ثانٍ
        for col, ref in fks.items():
            v = d.get(col)
            if v is not None:
                nv = idmaps.get(ref, {}).get(v)
                if nv is None:
                    raise UpdateError(f"{table}.{col}: مرجع مفقود {v} في خريطة {ref}")
                d[col] = nv
        m[old_id] = _insert(dst, table, d)
        n += 1
    return n


def _merge_edition(ed: sqlite3.Connection, dst: sqlite3.Connection) -> dict[str, Any]:
    idmaps: dict[str, dict[int, int]] = {}
    ev = ed.execute("SELECT * FROM tariff_version").fetchone()
    code = ev["code"]
    if dst.execute("SELECT 1 FROM tariff_version WHERE code = ?", (code,)).fetchone():
        return {"status": "already_installed", "version_code": code, "new_version_id": None, "counts": {}}

    d = {k: ev[k] for k in ev.keys()}
    old_vid = d.pop("id")
    d["status"] = "draft"
    d["activated_at"] = None
    d["effective_to"] = None
    new_vid = _insert(dst, "tariff_version", d)
    idmaps["tariff_version"] = {old_vid: new_vid}

    counts = {"tariff_version": 1}
    for table, fks, shared in _APPLY_PLAN:
        counts[table] = _copy_table(ed, dst, table, fks, shared, idmaps)

    linked = 0
    for r in ed.execute("SELECT id, parent_id FROM tariff_item WHERE parent_id IS NOT NULL"):
        nid = idmaps["tariff_item"].get(r["id"])
        npar = idmaps["tariff_item"].get(r["parent_id"])
        if nid and npar:
            dst.execute("UPDATE tariff_item SET parent_id = ? WHERE id = ?", (npar, nid))
            linked += 1

    return {"status": "installed", "version_code": code, "new_version_id": new_vid,
            "counts": counts, "parents_linked": linked}


def _activate(dst: sqlite3.Connection, new_vid: int) -> None:
    """تفعيل ذرّي ضمن المعاملة الجارية (لا يفتح معاملةً خاصّةً به)."""
    dst.execute("UPDATE tariff_version SET status='archived', effective_to=date('now') WHERE status='active'")
    dst.execute("UPDATE tariff_version SET status='active', activated_at=datetime('now') WHERE id=?", (new_vid,))


# --- التطبيق | apply ----------------------------------------------------------

def apply_package(tcu_path, db_path, public_pem: bytes | None = None,
                  license_dict: dict[str, Any] | None = None,
                  activate: bool = True, backup: bool = True,
                  allow_unsigned: bool = False, actor_id: int | None = None) -> dict[str, Any]:
    """يتحقّق من حزمة ويطبّقها على القاعدة الحيّة بأمان (معاملة + تحقّق مرجعي)."""
    tcu_path = Path(tcu_path)
    db_path = Path(db_path)
    if public_pem is None:
        public_pem = _load_public_key()

    ok, manifest, problems = verify_package(tcu_path, public_pem)
    hard = [p for p in problems if not p.startswith("⚠")]
    if not ok or hard:
        if not (allow_unsigned and not [p for p in hard if "بصمة" not in p]):
            raise UpdateError("فشل التحقّق من الحزمة | verification failed: " + " ؛ ".join(problems))

    if license_dict is not None:
        allowed, reason = _licensing_gate(license_dict, manifest)
        if not allowed:
            raise UpdateError("الترخيص لا يسمح بهذا التحديث | license denied: " + reason)

    bkp = backup_db(db_path) if backup else None

    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(tcu_path) as z:
            z.extract("edition.sqlite3", td)
        ed_path = Path(td) / "edition.sqlite3"
        ed = sqlite3.connect(ed_path)
        ed.row_factory = sqlite3.Row
        dst = sqlite3.connect(db_path)
        dst.row_factory = sqlite3.Row
        try:
            dst.execute("PRAGMA foreign_keys=OFF")
            dst.execute("BEGIN")
            summary = _merge_edition(ed, dst)
            if summary["status"] == "already_installed":
                dst.execute("ROLLBACK")
                return {**summary, "backup": bkp, "manifest": manifest}
            bad = dst.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise UpdateError(f"تكامل مرجعي بعد الدمج | post-merge FK problems: {len(bad)}")
            if activate:
                _activate(dst, summary["new_version_id"])
            dst.execute(
                "INSERT INTO audit_log (actor_id, action, entity_table, entity_id, version_id, note) "
                "VALUES (?, 'apply_update', 'tariff_version', ?, ?, ?)",
                (actor_id, summary["new_version_id"], summary["new_version_id"],
                 f"applied {summary['version_code']} from {tcu_path.name}"),
            )
            dst.execute("COMMIT")
        except Exception:
            dst.execute("ROLLBACK")
            raise
        finally:
            ed.close()
            dst.close()

    return {**summary, "backup": bkp, "manifest": manifest, "activated": activate}


def _licensing_gate(license_dict, manifest):
    from . import licensing  # استيراد كسول لتفادي دورة | lazy to avoid cycle
    return licensing.subscription_allows_edition(license_dict, manifest)


# --- القناة وحالة القاعدة | channel & local status ----------------------------

def _load_json(source: str) -> dict[str, Any]:
    if str(source).startswith(("http://", "https://")):
        import httpx
        return httpx.get(source, timeout=settings.LLM_TIMEOUT).raise_for_status().json()
    return json.loads(Path(source).read_text(encoding="utf-8"))


def local_status(db_path) -> dict[str, Any]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute(
            "SELECT code, country, edition_year, status, effective_from, activated_at "
            "FROM tariff_version ORDER BY id DESC"
        ).fetchall()]
    finally:
        con.close()
    active = next((r for r in rows if r["status"] == "active"), None)
    return {"app_version": settings.APP_VERSION, "active": active, "editions": rows}


def check_channel(channel: str, db_path) -> dict[str, Any]:
    """يقارن أحدث إصدار في القناة بالإصدار النشط محليًّا."""
    st = local_status(db_path)
    active = st["active"] or {}
    data = _load_json(channel)
    latest = data.get("latest") or data
    update_available = bool(latest.get("version_code")) and latest.get("version_code") != active.get("code")
    return {
        "current": active.get("code"),
        "latest": latest.get("version_code"),
        "update_available": update_available,
        "download_url": latest.get("download_url"),
        "published_at": latest.get("published_at"),
        "channel": channel,
    }


def rollback(db_path, version_code: str, actor_id: int | None = None) -> dict[str, Any]:
    """يعيد تفعيل إصدارٍ سابقٍ موجود (تراجع آمن)."""
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        row = con.execute("SELECT id FROM tariff_version WHERE code = ?", (version_code,)).fetchone()
        if not row:
            raise UpdateError(f"الإصدار غير موجود محليًّا | edition not installed: {version_code}")
        with con:
            _activate(con, row["id"])
            con.execute(
                "INSERT INTO audit_log (actor_id, action, entity_table, entity_id, version_id, note) "
                "VALUES (?, 'rollback', 'tariff_version', ?, ?, 'rollback activate')",
                (actor_id, row["id"], row["id"]),
            )
    finally:
        con.close()
    return {"rolled_back_to": version_code}


# --- واجهة سطر الأوامر | CLI --------------------------------------------------

def main(argv=None) -> None:
    import argparse

    from .console import enable_utf8
    enable_utf8()

    ap = argparse.ArgumentParser(description="سلسلة تحديث التعريفة | Transit Cadet update pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="بناء حزمة تحديث موقّعة (للناشر)")
    b.add_argument("--src", required=True, help="قاعدة المصدر (sqlite)")
    b.add_argument("--code", required=True, help="رمز الإصدار، مثل DZ-2025")
    b.add_argument("--out", default="dist", help="مجلّد الإخراج")
    b.add_argument("--private", default="keys/vendor_private.pem", help="المفتاح الخاصّ للتوقيع")
    b.add_argument("--app-min", default="0.0.0", help="أدنى نسخة تطبيق مطلوبة")

    v = sub.add_parser("verify", help="التحقّق من حزمة")
    v.add_argument("package")

    a = sub.add_parser("apply", help="تطبيق حزمة على القاعدة الحيّة (للزبون)")
    a.add_argument("package")
    a.add_argument("--db", default=str(settings.active_sqlite_path()))
    a.add_argument("--license", default=str(settings.LICENSE_FILE))
    a.add_argument("--no-backup", action="store_true")
    a.add_argument("--no-activate", action="store_true")
    a.add_argument("--allow-unsigned", action="store_true", help="اسمح بحزمة غير موقّعة (غير موصى به)")

    s = sub.add_parser("status", help="حالة الإصدارات محليًّا")
    s.add_argument("--db", default=str(settings.active_sqlite_path()))
    s.add_argument("--channel", default=settings.UPDATE_CHANNEL or "", help="رابط/مسار latest.json للمقارنة")

    r = sub.add_parser("rollback", help="إعادة تفعيل إصدار سابق")
    r.add_argument("version_code")
    r.add_argument("--db", default=str(settings.active_sqlite_path()))

    args = ap.parse_args(argv)

    if args.cmd == "build":
        priv = Path(args.private)
        if not priv.exists():
            raise SystemExit(f"❌ المفتاح الخاصّ غير موجود: {priv}\n   ولّده بـ: python -m scripts.gen_keys")
        res = export_edition(args.src, args.code, args.out,
                             private_pem=priv.read_bytes(), app_min_version=args.app_min)
        print(f"✅ حزمة | package: {res['package']}")
        print(f"   موقّعة | signed: {res['signed']}   ·   أصناف | items: {res['counts'].get('tariff_item', 0)}")

    elif args.cmd == "verify":
        ok, manifest, problems = verify_package(args.package, _load_public_key())
        print(("✅ موثوقة | trusted" if ok else "❌ مرفوضة | rejected"))
        if manifest:
            print(f"   الإصدار | edition: {manifest.get('version_code')}  ·  {manifest.get('items')} صنفًا")
        for p in problems:
            print("   -", p)
        raise SystemExit(0 if ok else 2)

    elif args.cmd == "apply":
        lic = None
        lic_path = Path(args.license)
        if lic_path.exists():
            lic, lp = licensing_load(lic_path)
            for p in lp:
                print("ℹ️ ", p)
        res = apply_package(args.package, args.db, license_dict=lic,
                            backup=not args.no_backup, activate=not args.no_activate,
                            allow_unsigned=args.allow_unsigned)
        if res["status"] == "already_installed":
            print(f"ℹ️  الإصدار {res['version_code']} مُثبَّت مسبقًا | already installed.")
        else:
            print(f"✅ طُبّق الإصدار {res['version_code']} | applied "
                  f"({res['counts'].get('tariff_item', 0)} صنفًا)"
                  + (" وفُعّل | activated" if res.get('activated') else ""))
        if res.get("backup"):
            print(f"   نسخة احتياطية | backup: {res['backup']}")

    elif args.cmd == "status":
        st = local_status(args.db)
        act = st["active"]
        print(f"نسخة التطبيق | app: {st['app_version']}")
        print(f"الإصدار النشط | active edition: {act['code'] if act else '—'}"
              + (f"  ({act['edition_year']})" if act and act.get('edition_year') else ""))
        print(f"إصدارات محليّة | local editions: {len(st['editions'])}")
        if args.channel:
            try:
                ch = check_channel(args.channel, args.db)
                if ch["update_available"]:
                    print(f"🔔 تحديث متاح | update available: {ch['latest']}  ←  {ch.get('download_url') or ''}")
                else:
                    print("✅ محدّث | up to date")
            except Exception as e:  # noqa: BLE001
                print(f"⚠ تعذّر فحص القناة | channel check failed: {e}")

    elif args.cmd == "rollback":
        res = rollback(args.db, args.version_code)
        print(f"✅ أُعيد التفعيل إلى | rolled back to: {res['rolled_back_to']}")


def licensing_load(path):
    from . import licensing
    return licensing.load_license(path, _load_public_key())


if __name__ == "__main__":
    main()
