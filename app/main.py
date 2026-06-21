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

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (auth, classify as classify_mod, declarations, licensing, rag, security,
               settings_store, update as update_mod)
from .audit import audit
from .calculator import compute_landed_cost
from .config import settings
from .ingestion import excel_loader
from .search import ItemIntelligence, TariffSearchEngine

_docs = settings.docs_enabled()
app = FastAPI(
    title="TRANSEXPERT — التعريفة الجمركية الذكية",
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


# المنظور المسطّح للقراءة — المصدر القانوني للتعريف في db/schema_sqlite.sql.
# نضمنه على قاعدة التعريفة النشطة (التي قد تكون بُنيت بمحمّل PDF بلا هذا المنظور).
_V_TARIFF_FLAT_DDL = """
DROP VIEW IF EXISTS v_tariff_flat;
CREATE VIEW v_tariff_flat AS
SELECT ti.version_id, ti.code AS hs_code, ti.check_key AS cle,
       COALESCE(ti.description_ar, ti.description_fr) AS product_desc,
       (SELECT dr.rate_percent FROM duty_rate dr JOIN duty_type dt ON dt.id = dr.duty_type_id
          WHERE dr.tariff_item_id = ti.id AND dt.code IN ('DD','DI') LIMIT 1) AS customs_duty,
       (SELECT dr.rate_percent FROM duty_rate dr JOIN duty_type dt ON dt.id = dr.duty_type_id
          WHERE dr.tariff_item_id = ti.id AND dt.code = 'TVA' LIMIT 1) AS vat_rate,
       (SELECT GROUP_CONCAT(r.description_ar, ' | ') FROM restriction r
          WHERE r.tariff_item_id = ti.id) AS regulations,
       ti.source_page AS source_page, tv.effective_from AS last_updated,
       (tv.status = 'active') AS is_active
FROM tariff_item ti JOIN tariff_version tv ON tv.id = ti.version_id;
"""


def _ensure_tariff_views() -> None:
    """يُنشئ/يحدّث المنظور المسطّح على قاعدة التعريفة النشطة (idempotent، best-effort)."""
    try:
        if not Path(DB_PATH).exists():
            return
        c = sqlite3.connect(DB_PATH)
        try:
            c.executescript(_V_TARIFF_FLAT_DDL)
            c.commit()
        finally:
            c.close()
    except Exception:  # noqa: BLE001 - لا يجب أن يمنع الإقلاع
        pass


_ensure_tariff_views()


def get_conn() -> sqlite3.Connection:
    """اتصال على قاعدة الوكالة (main) مع وصل قاعدة التعريفة للقراءة (tariff).

    الكتابة (عملاء/تصاريح/مستخدمون/تدقيق) تذهب إلى قاعدة الوكالة؛ وقراءة جداول
    التعريفة (tariff_item/duty_rate/tariff_version…) تُحَلّ تلقائيًّا إلى القاعدة
    الموصولة لعدم وجودها في قاعدة الوكالة. فلا يمسّ تحديثُ التعريفة بياناتِ الوكالة.
    """
    conn = sqlite3.connect(AGENCY_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")  # انتظر القفل بدل الفشل الفوري | avoid spurious SQLITE_BUSY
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
    return {"app": "TRANSEXPERT", "docs": "/docs"}


@app.get("/api/info")
def info() -> dict:
    st = update_mod.local_status(DB_PATH)
    active = st.get("active") or {}
    return {"app": "TRANSEXPERT", "app_version": settings.APP_VERSION,
            "active_edition": active.get("code"), "edition_year": active.get("edition_year"),
            "db": str(DB_PATH), "docs": "/docs",
            "endpoints": ["/search", "/items/{id}", "/ask", "/versions"]}


@app.get("/search")
def search(q: str = Query(..., description="اسم المنتج أو الكود"),
           limit: int = Query(10, le=100), user=Depends(require("viewer"))) -> dict:
    """بحث بالاسم (عربي/فرنسي) أو بالكود | search by product name or HS code (login required)."""
    conn = get_conn()
    try:
        engine = TariffSearchEngine(conn, active_version_id(conn))
        results = [r.as_dict() for r in engine.search(q, limit=limit)]
        return {"query": q, "count": len(results), "results": results}
    finally:
        conn.close()


@app.get("/items/{item_id}")
def item(item_id: int, user=Depends(require("viewer"))) -> dict:
    """البطاقة الجمركية الكاملة لسطر تعريفة | full customs dossier for one line (login required)."""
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
              quantity: float | None = None, user=Depends(require("viewer"))) -> dict:
    """حاسبة التكلفة الجمركية | landed-cost cascade (login required, every calc is logged)."""
    conn = get_conn()
    try:
        engine = TariffSearchEngine(conn, active_version_id(conn))
        intel = engine.intelligence(item_id)
        if not intel:
            raise HTTPException(404, "السطر غير موجود")
        bd = compute_landed_cost(intel.duties, cif, quantity, eur_rate=(settings.EUR_RATE or None))
        code = intel.item.get("code")
        # تسجيل كل عملية حساب: مَن حسب أي كود وبأي قيمة | log who computed what
        audit(conn, "calculate", actor_id=user.get("id"), entity_table="tariff_item",
              entity_id=item_id, note=f"code={code} cif={cif} landed={bd.landed_cost}")
        return {"item": {"code": code,
                         "description": intel.item.get("description_ar") or intel.item.get("description_fr")},
                **bd.as_dict()}
    finally:
        conn.close()


@app.get("/classify")
def classify(q: str = Query(..., description="وصف منتج (قد يكون غامضًا أو اسمًا تجاريًا)"),
             limit: int = Query(8, le=50), user=Depends(require("viewer"))) -> dict:
    """تصنيف ذكي: يفهم المنتج ويستنتج فئته ثم يطابقها بأكواد قاعدتك الحقيقية (login required)."""
    conn = get_conn()
    try:
        out = classify_mod.classify(conn, active_version_id(conn), q, limit)
        audit(conn, "classify", actor_id=user.get("id"), note=q[:120])
        return out
    finally:
        conn.close()


@app.get("/ask")
def ask(q: str = Query(..., description="سؤال بلغة طبيعية على النص القانوني"),
        user=Depends(require("viewer"))) -> dict:
    """سؤال RAG على النصوص القانونية مع استشهاد بالصفحة | cited RAG (login required)."""
    conn = get_conn()
    try:
        return rag.ask(conn, active_version_id(conn), q)
    finally:
        conn.close()


@app.get("/versions")
def versions_public(user=Depends(require("viewer"))) -> dict:
    """قائمة الإصدارات (تتطلّب دخول) | editions list (login required)."""
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, code, country, title, status, effective_from, activated_at "
            "FROM tariff_version ORDER BY id DESC"
        ).fetchall()
        return {"versions": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/update/notice")
def update_notice(user=Depends(require("viewer"))) -> dict:
    """تنبيه توفّر تحديث (لأي مستخدم مسجَّل، للقراءة) | read-only update notice for any user."""
    st = update_mod.local_status(DB_PATH)
    out = {"update_available": False, "current": (st.get("active") or {}).get("code"), "latest": None}
    if settings.UPDATE_CHANNEL:
        try:
            ch = update_mod.check_channel(settings.UPDATE_CHANNEL, DB_PATH)
            out["update_available"] = ch.get("update_available", False)
            out["latest"] = ch.get("latest")
        except Exception:  # noqa: BLE001 - فشل القناة لا يكسر الواجهة
            pass
    return out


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
    eur_rate: float | None = None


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
    if body.eur_rate is not None:
        if body.eur_rate <= 0:
            raise HTTPException(400, "سعر صرف غير صالح | invalid exchange rate")
        updates["EUR_RATE"] = str(body.eur_rate)
    result = settings_store.set_values(updates)
    conn = get_conn()
    try:
        audit(conn, "update_settings", actor_id=user.get("id"),
              note=",".join(sorted(updates.keys())) or "none")
    finally:
        conn.close()
    return result


# --- معلومات الوكالة والاتصال | agency (contact) info -------------------------

class AgencyIn(BaseModel):
    name: str | None = None
    nif: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    website: str | None = None
    logo: str | None = None        # data URL لصورة الشعار، أو "" لمسحه


@app.get("/agency")
def agency_info(user=Depends(require("viewer"))) -> dict:
    """معلومات وكالة المستخدم (للعرض/الطباعة) | the caller's agency info (any user)."""
    conn = get_conn()
    try:
        return {"agency": declarations.get_agency(conn, _agency(user))}
    finally:
        conn.close()


@app.patch("/admin/agency")
def update_agency_ep(body: AgencyIn, user=Depends(require("admin"))) -> dict:
    """تعديل معلومات الوكالة والاتصال والشعار (المدير فقط) | edit agency (admin)."""
    if body.logo:   # تحقّق من الشعار (صورة + حجم) | validate the logo data URL
        if not body.logo.startswith("data:image/"):
            raise HTTPException(400, "الشعار يجب أن يكون صورة | logo must be an image")
        if len(body.logo) > 300_000:
            raise HTTPException(413, "حجم الشعار كبير (~200KB حدًّا) | logo too large")
    conn = get_conn()
    try:
        try:
            ag = declarations.update_agency(
                conn, _agency(user), name=body.name, nif=body.nif, phone=body.phone,
                email=body.email, address=body.address, website=body.website, logo=body.logo)
        except ValueError as e:
            raise HTTPException(400, str(e))
        audit(conn, "update_agency", actor_id=user.get("id"),
              entity_table="agency", entity_id=_agency(user))
        return {"agency": ag}
    finally:
        conn.close()


@app.get("/dashboard")
def dashboard(user=Depends(require("viewer"))) -> dict:
    """لوحة معلومات وكالة المستخدم (إحصاءات + نشاط) | tenant-scoped dashboard stats."""
    ag = _agency(user)
    conn = get_conn()
    try:
        st = update_mod.local_status(DB_PATH)
        active = st.get("active") or {}
        item_count = 0
        try:
            vid = active_version_id(conn)
            item_count = conn.execute(
                "SELECT COUNT(*) FROM tariff_item WHERE version_id=?", (vid,)).fetchone()[0]
        except Exception:  # noqa: BLE001 - لا إصدار نشط
            pass
        clients = conn.execute("SELECT COUNT(*) FROM client WHERE agency_id=?", (ag,)).fetchone()[0]
        by_status = {r["status"]: r["c"] for r in conn.execute(
            "SELECT status, COUNT(*) c FROM declaration WHERE agency_id=? GROUP BY status", (ag,)).fetchall()}
        users = conn.execute(
            "SELECT COUNT(*) FROM app_user WHERE agency_id=? AND is_active=1", (ag,)).fetchone()[0]
        recent = [dict(r) for r in conn.execute(
            "SELECT a.action, a.created_at, u.email FROM audit_log a "
            "JOIN app_user u ON u.id = a.actor_id WHERE u.agency_id=? "
            "ORDER BY a.id DESC LIMIT 8", (ag,)).fetchall()]
        return {
            "agency": declarations.get_agency(conn, ag),
            "app_version": settings.APP_VERSION,
            "active_edition": active.get("code"), "edition_year": active.get("edition_year"),
            "tariff_items": item_count,
            "clients": clients,
            "declarations": {"total": sum(by_status.values()), "by_status": by_status},
            "users": users,
            "recent": recent,
        }
    finally:
        conn.close()


# --- إدارة الحسابات | account management (admin only) -------------------------

class UserCreate(BaseModel):
    email: str
    password: str
    role: str = "viewer"
    display_name: str | None = None


class UserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    display_name: str | None = None
    password: str | None = None


@app.get("/admin/users")
def list_users_ep(user=Depends(require("admin"))) -> dict:
    """قائمة مستخدمي وكالة المدير (بلا أسرار) | tenant-scoped, secret-free (admin)."""
    conn = get_conn()
    try:
        return {"users": auth.list_users(conn, _agency(user))}
    finally:
        conn.close()


@app.post("/admin/users")
def create_user_ep(body: UserCreate, user=Depends(require("admin"))) -> dict:
    """إنشاء حساب جديد | create an account (admin)."""
    if body.role not in auth.ROLES:
        raise HTTPException(400, "دور غير صالح | invalid role")
    if len(body.password) < 8:
        raise HTTPException(400, "كلمة المرور يجب ألّا تقلّ عن 8 محارف")
    conn = get_conn()
    try:
        try:
            u = auth.create_user(conn, body.email.strip(), body.password, body.role,
                                 body.display_name, agency_id=_agency(user))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "البريد مستخدم مسبقًا | email already exists")
        audit(conn, "create_account", actor_id=user.get("id"), entity_table="app_user",
              entity_id=u["id"], note=f"{body.email} ({body.role})")
        return {"id": u["id"], "email": u["email"], "role": u["role"], "agency_id": u["agency_id"]}
    finally:
        conn.close()


