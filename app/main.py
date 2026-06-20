"""واجهة REST عبر FastAPI | REST API.

تشغيل (على قاعدة البيانات التجريبية) | run on the demo DB:
    uvicorn app.main:app --reload
ثم افتح | then open:  http://127.0.0.1:8000/docs

ملاحظة الإنتاج: هذا الملف يفتح اتصال SQLite لكل طلب كي يعمل فورًا. في
الإنتاج استبدل get_conn بجلسة SQLAlchemy/psycopg على PostgreSQL، وأبقِ
بقية المنطق كما هو (محرك البحث وRAG مستقلّان عن نوع القاعدة).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (auth, classify as classify_mod, declarations, licensing, rag, security,
               settings_store, update as update_mod)
from .audit import audit
from .calculator import compute_landed_cost
from .config import settings
from .ingestion.excel_loader import activate_version
from .search import ItemIntelligence, TariffSearchEngine

_docs = settings.docs_enabled()
app = FastAPI(
    title="Transit Cadet — التعريفة الجمركية الذكية",
    description="بحث جمركي بالاسم/الكود + ذكاء جمركي مدعوم بالمصدر",
    version=settings.APP_VERSION,
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)

# الوسائط الأمنية | security middleware
if settings.SECURITY_HEADERS:
    app.add_middleware(security.SecurityHeadersMiddleware)
if settings.CORS_ORIGINS:
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS,
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

UPLOADS = Path(settings.DEMO_DB_PATH).parent / "uploads"
STATIC_DIR = Path(__file__).resolve().parent / "static"
DB_PATH = settings.active_sqlite_path()       # قاعدة التعريفة (للقراءة) | tariff DB
AGENCY_DB = settings.agency_db_path()          # قاعدة بيانات الوكالة (للكتابة) | agency DB

# أصول ثابتة (خطوط/صور) | static assets (fonts/images) served at /static
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def get_conn() -> sqlite3.Connection:
    """اتصال على قاعدة الوكالة (main) مع وصل قاعدة التعريفة للقراءة (tariff).

    الكتابة (عملاء/تصاريح/مستخدمون/تدقيق) تذهب إلى قاعدة الوكالة؛ وقراءة جداول
    التعريفة (tariff_item/duty_rate/tariff_version…) تُحَلّ تلقائيًّا إلى القاعدة
    الموصولة لعدم وجودها في قاعدة الوكالة. فلا يمسّ تحديثُ التعريفة بياناتِ الوكالة.
    """
    conn = sqlite3.connect(AGENCY_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")   # متانة ضد الإفساد/الفقدان | durability
    conn.execute("ATTACH DATABASE ? AS tariff", (str(DB_PATH),))
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def active_version_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT id FROM tariff_version WHERE status='active' ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        raise HTTPException(503, "لا يوجد إصدار تعريفة نشط | no active tariff version")
    return row["id"]


# --- المصادقة والأدوار | auth & roles ----------------------------------------

def current_user(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    """المستخدم الحالي من ترويسة X-API-Key (أو None) | resolve user from API key."""
    conn = get_conn()
    try:
        auth.ensure_users_table(conn)
        return auth.user_by_token(conn, x_api_key)
    finally:
        conn.close()


def require(minimum: str):
    """تبعية تفرض دورًا أدنى | dependency enforcing a minimum role."""
    def dep(user=Depends(current_user)):
        if not auth.has_role(user, minimum):
            raise HTTPException(403, f"صلاحية غير كافية | insufficient role (need {minimum})")
        return user
    return dep


class Login(BaseModel):
    email: str
    password: str


def _intel_to_dict(intel: ItemIntelligence) -> dict[str, Any]:
    return {
        "item": intel.item,
        "chapter": intel.chapter,
        "heading": intel.heading,
        "duties": intel.duties,
        "preferences": intel.preferences,
        "restrictions": intel.restrictions,
        "agreements": intel.agreements,
        "legal_notes": intel.legal_notes,
        "sources": intel.sources,
    }


@app.get("/")
def root():
    """واجهة الويب (RTL) | the web UI."""
    index = STATIC_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"app": "Transit Cadet", "docs": "/docs"}


@app.get("/api/info")
def info() -> dict:
    st = update_mod.local_status(DB_PATH)
    active = st.get("active") or {}
    return {"app": "Transit Cadet", "app_version": settings.APP_VERSION,
            "active_edition": active.get("code"), "edition_year": active.get("edition_year"),
            "db": str(DB_PATH), "docs": "/docs",
            "endpoints": ["/search", "/items/{id}", "/ask", "/versions"]}


@app.get("/search")
def search(q: str = Query(..., description="اسم المنتج أو الكود"),
           limit: int = 10) -> dict:
    """بحث بالاسم (عربي/فرنسي) أو بالكود | search by product name or HS code."""
    conn = get_conn()
    try:
        engine = TariffSearchEngine(conn, active_version_id(conn))
        results = [r.as_dict() for r in engine.search(q, limit=limit)]
        return {"query": q, "count": len(results), "results": results}
    finally:
        conn.close()


@app.get("/items/{item_id}")
def item(item_id: int) -> dict:
    """البطاقة الجمركية الكاملة لسطر تعريفة | full customs dossier for one line."""
    conn = get_conn()
    try:
        engine = TariffSearchEngine(conn, active_version_id(conn))
        intel = engine.intelligence(item_id)
        if not intel:
            raise HTTPException(404, "السطر غير موجود في الإصدار النشط")
        return _intel_to_dict(intel)
    finally:
        conn.close()


@app.get("/calculate")
def calculate(item_id: int, cif: float = Query(..., gt=0),
              quantity: float | None = None) -> dict:
    """حاسبة التكلفة الجمركية | landed-cost: DD→DAPS/TIC→TVA cascade for a tariff line."""
    conn = get_conn()
    try:
        engine = TariffSearchEngine(conn, active_version_id(conn))
        intel = engine.intelligence(item_id)
        if not intel:
            raise HTTPException(404, "السطر غير موجود")
        bd = compute_landed_cost(intel.duties, cif, quantity)
        return {"item": {"code": intel.item.get("code"),
                         "description": intel.item.get("description_ar") or intel.item.get("description_fr")},
                **bd.as_dict()}
    finally:
        conn.close()


@app.get("/classify")
def classify(q: str = Query(..., description="وصف منتج (قد يكون غامضًا أو اسمًا تجاريًا)"),
             limit: int = 8) -> dict:
    """تصنيف ذكي: يفهم المنتج ويستنتج فئته ثم يطابقها بأكواد قاعدتك الحقيقية."""
    conn = get_conn()
    try:
        return classify_mod.classify(conn, active_version_id(conn), q, limit)
    finally:
        conn.close()


@app.get("/ask")
def ask(q: str = Query(..., description="سؤال بلغة طبيعية على النص القانوني")) -> dict:
    """سؤال RAG على النصوص القانونية مع استشهاد بالصفحة | cited RAG over legal text."""
    conn = get_conn()
    try:
        return rag.ask(conn, active_version_id(conn), q)
    finally:
        conn.close()


@app.get("/versions")
def versions() -> dict:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, code, country, title, status, effective_from, activated_at "
            "FROM tariff_version ORDER BY id DESC"
        ).fetchall()
        return {"versions": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/auth/login")
def login(body: Login, request: Request) -> dict:
    """تسجيل الدخول | login → returns a fresh API token for the X-API-Key header."""
    ip = request.client.host if request.client else "?"
    if not security.login_limiter.allow(f"{ip}:{body.email}",
                                        settings.LOGIN_RATE_LIMIT, settings.LOGIN_RATE_WINDOW):
        raise HTTPException(429, "محاولات كثيرة، انتظر قليلًا | too many attempts, slow down")
    conn = get_conn()
    try:
        auth.ensure_users_table(conn)
        u = auth.verify_login(conn, body.email, body.password)
        if not u:
            audit(conn, "login_failed", note=body.email)
            raise HTTPException(401, "بيانات الدخول غير صحيحة | invalid credentials")
        token = auth.issue_token(conn, u["id"])
        audit(conn, "login", actor_id=u["id"])
        return {"email": u["email"], "role": u["role"], "api_token": token}
    finally:
        conn.close()


@app.get("/auth/me")
def me(user=Depends(current_user)) -> dict:
    return {"user": user} if user else {"user": None}


# --- سلسلة التحديث | update supply-chain (admin) ------------------------------

@app.get("/admin/update/status")
def update_status(user=Depends(require("admin"))) -> dict:
    """حالة الإصدارات محليًّا + فحص القناة إن كانت مُعدّة (يتطلّب admin)."""
    out: dict[str, Any] = {"local": update_mod.local_status(DB_PATH)}
    if settings.UPDATE_CHANNEL:
        try:
            out["channel"] = update_mod.check_channel(settings.UPDATE_CHANNEL, DB_PATH)
        except Exception as e:  # noqa: BLE001 - فشل القناة لا يكسر الحالة المحليّة
            out["channel_error"] = str(e)
    return out


@app.get("/admin/license")
def license_info(user=Depends(require("admin"))) -> dict:
    """ملخّص الترخيص الحالي وحالة الاشتراك (يتطلّب admin)."""
    pub = settings.VENDOR_PUBLIC_KEY.read_bytes() if settings.VENDOR_PUBLIC_KEY.exists() else None
    lic, problems = licensing.load_license(settings.LICENSE_FILE, pub)
    return {"license": licensing.describe(lic) if lic else None,
            "machine_id": licensing.machine_id(), "problems": problems}


class SettingsIn(BaseModel):
    gemini_api_key: str | None = None
    update_channel: str | None = None
    gemini_model: str | None = None


@app.get("/admin/settings")
def get_settings(user=Depends(require("admin"))) -> dict:
    """حالة الإعدادات (بلا أسرار) | settings state, secret-free (admin)."""
    return settings_store.public_view()


@app.post("/admin/settings")
def update_settings(body: SettingsIn, user=Depends(require("admin"))) -> dict:
    """ضبط مفتاح Gemini ورابط قناة التحديث وكتابتها إلى .env (admin)."""
    updates: dict[str, str] = {}
    if body.gemini_api_key:                       # فارغ = لا تغيّر المفتاح
        updates["GEMINI_API_KEY"] = body.gemini_api_key.strip()
    if body.update_channel is not None:           # "" = مسح القناة
        updates["UPDATE_CHANNEL"] = body.update_channel.strip()
    if body.gemini_model:
        updates["GEMINI_MODEL"] = body.gemini_model.strip()
    result = settings_store.set_values(updates)
    conn = get_conn()
    try:
        audit(conn, "update_settings", actor_id=user.get("id"),
              note=",".join(sorted(updates.keys())) or "none")
    finally:
        conn.close()
    return result


@app.post("/versions/{version_id}/activate")
def activate(version_id: int, user=Depends(require("editor"))) -> dict:
    """تفعيل إصدار (يتطلّب دور editor فأعلى) | activate an edition (editor+)."""
    conn = get_conn()
    try:
        exists = conn.execute("SELECT 1 FROM tariff_version WHERE id=?", (version_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "الإصدار غير موجود")
        activate_version(conn, version_id)
        audit(conn, "activate_version_api", actor_id=user.get("id"),
              entity_table="tariff_version", entity_id=version_id)
        return {"activated": version_id, "status": "active"}
    finally:
        conn.close()


@app.post("/upload")
async def upload(file: UploadFile, user=Depends(require("editor"))) -> dict:
    """رفع كتاب التعريفة (يتطلّب editor فأعلى) | upload a tariff document (editor+).

    محصّن ضدّ path traversal: اسم تخزين عشوائي + احتواء داخل uploads + قائمة
    امتدادات مسموحة + سقف حجم. ثم شغّل الاستيراد المناسب (انظر docs/GUIDE.md).
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in settings.UPLOAD_ALLOWED_EXT:
        raise HTTPException(400, f"امتداد غير مسموح | extension not allowed: {ext or '—'}")

    UPLOADS.mkdir(parents=True, exist_ok=True)
    dest, original = security.safe_upload_path(UPLOADS, file.filename or "")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    try:
        with open(dest, "wb") as out:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"الملف أكبر من الحدّ | exceeds {settings.MAX_UPLOAD_MB}MB")
                out.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise

    conn = get_conn()
    try:
        doc_id = conn.execute(
            "INSERT INTO source_document (filename, file_type) VALUES (?,?)",
            (original, ext.lstrip(".")),
        ).lastrowid
        conn.commit()
        audit(conn, "upload", actor_id=user.get("id"), entity_table="source_document",
              entity_id=doc_id, note=original)
    finally:
        conn.close()
    return {"saved": dest.name, "original": original, "document_id": doc_id, "size_bytes": size,
            "next": "شغّل محمّل الاستيراد المناسب (انظر الوصف)"}


