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


def ensure_tables(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS client (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            nif        TEXT,                 -- الرقم الجبائي
            address    TEXT,
            contact    TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS declaration (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            version_id   INTEGER REFERENCES tariff_version(id),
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
            tariff_item_id INTEGER,
            code           TEXT,
            description    TEXT,
            quantity       REAL,
            unit           TEXT,
            cif_value      REAL NOT NULL,
            duties_total   REAL,
            line_total     REAL,
            breakdown      TEXT          -- JSON تفصيل الرسوم
        );
        """
    )
    conn.commit()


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
                  actor_id: int | None = None) -> dict:
    ensure_tables(conn)
    cid = conn.execute(
        "INSERT INTO client (name, nif, address, contact) VALUES (?,?,?,?)",
        (name, nif, address, contact),
    ).lastrowid
    conn.commit()
    audit(conn, "create_client", actor_id=actor_id, entity_table="client", entity_id=cid, note=name)
    return _row(conn, "SELECT * FROM client WHERE id=?", (cid,))


def list_clients(conn) -> list[dict]:
    ensure_tables(conn)
    return _rows(conn, "SELECT * FROM client ORDER BY id DESC")


def export_client(conn, client_id: int) -> dict | None:
    """تصدير كامل بيانات عميل وتصاريحه (حقّ الوصول/النقل) | data-subject access export."""
    ensure_tables(conn)
    client = _row(conn, "SELECT * FROM client WHERE id=?", (client_id,))
    if not client:
        return None
    decls = _rows(conn, "SELECT * FROM declaration WHERE client_id=? ORDER BY id", (client_id,))
    return {"client": client, "declarations": decls}


def anonymize_client(conn, client_id: int, actor_id: int | None = None) -> dict | None:
    """محو هوية العميل (حقّ المحو) مع إبقاء أرقام التصاريح للسجلّ الجمركي."""
    ensure_tables(conn)
    if not _row(conn, "SELECT id FROM client WHERE id=?", (client_id,)):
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
                       actor_id: int | None = None) -> dict:
    ensure_tables(conn)
    did = conn.execute(
        """INSERT INTO declaration (version_id, client_id, reference, direction, currency,
           created_by, notes) VALUES (?,?,?,?,?,?,?)""",
        (version_id, client_id, reference, direction, currency, created_by, notes),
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


def set_status(conn, declaration_id: int, status: str, actor_id: int | None = None) -> dict:
    if status not in ("draft", "submitted", "cleared"):
        raise ValueError("حالة غير صالحة | invalid status")
    conn.execute("UPDATE declaration SET status=? WHERE id=?", (status, declaration_id))
    conn.commit()
    audit(conn, "set_declaration_status", actor_id=actor_id, entity_table="declaration",
          entity_id=declaration_id, note=status)
    return get_declaration(conn, declaration_id)


def get_declaration(conn, declaration_id: int) -> dict | None:
    ensure_tables(conn)
    d = _row(conn, "SELECT * FROM declaration WHERE id=?", (declaration_id,))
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


def list_declarations(conn) -> list[dict]:
    ensure_tables(conn)
    return _rows(
        conn,
        """SELECT d.id, d.reference, d.direction, d.status, d.currency, d.total_cif,
                  d.total_duties, d.total_landed, d.created_at, c.name AS client_name
           FROM declaration d LEFT JOIN client c ON c.id=d.client_id ORDER BY d.id DESC""",
    )