@app.patch("/admin/users/{uid}")
def update_user_ep(uid: int, body: UserUpdate, user=Depends(require("admin"))) -> dict:
    """تعديل دور/تفعيل/اسم/كلمة مرور مستخدم في وكالة المدير | tenant-scoped update (admin)."""
    ag = _agency(user)
    conn = get_conn()
    try:
        target = auth.get_user(conn, uid, agency_id=ag)   # مقيَّد بالوكالة | tenant-scoped
        if not target:
            raise HTTPException(404, "المستخدم غير موجود")
        # حماية آخر مدير نشط في الوكالة من التعطيل/التخفيض | protect the last active admin
        demoting = (body.role is not None and body.role != "admin") or (body.is_active is False)
        if target["role"] == "admin" and target["is_active"] and demoting and auth.count_active_admins(conn, ag) <= 1:
            raise HTTPException(400, "لا يمكن تعطيل/تخفيض آخر مدير نشط")
        if body.role is not None and body.role not in auth.ROLES:
            raise HTTPException(400, "دور غير صالح")
        u = auth.update_user(conn, uid, agency_id=ag, role=body.role, is_active=body.is_active,
                             display_name=body.display_name)
        if body.password:
            if len(body.password) < 8:
                raise HTTPException(400, "كلمة المرور يجب ألّا تقلّ عن 8 محارف")
            auth.set_password(conn, uid, body.password, agency_id=ag)
        audit(conn, "update_account", actor_id=user.get("id"), entity_table="app_user", entity_id=uid)
        return u
    finally:
        conn.close()


