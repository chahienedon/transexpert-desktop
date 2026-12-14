#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless first-admin creator for TRANSEXPERT web/server mode.

انشاء اول مستخدم مدير (admin) بلا واجهة سطح مكتب. ينشئ مستخدما بدور admin في
قاعدة بيانات الوكالة فيصبح بالامكان تسجيل الدخول من الواجهة.

usage:
    python deploy/create_admin.py                    # interactive
    python deploy/create_admin.py user@mail.dz        # asks password only
    python deploy/create_admin.py user@mail.dz PASS   # non-interactive
"""
from __future__ import annotations

import getpass
import os
import sqlite3
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from app.config import settings          # noqa: E402
from app import auth                     # noqa: E402
from app import declarations             # noqa: E402


def main() -> None:
    db = settings.agency_db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db))
    # full agency schema (users + clients + declarations + audit), as on first run
    auth.ensure_users_table(conn)
    declarations.ensure_tables(conn)
    count = conn.execute("SELECT COUNT(*) FROM app_user").fetchone()[0]

    print("=" * 56)
    print("  TRANSEXPERT - create admin user")
    print("=" * 56)
    print("agency database: %s" % db)

    if count:
        print("there are already %d user(s)." % count)
        try:
            ans = input("create another admin? (y/N) ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("y", "yes", "o", "oui"):
            print("skipped. no changes.")
            conn.close()
            return

    if len(sys.argv) > 1:
        email = sys.argv[1].strip()
    else:
        email = input("admin email: ").strip()
    if not email or "@" not in email:
        print("[error] invalid email.")
        sys.exit(1)

    if len(sys.argv) > 2:
        pw = sys.argv[2]
    else:
        pw = getpass.getpass("password (hidden): ")
        pw2 = getpass.getpass("confirm password: ")
        if pw != pw2:
            print("[error] passwords do not match.")
            sys.exit(1)
    if len(pw) < 8:
        print("[error] password too short - use at least 8 characters.")
        sys.exit(1)

    try:
        info = auth.create_user(conn, email, pw, role="admin", display_name=email)
    except Exception as exc:  # noqa: BLE001
        print("[error] failed: %s" % exc)
        print("        (email may already be in use.)")
        sys.exit(1)
    finally:
        conn.close()

    print("-" * 56)
    print("[OK] admin created: %s  (role: %s)" % (info["email"], info["role"]))
    print("     log in from the web UI with this email and password.")
    print("-" * 56)


if __name__ == "__main__":
    main()