# --- العملاء والتصاريح | clients & declarations ------------------------------

class ClientIn(BaseModel):
    name: str
    nif: str = ""
    address: str = ""
    contact: str = ""


class DeclarationIn(BaseModel):
    client_id: int
    reference: str = ""
    direction: str = "import"
    currency: str = "DZD"
    notes: str = ""


class LineIn(BaseModel):
    item_id: int
    cif_value: float
    quantity: float | None = None


class StatusIn(BaseModel):
    status: str


def _agency(user) -> int:
    """معرّف وكالة المستخدم الحالي (عزل المستأجرين) | current tenant's agency id."""
    return (user or {}).get("agency_id", 1)


@app.post("/clients")
def create_client(body: ClientIn, user=Depends(require("editor"))) -> dict:
    conn = get_conn()
    try:
        return declarations.create_client(conn, body.name, body.nif, body.address, body.contact,
                                          actor_id=user.get("id"), agency_id=_agency(user))
    finally:
        conn.close()


@app.get("/clients")
def clients(user=Depends(require("viewer"))) -> dict:
    """قائمة عملاء وكالة المستخدم (PII) — تتطلّب مصادقة | tenant-scoped, requires auth."""
    conn = get_conn()
    try:
        return {"clients": declarations.list_clients(conn, _agency(user))}
    finally:
        conn.close()


