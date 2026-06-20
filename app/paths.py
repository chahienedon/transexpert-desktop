"""مسارات التطبيق | program vs writable user-data paths (frozen-aware).

يفصل بين:
- **مجلّد البرنامج** (program dir): للقراءة فقط بعد التثبيت (Program Files) — يحوي
  قاعدة التعريفة المرجعية والمفتاح العامّ والأصول الثابتة.
- **مجلّد بيانات المستخدم** (user data): قابل للكتابة — يحوي قاعدة بيانات الوكالة
  (عملاء/تصاريح/مستخدمون) و.env والنسخ الاحتياطية.

يعمل في وضعين: التطوير (من جذر المستودع) والمُجمَّع (PyInstaller، عبر sys.frozen).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "TransitCadet"


def is_frozen() -> bool:
    """هل نعمل من حزمة PyInstaller؟ | running from a frozen bundle?"""
    return bool(getattr(sys, "frozen", False))


def program_dir() -> Path:
    """مجلّد البرنامج (للقراءة بعد التثبيت) | install/program directory."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent  # جذر المستودع في التطوير


def resource_dir() -> Path:
    """مجلّد الموارد المحزومة | bundled resources (_MEIPASS when frozen, else program dir)."""
    return Path(getattr(sys, "_MEIPASS", program_dir()))


def user_data_dir() -> Path:
    """مجلّد بيانات المستخدم القابل للكتابة | writable per-user data directory."""
    base = (os.getenv("LOCALAPPDATA") or os.getenv("XDG_DATA_HOME")
            or os.path.expanduser("~/.local/share"))
    return Path(base) / APP_NAME


def writable_data_dir() -> Path:
    """مجلّد البيانات القابل للكتابة الفعّال (يُنشأ عند الحاجة).

    المُجمَّع → %LOCALAPPDATA%\\TransitCadet\\data ؛ التطوير → جذر المستودع.
    """
    d = (user_data_dir() / "data") if is_frozen() else program_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d
