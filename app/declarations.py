"""إدارة التصاريح والعملاء | declarations & clients management.

ينقل النظام من مجرّد بحث إلى سير عمل الوكالة: عميل (مستورد/مصدّر) له تصريح
(declaration) يضمّ أسطرًا، كل سطر = سطر تعريفة + كمية + قيمة CIF. يحسب النظام
الرسوم لكل سطر عبر app.calculator ويجمّع الإجماليات. كل ذلك مرتبط بإصدار
التعريفة النشط لحظة الإنشاء (تتبّع).

الجداول تُنشأ عند الحاجة (CREATE IF NOT EXISTS) كي تعمل على القاعدة الحالية.
"""
from __future__ import annotations

import json
from typing import Any

from .audit import audit
from .calculator import compute_landed_cost


DEFAULT_AGENCY_ID = 1


def ensure_tables(conn) -> None:
    """ينشئ مخطّط قاعدة الوكالة (في القاعدة الكاتبة).

    ملاحظة الفصل: هذه الجداول تعيش في **قاعدة الوكالة** (لا قاعدة التعريفة).
    لذا `version_id`/`tariff_item_id` مراجعُ منطقيّة (بلا FK عابر للقواعد) إلى
    جداول التعريفة الموصولة للقراءة. `declaration_line` يخزّن لقطةً (code/desc/
    breakdown) فلا يحتاج مفتاحًا حيًّا إلى `tariff_item`.

    عزل الوكالات (multi-tenant): كل صفّ موسوم بـ `agency_id` — شفّافٌ في النشر
    المحلّي (وكالة افتراضية واحدة) وجاهزٌ لخدمة عدّة وكالات على قاعدة واحدة.
    """
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agency (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            nif        TEXT,
            phone      TEXT,
            email      TEXT,
            address    TEXT,
            website    TEXT,
            logo       TEXT,                 -- شعار (data URL) | logo as a data URL
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS client (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            agency_id  INTEGER NOT NULL DEFAULT 1 REFERENCES agency(id),
            name       TEXT NOT NULL,
            nif        TEXT,                 -- الرقم الجبائي
            address    TEXT,
            contact    TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS declaration (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            agency_id    INTEGER NOT NULL DEFAULT 1 REFERENCES agency(id),
            version_id   INTEGER,                            -- مرجع منطقيّ لقاعدة التعريفة
            client_id    INTEGER REFERENCES client(id),
            reference    TEXT,
            direction    TEXT NOT NULL DEFAULT 'import',     -- import|export
            currency     TEXT NOT NULL DEFAULT 'DZD',
            status       TEXT NOT NULL DEFAULT 'draft',      -- draft|submitted|cleared
            created_by   TEXT,
            total_cif    REAL NOT NULL DEFAULT 0,
            total_duties REAL NOT NULL DEFAULT 0,
            total_landed REAL NOT NULL DEFAULT 0,
            notes        TEXT,
            created_at   TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS declaration_line (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            declaration_id INTEGER NOT NULL REFERENCES declaration(id) ON DELETE CASCADE,
            tariff_item_id INTEGER,                          -- مرجع منطقيّ لقاعدة التعريفة
            code           TEXT,
            description    TEXT,
            quantity       REAL,
            unit           TEXT,
            cif_value      REAL NOT NULL,
            duties_total   REAL,
            line_total     REAL,
            breakdown      TEXT          -- JSON تفصيل الرسوم
        );
        -- سجلّ تدقيق عمليات الوكالة | agency-operations audit trail
        CREATE TABLE IF NOT EXISTS audit_log (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id     INTEGER,
            action       TEXT NOT NULL,
            entity_table TEXT,
            entity_id    INTEGER,
            version_id   INTEGER,
            note         TEXT,
            created_at   TEXT NOT NULL DEFAULT (datetime('now'))
        );
        INSERT OR IGNORE INTO agency (id, name) VALUES (1, 'الوكالة الافتراضية');
        """
    )
    # ترقية دفاعية لقاعدة وكالة قديمة بلا أعمدة الاتصال | defensive upgrade
    cols = {r[1] for r in conn.execute("PRAGMA table_info(agency)").fetchall()}
    for c in ("phone", "email", "address", "website", "logo"):
        if c not in cols:
            conn.execute(f"ALTER TABLE agency ADD COLUMN {c} TEXT")
    conn.commit()


# --- معلومات الوكالة/الاتصال | agency (contact) info -------------------------

_AGENCY_COLS = "id,name,nif,phone,email,address,website,logo"


def get_agency(conn, agency_id: int = DEFAULT_AGENCY_ID) -> dict | None:
    """معلومات الوكالة (الاسم + الاتصال + الشعار) للعرض/الطباعة."""
    ensure_tables(conn)
    return _row(conn, f"SELECT {_AGENCY_COLS} FROM agency WHERE id=?", (agency_id,))


def update_agency(conn, agency_id: int, *, name: str | None = None, nif: str | None = None,
                  phone: str | None = None, email: str | None = None,
                  address: str | None = None, website: str | None = None,
                  logo: str | None = None) -> dict | None:
    """تعديل معلومات الوكالة (للمدير). الحقول None تُترك دون تغيير. logo='' يمسح الشعار."""
    ensure_tables(conn)
    if not _row(conn, "SELECT id FROM agency WHERE id=?", (agency_id,)):
        return None
    fields = {"name": name, "nif": nif, "phone": phone, "email": email,
              "address": address, "website": website, "logo": logo}
    sets, vals = [], []
    for col, val in fields.items():
        if val is not None:
            sets.append(f"{col}=?")
            vals.append(val)
    if sets:
        if "name=?" in sets and not (name or "").strip():
            raise ValueError("اسم الوكالة لا يمكن أن يكون فارغًا | agency name required")
        conn.execute(f"UPDATE agency SET {','.join(sets)} WHERE id=?", (*vals, agency_id))
        conn.commit()
    return get_agency(conn, agency_id)


def _row(conn, sql, params=()) -> dict | None:
    cur = conn.execute(sql, params)
    cols = [c[0] for c in cur.description]
    r = cur.fetchone()
    return dict(zip(cols, r)) if r else None


def _rows(conn, sql, params=()) -> list[dict]:
    cur = conn.execute(sql, params)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def create_client(conn, name: str, nif: str = "", address: str = "", contact: str = "",
                  actor_id: int | None = None, agency_id: int = DEFAULT_AGENCY_ID) -> dict:
    ensure_tables(conn)
    cid = conn.execute(
        "INSERT INTO client (agency_id, name, nif, address, contact) VALUES (?,?,?,?,?)",
        (agency_id, name, nif, address, contact),
    ).lastrowid
    conn.commit()
    audit(conn, "create_client", actor_id=actor_id, entity_table="client", entity_id=cid, note=name)
    return _row(conn, "SELECT * FROM client WHERE id=?", (cid,))


def list_clients(conn, agency_id: int | None = None) -> list[dict]:
    """قائمة العملاء؛ مصفّاة على الوكالة إن مُرِّرت (عزل المستأجرين)."""
    ensure_tables(conn)
    if agency_id is None:
        return _rows(conn, "SELECT * FROM client ORDER BY id DESC")
    return _rows(conn, "SELECT * FROM client WHERE agency_id=? ORDER BY id DESC", (agency_id,))


def export_client(conn, client_id: int, agency_id: int | None = None) -> dict | None:
    """تصدير كامل بيانات عميل وتصاريحه (حقّ الوصول/النقل) | data-subject access export."""
    ensure_tables(conn)
    if agency_id is None:
        client = _row(conn, "SELECT * FROM client WHERE id=?", (client_id,))
    else:
        client = _row(conn, "SELECT * FROM client WHERE id=? AND agency_id=?", (client_id, agency_id))
    if not client:
        return None
    decls = _rows(conn, "SELECT * FROM declaration WHERE client_id=? ORDER BY id", (client_id,))
    return {"client": client, "declarations": decls}


def anonymize_client(conn, client_id: int, actor_id: int | None = None,
                     agency_id: int | None = None) -> dict | None:
    """محو هوية العميل (حقّ المحو) مع إبقاء أرقام التصاريح للسجلّ الجمركي."""
    ensure_tables(conn)
    scope = "" if agency_id is None else " AND agency_id=?"
    params = (client_id,) if agency_id is None else (client_id, agency_id)
    if not _row(conn, f"SELECT id FROM client WHERE id=?{scope}", params):
        return None
    conn.execute(
        "UPDATE client SET name='[محذوف]', nif=NULL, address=NULL, contact=NULL WHERE id=?",
        (client_id,),
    )
    conn.commit()
    audit(conn, "anonymize_client", actor_id=actor_id, entity_table="client", entity_id=client_id,
          note="effacement / anonymisation")
    return _row(conn, "SELECT * FROM client WHERE id=?", (client_id,))


def create_declaration(conn, version_id: int, client_id: int, reference: str = "",
                       direction: str = "import", currency: str = "DZD",
                       created_by: str | None = None, notes: str = "",
                       actor_id: int | None = None, agency_id: int = DEFAULT_AGENCY_ID) -> dict:
    ensure_tables(conn)
    did = conn.execute(
        """INSERT INTO declaration (agency_id, version_id, client_id, reference, direction,
           currency, created_by, notes) VALUES (?,?,?,?,?,?,?,?)""",
        (agency_id, version_id, client_id, reference, direction, currency, created_by, notes),
    ).lastrowid
    conn.commit()
    audit(conn, "create_declaration", actor_id=actor_id, entity_table="declaration",
          entity_id=did, version_id=version_id, note=reference or None)
    return get_declaration(conn, did)


def _item_duties(conn, item_id: int) -> tuple[list[dict], dict | None]:
    """رسوم السطر + بياناته | the item's duty rows + a snapshot."""
    item = _row(conn, "SELECT code, description_ar, description_fr, unit_qty FROM tariff_item WHERE id=?",
                (item_id,))
    duties = _rows(
        conn,
        """SELECT dr.rate_type, dr.rate_percent, dr.rate_specific, dr.per_unit, dr.assiette_base,
                  dr.cascade_order, dr.source_page, dt.code AS duty_code,
                  dt.name_ar AS duty_name_ar, dt.name_fr AS duty_name_fr
           FROM duty_rate dr JOIN duty_type dt ON dt.id = dr.duty_type_id
           WHERE dr.tariff_item_id = ? ORDER BY COALESCE(dr.cascade_order, 99)""",
        (item_id,),
    )
    return duties, item


def add_line(conn, declaration_id: int, item_id: int, cif_value: float,
             quantity: float | None = None, actor_id: int | None = None) -> dict:
    """يضيف سطرًا ويحسب رسومه تلقائيًا عبر الحاسبة | add a line, auto-compute duties."""
    ensure_tables(conn)
    duties, item = _item_duties(conn, item_id)
    if item is None:
        raise ValueError("سطر التعريفة غير موجود | tariff item not found")
    decl = _row(conn, "SELECT currency FROM declaration WHERE id=?", (declaration_id,))
    currency = decl["currency"] if decl else "DZD"
    bd = compute_landed_cost(duties, cif_value, quantity, currency)
    desc = item.get("description_ar") or item.get("description_fr")
    conn.execute(
        """INSERT INTO declaration_line (declaration_id, tariff_item_id, code, description,
           quantity, unit, cif_value, duties_total, line_total, breakdown)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (declaration_id, item_id, item.get("code"), desc, quantity, item.get("unit_qty"),
         cif_value, bd.total_duties, bd.landed_cost, json.dumps(bd.as_dict(), ensure_ascii=False)),
    )
    conn.commit()
    _recompute(conn, declaration_id)
    audit(conn, "add_declaration_line", actor_id=actor_id, entity_table="declaration",
          entity_id=declaration_id, note=f"item {item_id}")
    return get_declaration(conn, declaration_id)


def _recompute(conn, declaration_id: int) -> None:
    agg = _row(
        conn,
        """SELECT COALESCE(SUM(cif_value),0) cif, COALESCE(SUM(duties_total),0) duties,
                  COALESCE(SUM(line_total),0) landed FROM declaration_line WHERE declaration_id=?""",
        (declaration_id,),
    )
    conn.execute(
        "UPDATE declaration SET total_cif=?, total_duties=?, total_landed=? WHERE id=?",
        (agg["cif"], agg["duties"], agg["landed"], declaration_id),
    )
    conn.commit()


def get_declaration(conn, declaration_id: int, agency_id: int | None = None) -> dict | None:
    ensure_tables(conn)
    if agency_id is None:
        d = _row(conn, "SELECT * FROM declaration WHERE id=?", (declaration_id,))
    else:
        d = _row(conn, "SELECT * FROM declaration WHERE id=? AND agency_id=?",
                 (declaration_id, agency_id))
    if not d:
        return None
    d["client"] = _row(conn, "SELECT * FROM client WHERE id=?", (d["client_id"],))
    lines = _rows(conn, "SELECT * FROM declaration_line WHERE declaration_id=? ORDER BY id",
                  (declaration_id,))
    for ln in lines:
        if ln.get("breakdown"):
            try:
                ln["breakdown"] = json.loads(ln["breakdown"])
            except Exception:
                pass
    d["lines"] = lines
    return d


def list_declarations(conn, agency_id: int | None = None) -> list[dict]:
    ensure_tables(conn)
    where = "" if agency_id is None else " WHERE d.agency_id=?"
    params = () if agency_id is None else (agency_id,)
    return _rows(
        conn,
        f"""SELECT d.id, d.reference, d.direction, d.status, d.currency, d.total_cif,
                  d.total_duties, d.total_landed, d.created_at, c.name AS client_name
           FROM declaration d LEFT JOIN client c ON c.id=d.client_id{where} ORDER BY d.id DESC""",
        params,
    )


def set_status(conn, declaration_id: int, status: str, actor_id: int | None = None,
               agency_id: int | None = None) -> dict | None:
    if status not in ("draft", "submitted", "cleared"):
        raise ValueError("حالة غير صالحة | invalid status")
    if agency_id is not None and not get_declaration(conn, declaration_id, agency_id):
        return None
    conn.execute("UPDATE declaration SET status=? WHERE id=?", (status, declaration_id))
    conn.commit()
    audit(conn, "set_declaration_status", actor_id=actor_id, entity_table="declaration",
          entity_id=declaration_id, note=status)
    return get_declaration(conn, declaration_id)