@app.get("/clients/{client_id}/export")
def export_client(client_id: int, user=Depends(require("viewer"))) -> dict:
    """تصدير بيانات عميل وتصاريحه (حقّ الوصول/النقل) | data-subject access export."""
    conn = get_conn()
    try:
        data = declarations.export_client(conn, client_id, agency_id=_agency(user))
        if not data:
            raise HTTPException(404, "العميل غير موجود")
        audit(conn, "export_client", actor_id=user.get("id"), entity_table="client", entity_id=client_id)
        return data
    finally:
        conn.close()


@app.delete("/clients/{client_id}")
def erase_client(client_id: int, user=Depends(require("admin"))) -> dict:
    """محو هوية عميل (حقّ المحو، يتطلّب admin) | anonymize a client (right to erasure)."""
    conn = get_conn()
    try:
        res = declarations.anonymize_client(conn, client_id, actor_id=user.get("id"),
                                            agency_id=_agency(user))
        if not res:
            raise HTTPException(404, "العميل غير موجود")
        return {"anonymized": client_id}
    finally:
        conn.close()


@app.post("/declarations")
def create_declaration(body: DeclarationIn, user=Depends(require("editor"))) -> dict:
    conn = get_conn()
    try:
        return declarations.create_declaration(
            conn, active_version_id(conn), body.client_id, body.reference,
            body.direction, body.currency, created_by=user.get("email"), notes=body.notes,
            actor_id=user.get("id"), agency_id=_agency(user))
    finally:
        conn.close()