@app.delete("/admin/users/{uid}")
def delete_user_ep(uid: int, user=Depends(require("admin"))) -> dict:
    """حذف حساب من وكالة المدير | tenant-scoped delete (admin)."""
    if uid == user.get("id"):
        raise HTTPException(400, "لا يمكنك حذف حسابك الخاص")
    ag = _agency(user)
    conn = get_conn()
    try:
        target = auth.get_user(conn, uid, agency_id=ag)
        if not target:
            raise HTTPException(404, "المستخدم غير موجود")
        # حذف محميّ ذرّيًّا: يرفض حذف آخر مدير نشط (شرط داخل DELETE واحدة) | atomic guard
        if not auth.delete_user(conn, uid, agency_id=ag, protect_last_admin=True):
            raise HTTPException(400, "لا يمكن حذف آخر مدير نشط")
        audit(conn, "delete_account", actor_id=user.get("id"), entity_table="app_user",
              entity_id=uid, note=target["email"])
        return {"deleted": uid}
    finally:
        conn.close()


@app.post("/admin/tariff/import")
async def import_tariff(file: UploadFile, code: str = Form(...), country: str = Form("Algeria"),
                        activate: bool = Form(True), user=Depends(require("admin"))) -> dict:
    """استيراد تعريفة من Excel/CSV إلى إصدار جديد وتفعيله (admin) | one-click tariff import.

    الأعمدة المتوقَّعة (عدّلها في app/ingestion/excel_loader.COLUMN_MAP عند اللزوم):
    code · cle · designation_ar · designation_fr · unite · DI · TVA · DC · page.
    يُكتب إلى **قاعدة التعريفة** ضمن «إصدار مسوّدة» ثمّ يُفعَّل ذرّيًّا (بلا مساس ببيانات الوكالة).
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".xlsx", ".csv"):
        raise HTTPException(400, "صيغة غير مدعومة — استخدم xlsx أو csv")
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

    # الاستيراد يُكتب في قاعدة التعريفة مباشرةً (اتصال مخصّص) | import into the TARIFF DB
    tconn = sqlite3.connect(DB_PATH)
    tconn.execute("PRAGMA busy_timeout=10000")
    tconn.execute("PRAGMA journal_mode=WAL")
    tconn.execute("PRAGMA foreign_keys=ON")
    try:
        if tconn.execute("SELECT 1 FROM tariff_version WHERE code=?", (code,)).fetchone():
            raise HTTPException(409, f"رمز الإصدار مستخدَم مسبقًا | edition code exists: {code}")
        vid = excel_loader.create_draft_version(tconn, code, country, source_note=f"import {original}")
        tconn.execute("INSERT INTO source_document (version_id, filename, file_type) VALUES (?,?,?)",
                      (vid, original, ext.lstrip(".")))
        # لا commit هنا: نؤجّله حتى ينجح load_rows كي يتراجع المسوّدة عند الفشل | defer commit
        stats = excel_loader.load_rows(tconn, vid, excel_loader.read_rows(dest))
        if activate:
            excel_loader.activate_version(tconn, vid)
    except HTTPException:
        tconn.rollback()
        raise
    except Exception as e:  # noqa: BLE001
        tconn.rollback()
        import sys
        print(f"[import] {type(e).__name__}: {e}", file=sys.stderr)
        raise HTTPException(400, f"فشل الاستيراد | import failed: {type(e).__name__}")
    finally:
        tconn.close()

    aconn = get_conn()
    try:
        audit(aconn, "tariff_import", actor_id=user.get("id"), version_id=vid,
              note=f"{code}: {stats['items']} items, activated={activate}")
    finally:
        aconn.close()
    return {"version_id": vid, "code": code, "country": country, "activated": activate,
            "items": stats["items"], "duties": stats["duties"], "skipped": stats["skipped"],
            "errors": stats["errors"][:10]}


@app.post("/versions/{version_id}/activate")
def activate(version_id: int, user=Depends(require("admin"))) -> dict:
    """تفعيل إصدار يبدّل التعريفة الحيّة (يتطلّب admin) | activate an edition (admin)."""
    conn = get_conn()
    try:
        exists = conn.execute("SELECT 1 FROM tariff_version WHERE id=?", (version_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "الإصدار غير موجود")
        excel_loader.activate_version(conn, version_id)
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
