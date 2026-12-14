#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TRANSEXPERT Cloud — خادم SaaS حقيقي | real multi-tenant SaaS backend.

مكدّس: FastAPI + SQLite (بلا أي بنية تحتية). كل شيء عدا FastAPI/uvicorn من المكتبة
القياسية (مصادقة، رموز موقّعة، تجزئة كلمة المرور). حقيقي: قاعدة بيانات دائمة،
تعدّد مستأجرين معزول على الخادم، بوابات خطط (Freemium)، وAPI كامل.

التشغيل:
    pip install -r requirements.txt
    python server.py            # ثم افتح http://127.0.0.1:8000
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "transexpert_saas.sqlite3"
INDEX = BASE / "index.html"

# ---- سرّ التوقيع (يُولَّد ويُحفظ مرّة) | signing secret (generated & persisted) ----
_SECRET_FILE = BASE / ".secret"
if _SECRET_FILE.exists():
    SECRET = _SECRET_FILE.read_bytes()
else:
    SECRET = secrets.token_bytes(32)
    try:
        _SECRET_FILE.write_bytes(SECRET)
    except Exception:
        pass

FREE_SEARCH_LIMIT = 8
TRIAL_DAYS = 14
TOKEN_TTL = 60 * 60 * 24 * 30  # 30 يومًا

# =========================== التعريفة التجريبية | seed tariff ===========================
# لاستبدالها بالتعريفة الكاملة (15 ألف بند): حمّل صفوفك في جدول tariff_item بنفس البنية،
# حيث dossier عمود JSON يحوي duties/prefs/restr/notes. (انظر README.)
SEED_ITEMS = [
    {"code": "1509.10.10.00", "key": "5", "ar": "زيت زيتون بكر ممتاز", "fr": "Huile d'olive vierge extra",
     "chapter": "15 — دهون وزيوت", "heading": "15.09 — زيت الزيتون", "unit": "لتر/كغ",
     "kw": ["زيت", "زيتون", "huile", "olive"],
     "dossier": {"duties": [{"n": "DD — الحق الجمركي", "rate": 30, "base": "القيمة CIF", "src": "ص.312"},
                            {"n": "TVA", "rate": 9, "base": "CIF + DD", "src": "ص.313"}],
                 "prefs": [{"area": "الاتحاد الأوروبي (EU)", "pref": "0%", "proof": "EUR.1", "src": "ص.940"},
                           {"area": "تونس (تفضيلية)", "pref": "معفى", "proof": "COO", "src": "ص.951"}],
                 "restr": [{"t": "صحّي/نباتي", "d": "شهادة مطابقة صحّية عند الاستيراد.", "src": "ص.410"}],
                 "notes": [{"t": "ملاحظة الفصل 15", "d": "لا يشمل الزيوت المهدرجة (البند 15.16)."}]}},
    {"code": "8517.13.00.00", "key": "8", "ar": "هاتف ذكي", "fr": "Smartphone",
     "chapter": "85 — أجهزة كهربائية", "heading": "85.17 — أجهزة الهاتف", "unit": "وحدة",
     "kw": ["هاتف", "ذكي", "smartphone", "phone", "آيفون", "8517"],
     "dossier": {"duties": [{"n": "DD — الحق الجمركي", "rate": 5, "base": "القيمة CIF", "src": "ص.712"},
                            {"n": "TIC — رسم داخلي", "rate": 30, "base": "CIF + DD", "src": "ص.712"},
                            {"n": "TVA", "rate": 19, "base": "CIF + DD + TIC", "src": "ص.713"}],
                 "prefs": [{"area": "الاتحاد الأوروبي (EU)", "pref": "لا إجراء", "proof": "—", "src": "ص.940"}],
                 "restr": [{"t": "فنّي/مطابقة", "d": "شهادة مطابقة تقنية (ARPCE) قبل التسويق.", "src": "ص.588"}],
                 "notes": [{"t": "قاعدة 3ب", "d": "يُصنّف الجهاز متعدّد الوظائف حسب وظيفته الرئيسية."}]}},
    {"code": "8703.23.00.00", "key": "1", "ar": "سيارة سياحية (1500–3000 سم³)", "fr": "Voiture de tourisme",
     "chapter": "87 — مركبات", "heading": "87.03 — سيارات ركوب", "unit": "وحدة",
     "kw": ["سيارة", "voiture", "car", "8703"],
     "dossier": {"duties": [{"n": "DD — الحق الجمركي", "rate": 15, "base": "القيمة CIF", "src": "ص.812"},
                            {"n": "TIC", "rate": 40, "base": "CIF + DD", "src": "ص.812"},
                            {"n": "TVA", "rate": 19, "base": "CIF + DD + TIC", "src": "ص.813"}],
                 "prefs": [{"area": "الاتحاد الأوروبي (EU)", "pref": "مُستثنى (قائمة سلبية)", "proof": "—", "src": "ص.942"}],
                 "restr": [{"t": "ترخيص", "d": "رخصة استيراد + مطابقة معايير التلوّث.", "src": "ص.905"}],
                 "notes": [{"t": "تنبيه", "d": "«مُستثنى» ≠ «0%» ≠ «لا إجراء» — تُطبَّق المعاملة العامّة."}]}},
    {"code": "1001.19.00.00", "key": "3", "ar": "قمح صلب", "fr": "Blé dur",
     "chapter": "10 — حبوب", "heading": "10.01 — قمح", "unit": "طن",
     "kw": ["قمح", "صلب", "blé", "ble", "wheat", "1001"],
     "dossier": {"duties": [{"n": "DD — الحق الجمركي", "rate": 5, "base": "القيمة CIF", "src": "ص.212"},
                            {"n": "TVA", "rate": 9, "base": "CIF + DD", "src": "ص.213"}],
                 "prefs": [{"area": "المنطقة العربية (GAFTA)", "pref": "0%", "proof": "GAFTA_COO", "src": "ص.945"}],
                 "restr": [{"t": "صحّي نباتي", "d": "شهادة صحّة نباتية عند الحدود.", "src": "ص.408"}],
                 "notes": [{"t": "ملاحظة", "d": "القمح الصلب (durum) يُميّز عن الليّن في البند."}]}},
    {"code": "3004.90.00.00", "key": "7", "ar": "أدوية للبيع بالتجزئة", "fr": "Médicaments",
     "chapter": "30 — منتجات صيدلانية", "heading": "30.04 — أدوية", "unit": "وحدة",
     "kw": ["دواء", "أدوية", "medicament", "3004"],
     "dossier": {"duties": [{"n": "DD — الحق الجمركي", "rate": 5, "base": "القيمة CIF", "src": "ص.512"},
                            {"n": "TVA", "rate": 0, "base": "معفى", "src": "ص.513"}],
                 "prefs": [{"area": "الاتحاد الأوروبي (EU)", "pref": "0%", "proof": "EUR.1", "src": "ص.941"}],
                 "restr": [{"t": "صحّي/تسجيل", "d": "تسجيل مسبق لدى وكالة الأدوية + رقابة.", "src": "ص.520"}],
                 "notes": [{"t": "ملاحظة", "d": "يُشترط أن تكون مجزّأة للبيع بالتجزئة."}]}},
]