@app.post("/declarations/{decl_id}/lines")
def add_declaration_line(decl_id: int, body: LineIn, user=Depends(require("editor"))) -> dict:
    conn = get_conn()
    try:
        if not declarations.get_declaration(conn, decl_id, agency_id=_agency(user)):
            raise HTTPException(404, "التصريح غير موجود")
        return declarations.add_line(conn, decl_id, body.item_id, body.cif_value, body.quantity,
                                     actor_id=user.get("id"))
    finally:
        conn.close()


@app.post("/declarations/{decl_id}/status")
def set_declaration_status(decl_id: int, body: StatusIn, user=Depends(require("editor"))) -> dict:
    conn = get_conn()
    try:
        d = declarations.set_status(conn, decl_id, body.status, actor_id=user.get("id"),
                                    agency_id=_agency(user))
        if not d:
            raise HTTPException(404, "التصريح غير موجود")
        return d
    finally:
        conn.close()


@app.get("/declarations")
def list_decls(user=Depends(require("viewer"))) -> dict:
    """قائمة تصاريح وكالة المستخدم — تتطلّب مصادقة | tenant-scoped, requires auth."""
    conn = get_conn()
    try:
        return {"declarations": declarations.list_declarations(conn, _agency(user))}
    finally:
        conn.close()


@app.get("/declarations/{decl_id}")
def get_decl(decl_id: int, user=Depends(require("viewer"))) -> dict:
    """تصريح كامل (يحوي بيانات العميل) — تتطلّب مصادقة | requires auth (contains PII)."""
    conn = get_conn()
    try:
        d = declarations.get_declaration(conn, decl_id, agency_id=_agency(user))
        if not d:
            raise HTTPException(404, "التصريح غير موجود")
        return d
    finally:
        conn.close()
