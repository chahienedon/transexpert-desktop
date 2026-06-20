"""سجلّ تدقيق append-only | append-only audit trail helper.

يكتب «مَن فعل ماذا ومتى» في جدول audit_log (الموجود في المخطّط). حاسمٌ
للتتبّعية القانونية في سياق جمركي منظَّم وللامتثال (Loi 18-07). التسجيل
أفضل-جهد: لا يجوز أن يُفشل العمليةَ الأساسية إن تعذّر.
"""
from __future__ import annotations

import sys


_DDL = """CREATE TABLE IF NOT EXISTS audit_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id     INTEGER,
    action       TEXT NOT NULL,
    entity_table TEXT,
    entity_id    INTEGER,
    version_id   INTEGER,
    note         TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
)"""


def audit(conn, action: str, *, actor_id: int | None = None,
          entity_table: str | None = None, entity_id: int | None = None,
          version_id: int | None = None, note: str | None = None) -> None:
    """يُسجّل حدثًا في audit_log (best-effort؛ يُنشئ الجدول إن غاب)."""
    try:
        conn.execute(_DDL)   # يضمن وجود الجدول مهما كان ترتيب التهيئة
        conn.execute(
            "INSERT INTO audit_log (actor_id, action, entity_table, entity_id, version_id, note) "
            "VALUES (?,?,?,?,?,?)",
            (actor_id, action, entity_table, entity_id, version_id, note),
        )
        conn.commit()
    except Exception as e:  # noqa: BLE001 - التسجيل لا يكسر العملية
        print(f"[audit] تعذّر التسجيل | failed to log {action}: {e}", file=sys.stderr)