# =========================== قاعدة البيانات | database ===========================
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def init_db() -> None:
    conn = db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tenant(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'trial', trial_ends REAL, created_at REAL);
        CREATE TABLE IF NOT EXISTS app_user(
            id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL,
            email TEXT UNIQUE NOT NULL, name TEXT, role TEXT NOT NULL DEFAULT 'owner',
            pass_hash TEXT NOT NULL, created_at REAL);
        CREATE TABLE IF NOT EXISTS client(
            id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL,
            name TEXT NOT NULL, nif TEXT, created_at REAL);
        CREATE TABLE IF NOT EXISTS declaration(
            id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id INTEGER NOT NULL,
            ref TEXT, client TEXT, status TEXT NOT NULL DEFAULT 'draft',
            total REAL NOT NULL DEFAULT 0, lines TEXT NOT NULL DEFAULT '[]', created_at REAL);
        CREATE TABLE IF NOT EXISTS usage(
            tenant_id INTEGER NOT NULL, day TEXT NOT NULL, searches INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(tenant_id, day));
        CREATE TABLE IF NOT EXISTS tariff_item(
            code TEXT PRIMARY KEY, key TEXT, ar TEXT, fr TEXT, chapter TEXT, heading TEXT,
            unit TEXT, search_text TEXT, dossier TEXT);
        CREATE INDEX IF NOT EXISTS ix_client_t ON client(tenant_id);
        CREATE INDEX IF NOT EXISTS ix_decl_t ON declaration(tenant_id);
        """
    )
    # بذر التعريفة إن كان الجدول فارغًا | seed tariff if empty
    if not conn.execute("SELECT COUNT(*) FROM tariff_item").fetchone()[0]:
        for it in SEED_ITEMS:
            st = " ".join([it["ar"], it["fr"], it["code"]] + it["kw"]).lower()
            conn.execute(
                "INSERT INTO tariff_item(code,key,ar,fr,chapter,heading,unit,search_text,dossier) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (it["code"], it["key"], it["ar"], it["fr"], it["chapter"], it["heading"],
                 it["unit"], st, json.dumps({**it["dossier"], "kw": it["kw"]}, ensure_ascii=False)))
    conn.commit()
    conn.close()


# =========================== الأمان | security ===========================
def hash_pw(pw: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 120_000)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_pw(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 120_000)
        return hmac.compare_digest(dk.hex(), h)
    except Exception:
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign_token(payload: dict) -> str:
    payload = {**payload, "exp": time.time() + TOKEN_TTL}
    body = _b64(json.dumps(payload).encode())
    sig = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_token(token: str) -> Optional[dict]:
    try:
        body, sig = token.split(".")
        expect = _b64(hmac.new(SECRET, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expect):
            return None
        payload = json.loads(_unb64(body))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


# =========================== المصادقة والمستأجر | auth & tenant ===========================
def current(authorization: str = Header(default="")) -> dict:
    tok = authorization[7:] if authorization.startswith("Bearer ") else ""
    p = verify_token(tok)
    if not p:
        raise HTTPException(401, "unauthorized")
    return p  # {uid, tid, role}


def tenant_plan(row: sqlite3.Row) -> str:
    if row["plan"] == "pro":
        return "pro"
    if row["plan"] == "trial" and time.time() < (row["trial_ends"] or 0):
        return "trial"
    return "free"


def load_tenant(conn: sqlite3.Connection, tid: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM tenant WHERE id=?", (tid,)).fetchone()
    if not row:
        raise HTTPException(401, "tenant not found")
    return row


def require_paid(conn: sqlite3.Connection, tid: int) -> str:
    plan = tenant_plan(load_tenant(conn, tid))
    if plan == "free":
        raise HTTPException(402, "ميزة مدفوعة — رقّ إلى Pro | paid feature")
    return plan


# =========================== التطبيق | app ===========================
app = FastAPI(title="TRANSEXPERT Cloud", version="1.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()


class SignupIn(BaseModel):
    workspace: str
    email: str
    password: str


class LoginIn(BaseModel):
    email: str
    password: str


class ClientIn(BaseModel):
    name: str
    nif: str = ""


class DeclIn(BaseModel):
    ref: str = ""
    client: str = ""


class StatusIn(BaseModel):
    status: str


class PPIIn(BaseModel):
    text: str


def _me_payload(conn: sqlite3.Connection, uid: int, tid: int) -> dict:
    u = conn.execute("SELECT * FROM app_user WHERE id=?", (uid,)).fetchone()
    t = load_tenant(conn, tid)
    plan = tenant_plan(t)
    days = max(0, int(((t["trial_ends"] or 0) - time.time()) / 86400)) if plan == "trial" else 0
    return {"email": u["email"], "name": u["name"], "role": u["role"],
            "workspace": t["name"], "plan": plan, "trial_days": days}


@app.post("/api/signup")
def signup(body: SignupIn) -> dict:
    ws, em, pw = body.workspace.strip(), body.email.strip().lower(), body.password
    if not ws:
        raise HTTPException(400, "أدخل اسم مساحة العمل")
    if "@" not in em:
        raise HTTPException(400, "بريد إلكتروني غير صالح")
    if len(pw) < 8:
        raise HTTPException(400, "كلمة المرور 8 أحرف على الأقل")
    conn = db()
    try:
        if conn.execute("SELECT 1 FROM app_user WHERE email=?", (em,)).fetchone():
            raise HTTPException(409, "هذا البريد مسجّل — سجّل الدخول")
        now = time.time()
        cur = conn.execute("INSERT INTO tenant(name,plan,trial_ends,created_at) VALUES(?,?,?,?)",
                           (ws, "trial", now + TRIAL_DAYS * 86400, now))
        tid = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO app_user(tenant_id,email,name,role,pass_hash,created_at) VALUES(?,?,?,?,?,?)",
            (tid, em, em.split("@")[0], "owner", hash_pw(pw), now))
        uid = cur.lastrowid
        conn.commit()
        token = sign_token({"uid": uid, "tid": tid, "role": "owner"})
        return {"token": token, **_me_payload(conn, uid, tid)}
    finally:
        conn.close()


@app.post("/api/login")
def login(body: LoginIn) -> dict:
    em, pw = body.email.strip().lower(), body.password
    conn = db()
    try:
        u = conn.execute("SELECT * FROM app_user WHERE email=?", (em,)).fetchone()
        if not u or not verify_pw(pw, u["pass_hash"]):
            raise HTTPException(401, "بيانات الدخول غير صحيحة")
        token = sign_token({"uid": u["id"], "tid": u["tenant_id"], "role": u["role"]})
        return {"token": token, **_me_payload(conn, u["id"], u["tenant_id"])}
    finally:
        conn.close()


@app.get("/api/me")
def me(p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        return _me_payload(conn, p["uid"], p["tid"])
    finally:
        conn.close()


def _match(q: str, item_row: sqlite3.Row) -> int:
    n = q.lower().strip()
    dossier = json.loads(item_row["dossier"])
    kw = dossier.get("kw", [])
    score = 0
    if any(k.lower() in n or n in k.lower() for k in kw):
        score = 92
    code_digits = item_row["code"].replace(".", "")
    if any(ch.isdigit() for ch in n) and code_digits.startswith(n.replace(".", "")):
        score = max(score, 99)
    if n and n in (item_row["search_text"] or ""):
        score = max(score, 88)
    return score


@app.get("/api/search")
def search(q: str = "", p: dict = Depends(current)) -> dict:
    q = (q or "").strip()
    conn = db()
    try:
        tid = p["tid"]
        plan = tenant_plan(load_tenant(conn, tid))
        # بوابة الخطة المجانية | free-plan quota (enforced server-side)
        if plan == "free":
            today = date.today().isoformat()
            row = conn.execute("SELECT searches FROM usage WHERE tenant_id=? AND day=?", (tid, today)).fetchone()
            used = row["searches"] if row else 0
            if used >= FREE_SEARCH_LIMIT:
                raise HTTPException(402, f"بلغت حدّ البحث المجاني اليوم ({FREE_SEARCH_LIMIT}) — رقّ إلى Pro")
            conn.execute(
                "INSERT INTO usage(tenant_id,day,searches) VALUES(?,?,1) "
                "ON CONFLICT(tenant_id,day) DO UPDATE SET searches=searches+1", (tid, today))
            conn.commit()
        if not q:
            return {"results": []}
        hits = []
        for it in conn.execute("SELECT * FROM tariff_item").fetchall():
            sc = _match(q, it)
            if sc:
                hits.append({"code": it["code"], "key": it["key"], "ar": it["ar"], "fr": it["fr"],
                             "chapter": it["chapter"], "score": sc})
        hits.sort(key=lambda x: -x["score"])
        return {"results": hits}
    finally:
        conn.close()


@app.get("/api/items/{code}")
def item(code: str, p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        it = conn.execute("SELECT * FROM tariff_item WHERE code=?", (code,)).fetchone()
        if not it:
            raise HTTPException(404, "not found")
        d = json.loads(it["dossier"])
        return {"code": it["code"], "key": it["key"], "ar": it["ar"], "fr": it["fr"],
                "chapter": it["chapter"], "heading": it["heading"], "unit": it["unit"],
                "duties": d.get("duties", []), "prefs": d.get("prefs", []),
                "restr": d.get("restr", []), "notes": d.get("notes", [])}
    finally:
        conn.close()


def _cascade(duties: list, cif: float) -> dict:
    base = cif
    steps = [{"n": "القيمة الجمركية (CIF)", "amt": cif, "note": "الأساس"}]
    total_duties = 0.0
    for d in duties:
        if d["rate"] > 0:
            amt = base * d["rate"] / 100.0
            steps.append({"n": f"{d['n']} {d['rate']}%", "amt": amt, "note": "الوعاء: " + d["base"]})
            total_duties += amt
            base += amt
    return {"steps": steps, "duties": total_duties, "total": cif + total_duties}


@app.get("/api/calculate")
def calculate(code: str, cif: float = 0.0, p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        it = conn.execute("SELECT dossier FROM tariff_item WHERE code=?", (code,)).fetchone()
        if not it:
            raise HTTPException(404, "not found")
        duties = json.loads(it["dossier"]).get("duties", [])
        return _cascade(duties, cif)
    finally:
        conn.close()


@app.post("/api/ppi")
def ppi(body: PPIIn, p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        items = conn.execute("SELECT * FROM tariff_item").fetchall()
        out = []
        for line in body.text.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = [x.strip() for x in line.replace("؛", ";").replace(",", ";").split(";")]
            name = parts[0] if parts else ""
            try:
                cif = float(parts[1].replace(" ", "")) if len(parts) > 1 else 0.0
            except Exception:
                cif = 0.0
            match = None
            nl = name.lower()
            for it in items:
                kw = json.loads(it["dossier"]).get("kw", [])
                if any(k.lower() in nl for k in kw):
                    match = it
                    break
            if match:
                d = json.loads(match["dossier"])
                calc = _cascade(d.get("duties", []), cif)
                out.append({"name": name, "code": match["code"], "key": match["key"],
                            "cif": cif, "duties": calc["duties"], "total": calc["total"],
                            "src": d.get("duties", [{}])[0].get("src", "")})
            else:
                out.append({"name": name, "code": None, "cif": cif, "duties": 0, "total": cif, "src": ""})
        return {"rows": out,
                "total_duties": sum(r["duties"] for r in out),
                "total": sum(r["total"] for r in out),
                "matched": sum(1 for r in out if r["code"])}
    finally:
        conn.close()


@app.get("/api/clients")
def list_clients(p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        rows = conn.execute("SELECT id,name,nif FROM client WHERE tenant_id=? ORDER BY id DESC",
                            (p["tid"],)).fetchall()
        return {"clients": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/clients")
def add_client(body: ClientIn, p: dict = Depends(current)) -> dict:
    if not body.name.strip():
        raise HTTPException(400, "أدخل الاسم")
    conn = db()
    try:
        require_paid(conn, p["tid"])
        conn.execute("INSERT INTO client(tenant_id,name,nif,created_at) VALUES(?,?,?,?)",
                     (p["tid"], body.name.strip(), body.nif.strip(), time.time()))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.get("/api/declarations")
def list_decls(p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        rows = conn.execute("SELECT * FROM declaration WHERE tenant_id=? ORDER BY id DESC",
                            (p["tid"],)).fetchall()
        return {"declarations": [{"id": r["id"], "ref": r["ref"], "client": r["client"],
                                  "status": r["status"], "total": r["total"],
                                  "lines": json.loads(r["lines"])} for r in rows]}
    finally:
        conn.close()


@app.post("/api/declarations")
def add_decl(body: DeclIn, p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        ref = body.ref.strip() or f"DEC-{int(time.time())}"
        conn.execute("INSERT INTO declaration(tenant_id,ref,client,status,total,lines,created_at) "
                     "VALUES(?,?,?,?,?,?,?)",
                     (p["tid"], ref, body.client.strip(), "draft", 0, "[]", time.time()))
        conn.commit()
        return {"ok": True, "ref": ref}
    finally:
        conn.close()


@app.post("/api/declarations/{decl_id}/status")
def set_status(decl_id: int, body: StatusIn, p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        require_paid(conn, p["tid"])
        # العزل: التحديث مقيّد بمستأجر الطلب | tenant-scoped update
        cur = conn.execute("UPDATE declaration SET status=? WHERE id=? AND tenant_id=?",
                           (body.status, decl_id, p["tid"]))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "not found")
        return {"ok": True}
    finally:
        conn.close()


@app.get("/api/dashboard")
def dashboard(p: dict = Depends(current)) -> dict:
    conn = db()
    try:
        tid = p["tid"]
        nd = conn.execute("SELECT COUNT(*) FROM declaration WHERE tenant_id=?", (tid,)).fetchone()[0]
        nc = conn.execute("SELECT COUNT(*) FROM client WHERE tenant_id=?", (tid,)).fetchone()[0]
        today = date.today().isoformat()
        srow = conn.execute("SELECT searches FROM usage WHERE tenant_id=? AND day=?", (tid, today)).fetchone()
        recent = conn.execute("SELECT ref,client,status,total,lines FROM declaration "
                              "WHERE tenant_id=? ORDER BY id DESC LIMIT 5", (tid,)).fetchall()
        return {"declarations": nd, "clients": nc, "searches_today": srow["searches"] if srow else 0,
                "plan": tenant_plan(load_tenant(conn, tid)),
                "recent": [{"ref": r["ref"], "client": r["client"], "status": r["status"],
                            "total": r["total"], "lines": len(json.loads(r["lines"]))} for r in recent]}
    finally:
        conn.close()


@app.post("/api/billing/upgrade")
def upgrade(p: dict = Depends(current)) -> dict:
    # نموذج: يفعّل Pro. في الإنتاج يُستبدل بـ Chargily/Stripe webhook (انظر saas-guide/04).
    conn = db()
    try:
        conn.execute("UPDATE tenant SET plan='pro' WHERE id=?", (p["tid"],))
        conn.commit()
        return {"ok": True, "plan": "pro"}
    finally:
        conn.close()


# =========================== خدمة الواجهة | serve frontend ===========================
@app.get("/")
def root() -> Any:
    if INDEX.exists():
        return FileResponse(str(INDEX))
    return JSONResponse({"app": "TRANSEXPERT Cloud", "docs": "/docs"})


if __name__ == "__main__":
    import uvicorn
    init_db()
    port = int(os.getenv("PORT", "8000"))
    print(f"TRANSEXPERT Cloud → http://127.0.0.1:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port)
