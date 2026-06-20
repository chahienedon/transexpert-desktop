"""المصادقة والأدوار | authentication & roles (lightweight, stdlib-only).

نموذج بسيط مناسب لوكالة: مستخدمون بأدوار (viewer < editor < admin) ورمز API
لكلٍّ. القراءة (بحث/بطاقة/حاسبة/سؤال) متاحة للجميع؛ الكتابة (رفع، تفعيل إصدار)
تتطلّب editor فأعلى؛ إدارة المستخدمين تتطلّب admin.

كلمات المرور بـ PBKDF2-HMAC-SHA256 (hashlib القياسي). الرمز عشوائي (secrets).
في الإنتاج: استبدل برمز JWT/جلسات على PostgreSQL — المنطق ذاته.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
from typing import Any

ROLES = {"viewer": 0, "editor": 1, "admin": 2}
_ITER = 120_000


def _hash_token(token: str) -> str:
    """بصمة الرمز المخزَّنة (لا يُخزَّن الرمز الخام أبدًا) | stored token digest."""
    return hashlib.sha256(token.encode()).hexdigest()


def ensure_users_table(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS app_user (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            email         TEXT UNIQUE NOT NULL,
            display_name  TEXT,
            role          TEXT NOT NULL DEFAULT 'viewer',
            agency_id     INTEGER NOT NULL DEFAULT 1,
            password_hash TEXT,
            api_token     TEXT UNIQUE,
            is_active     INTEGER NOT NULL DEFAULT 1,
            created_at    TEXT NOT NULL DEFAULT (datetime('now'))
        )"""
    )
    # ترقية دفاعية لقاعدة قديمة بلا عمود agency_id | defensive upgrade
    cols = {r[1] for r in conn.execute("PRAGMA table_info(app_user)").fetchall()}
    if "agency_id" not in cols:
        conn.execute("ALTER TABLE app_user ADD COLUMN agency_id INTEGER NOT NULL DEFAULT 1")
    conn.commit()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or stored.count("$") != 2:
        return False
    _, salt, h = stored.split("$")
    return secrets.compare_digest(hash_password(password, salt).split("$")[2], h)


def create_user(conn, email: str, password: str, role: str = "viewer",
                display_name: str | None = None, agency_id: int = 1) -> dict[str, Any]:
    if role not in ROLES:
        raise ValueError(f"دور غير صالح | invalid role: {role}")
    ensure_users_table(conn)
    token = secrets.token_hex(24)
    cur = conn.execute(
        """INSERT INTO app_user (email, display_name, role, agency_id, password_hash, api_token)
           VALUES (?,?,?,?,?,?)""",
        (email, display_name or email, role, agency_id, hash_password(password), _hash_token(token)),
    )
    conn.commit()
    # يُعاد الرمز الخام مرّةً واحدة فقط؛ المُخزَّن هو بصمته | raw token returned once
    return {"id": cur.lastrowid, "email": email, "role": role, "agency_id": agency_id,
            "api_token": token}


def issue_token(conn, user_id: int) -> str:
    """يصدر رمزًا خامًّا جديدًا ويخزّن بصمته (يُبطِل الرمز السابق) | rotate & return raw token."""
    token = secrets.token_hex(24)
    conn.execute("UPDATE app_user SET api_token=? WHERE id=?", (_hash_token(token), user_id))
    conn.commit()
    return token


def user_by_token(conn, token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    try:
        conn.row_factory = sqlite3.Row
    except Exception:
        pass
    row = conn.execute(
        "SELECT id,email,display_name,role,agency_id,is_active "
        "FROM app_user WHERE api_token=? AND is_active=1",
        (_hash_token(token),),
    ).fetchone()
    return dict(row) if row else None


def verify_login(conn, email: str, password: str) -> dict[str, Any] | None:
    """يتحقّق من الاعتماد فقط (الرمز يُصدره المتّصل عبر issue_token)."""
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT id,email,role,agency_id,password_hash,is_active FROM app_user WHERE email=?",
        (email,),
    ).fetchone()
    if not row or not row["is_active"] or not verify_password(password, row["password_hash"]):
        return None
    return {"id": row["id"], "email": row["email"], "role": row["role"],
            "agency_id": row["agency_id"]}


def has_role(user: dict[str, Any] | None, minimum: str) -> bool:
    return bool(user) and ROLES.get(user.get("role"), -1) >= ROLES[minimum]


# --- إدارة الحسابات (للمدير) | account management (admin) ---------------------

_USER_COLS = "id,email,display_name,role,agency_id,is_active,created_at"


