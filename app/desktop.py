"""مُشغّل سطح المكتب | desktop launcher (pywebview window + embedded uvicorn).

يستبدل `Lancer_Transit_Cadet.bat`: يرفع uvicorn على **منفذٍ حرّ** في خيطٍ خلفيّ،
ينتظر جاهزيّة `/api/info`، ثمّ يفتح نافذة pywebview تستضيف الواجهة. عند أوّل
تشغيل (لا مستخدمين بعد) يعرض شاشة إنشاء أوّل مدير (admin). الإغلاق رشيق عبر atexit.

التشغيل (تطوير) | run (dev):  python -m app.desktop
التجميع | packaging: انظر docs/INSTALLER.md (TransitCadet.spec).

ملاحظة: pywebview يُستورَد بكسل (lazy) كي تبقى أجزاء الخادم قابلة للاختبار بدونه
(يحتاج Microsoft Edge WebView2 على ويندوز). `pip install pywebview`.
"""
from __future__ import annotations

import atexit
import socket
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from app import auth, declarations
from app.config import settings


# --- إحضار الخادم | server bring-up ------------------------------------------

def free_port() -> int:
    """يطلب منفذًا حرًّا من النظام (يمنع تعارض 'العنوان مستخدَم')."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_ready(base: str, timeout: float = 30.0) -> bool:
    """يستفتي /api/info حتى الجاهزيّة | poll the health endpoint until ready."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/info", timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


class Server:
    """uvicorn في خيطٍ خلفيّ مع إغلاقٍ رشيق | embedded uvicorn in a daemon thread."""

    def __init__(self, port: int):
        cfg = uvicorn.Config("app.main:app", host="127.0.0.1", port=port,
                             log_level="warning", access_log=False)
        self.server = uvicorn.Server(cfg)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


# --- أوّل تشغيل | first-run bootstrap -----------------------------------------

def ensure_first_run() -> bool:
    """يجهّز قاعدة الوكالة (إن غابت) ويُرجع True إذا لزم إنشاء أوّل admin."""
    db = settings.agency_db_path()
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    try:
        auth.ensure_users_table(conn)
        declarations.ensure_tables(conn)
        n = conn.execute("SELECT COUNT(*) FROM app_user").fetchone()[0]
    finally:
        conn.close()
    return n == 0


def seed_tariff_if_missing() -> None:
    """يطبّق بذرة تعريفة موقّعة عند أوّل تشغيل إن غابت قاعدة التعريفة (اختياري).

    البذرة حزمة `.tcu` موقّعة محزومة في الموارد (seed/) — فحتى الإصدار الأوّل يمرّ
    بنفس التحقّق الموقَّع (Ed25519 + SHA-256). إن لم توجد بذرة، يعمل التطبيق لكن
    `/search` يُرجع 503 حتى تُحمَّل تعريفة.
    """
    tariff = settings.active_sqlite_path()
    if tariff.exists():
        return
    from app import paths
    seeds = sorted(paths.resource_dir().glob("seed/*.tcu"))
    if not seeds:
        return
    from app import update as updater
    try:
        tariff.parent.mkdir(parents=True, exist_ok=True)
        # هيّئ مخطّطًا فارغًا قبل دمج البذرة (apply_package يتوقّع وجود الجداول)
        con = sqlite3.connect(tariff)
        con.executescript(updater._schema_sql())
        con.commit()
        con.close()
        updater.apply_package(seeds[0], tariff, backup=False)
    except Exception as e:  # noqa: BLE001 - البذرة اختياريّة
        print(f"[desktop] تعذّر تطبيق بذرة التعريفة | seed apply failed: {e}")
        tariff.unlink(missing_ok=True)   # امسح الملفّ الناقص ليُعاد البذر لاحقًا


def create_first_admin(email: str, password: str) -> None:
    conn = sqlite3.connect(settings.agency_db_path())
    try:
        auth.create_user(conn, email, password, role="admin")
    finally:
        conn.close()


# --- النافذة | the desktop window --------------------------------------------

def main() -> None:
    import webview  # كسول: يحتاج pywebview + WebView2 | lazy GUI dependency

    seed_tariff_if_missing()
    needs_admin = ensure_first_run()

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    srv = Server(port)
    srv.start()
    atexit.register(srv.stop)

    if not wait_ready(base):
        webview.create_window("Transit Cadet — خطأ بدء التشغيل",
                              html="<h2 dir='rtl'>تعذّر بدء الخادم المحلّي.</h2>")
        webview.start()
        return

    if needs_admin:
        api = _AdminSetupAPI(base)
        win = webview.create_window("Transit Cadet — إعداد أوّل مدير",
                                    html=_ADMIN_SETUP_HTML, js_api=api, width=560, height=520)
        api.window = win
    else:
        webview.create_window("Transit Cadet — التعريفة الجمركية الذكية", base,
                              width=1280, height=860, min_size=(1024, 700))
    webview.start()   # يحجب حتى يُغلق المستخدم النافذة → atexit يُغلق الخادم


class _AdminSetupAPI:
    """جسر JS↔Python لشاشة إنشاء أوّل admin | first-admin setup bridge."""

    def __init__(self, base: str):
        self.base = base
        self.window = None

    def create_admin(self, email: str, password: str) -> dict:
        if not email or "@" not in email or len(password or "") < 8:
            return {"ok": False, "error": "أدخل بريدًا صالحًا وكلمة سرّ ≥ 8 محارف"}
        create_first_admin(email.strip(), password)
        if self.window:
            self.window.load_url(self.base)
        return {"ok": True}


_ADMIN_SETUP_HTML = """
<!doctype html><html dir="rtl" lang="ar"><meta charset="utf-8">
<body style="font-family:system-ui;background:#0f1419;color:#e7edf3;max-width:480px;margin:40px auto;padding:0 16px">
  <h2>👋 مرحبًا بك في Transit Cadet</h2>
  <p style="color:#93a1b0">أنشئ حساب المدير الأوّل (admin) لبدء الاستخدام:</p>
  <input id="email" type="email" placeholder="البريد الإلكتروني"
    style="width:100%;padding:10px;margin:6px 0;border-radius:8px;border:1px solid #2d3947;background:#222b35;color:#e7edf3">
  <input id="pw" type="password" placeholder="كلمة السرّ (8 محارف على الأقل)"
    style="width:100%;padding:10px;margin:6px 0;border-radius:8px;border:1px solid #2d3947;background:#222b35;color:#e7edf3">
  <button onclick="go()" style="padding:11px 22px;margin-top:12px;border:0;border-radius:8px;background:#3da9fc;color:#04121f;font-weight:700;cursor:pointer">إنشاء وبدء</button>
  <p id="err" style="color:#ef6f6f"></p>
  <script>
    async function go(){
      const r = await window.pywebview.api.create_admin(
        document.getElementById('email').value, document.getElementById('pw').value);
      if(!r.ok) document.getElementById('err').textContent = r.error;
    }
  </script>
</body></html>
"""


if __name__ == "__main__":
    main()