def _scope(agency_id: int | None) -> tuple[str, tuple]:
    """شرط تقييد الوكالة (عزل المستأجرين) | tenant-isolation WHERE fragment."""
    return ("", ()) if agency_id is None else (" AND agency_id=?", (agency_id,))


def list_users(conn, agency_id: int | None = None) -> list[dict[str, Any]]:
    ensure_users_table(conn)
    conn.row_factory = sqlite3.Row
    sc, p = _scope(agency_id)
    return [dict(r) for r in conn.execute(
        f"SELECT {_USER_COLS} FROM app_user WHERE 1=1{sc} ORDER BY id", p).fetchall()]


def get_user(conn, user_id: int, agency_id: int | None = None) -> dict[str, Any] | None:
    conn.row_factory = sqlite3.Row
    sc, p = _scope(agency_id)
    r = conn.execute(f"SELECT {_USER_COLS} FROM app_user WHERE id=?{sc}", (user_id, *p)).fetchone()
    return dict(r) if r else None


def count_active_admins(conn, agency_id: int | None = None) -> int:
    sc, p = _scope(agency_id)
    return conn.execute(
        f"SELECT COUNT(*) FROM app_user WHERE role='admin' AND is_active=1{sc}", p).fetchone()[0]


def update_user(conn, user_id: int, *, agency_id: int | None = None, role: str | None = None,
                is_active: bool | None = None, display_name: str | None = None) -> dict[str, Any] | None:
    ensure_users_table(conn)
    if not get_user(conn, user_id, agency_id):
        return None
    sc, p = _scope(agency_id)
    if role is not None:
        if role not in ROLES:
            raise ValueError(f"دور غير صالح | invalid role: {role}")
        conn.execute(f"UPDATE app_user SET role=? WHERE id=?{sc}", (role, user_id, *p))
    if is_active is not None:
        conn.execute(f"UPDATE app_user SET is_active=? WHERE id=?{sc}", (1 if is_active else 0, user_id, *p))
    if display_name is not None:
        conn.execute(f"UPDATE app_user SET display_name=? WHERE id=?{sc}", (display_name, user_id, *p))
    conn.commit()
    return get_user(conn, user_id, agency_id)


def set_password(conn, user_id: int, password: str, agency_id: int | None = None) -> bool:
    sc, p = _scope(agency_id)
    cur = conn.execute(f"UPDATE app_user SET password_hash=? WHERE id=?{sc}",
                       (hash_password(password), user_id, *p))
    conn.commit()
    return cur.rowcount > 0


def delete_user(conn, user_id: int, agency_id: int | None = None,
                protect_last_admin: bool = False) -> bool:
    """يحذف مستخدمًا (مقيَّدًا بالوكالة). مع protect_last_admin يرفض حذف آخر مدير
    نشط **ذرّيًّا** (شرط داخل جملة DELETE واحدة لتفادي سباق TOCTOU)."""
    sc, p = _scope(agency_id)
    if protect_last_admin:
        cur = conn.execute(
            f"""DELETE FROM app_user WHERE id=?{sc}
                AND (role!='admin' OR is_active=0
                     OR (SELECT COUNT(*) FROM app_user
                         WHERE role='admin' AND is_active=1{sc}) > 1)""",
            (user_id, *p, *p),
        )
    else:
        cur = conn.execute(f"DELETE FROM app_user WHERE id=?{sc}", (user_id, *p))
    conn.commit()
    return cur.rowcount > 0


if __name__ == "__main__":  # إنشاء مستخدم من سطر الأوامر | create a user
    import argparse
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.config import settings
    from app.console import enable_utf8

    enable_utf8()
    ap = argparse.ArgumentParser(description="إنشاء مستخدم في قاعدة بيانات الوكالة")
    ap.add_argument("email")
    ap.add_argument("password")
    ap.add_argument("--role", default="viewer", choices=list(ROLES))
    ap.add_argument("--agency-id", type=int, default=1, help="معرّف الوكالة (افتراضي 1)")
    # المستخدمون يُخزَّنون في قاعدة الوكالة (الكاتبة)، لا قاعدة التعريفة
    ap.add_argument("--db", default=str(settings.agency_db_path()))
    args = ap.parse_args()
    conn = sqlite3.connect(args.db)
    u = create_user(conn, args.email, args.password, args.role, agency_id=args.agency_id)
    print(f"✅ مستخدم | user {u['email']} ({u['role']}, وكالة {u['agency_id']})")
    print(f"   رمز API | X-API-Key: {u['api_token']}")
    conn.close()
