# ============================================================
#  TRANSEXPERT — صورة خادم الويب (VPS) | production web image
#  يبني خادم FastAPI جاهزًا للإنتاج. قاعدة الوكالة تُحفظ في /data (volume).
#  سياق البناء = جذر المستودع | build context = repo root.
# ============================================================
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PRODUCTION=1 \
    SECURITY_HEADERS=1 \
    ENABLE_DOCS=0 \
    AGENCY_DB=/data/agency.sqlite3

WORKDIR /app

# أدوات نظام صغيرة (tini لإدارة الإشارات، curl للفحص الصحي)
RUN apt-get update \
 && apt-get install -y --no-install-recommends tini curl \
 && rm -rf /var/lib/apt/lists/*

# المتطلبات أولًا (طبقة مخبّأة) | dependencies layer
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# كود التطبيق + التعريفة (للقراءة) + سكربت إنشاء المدير
COPY app ./app
COPY db ./db
COPY tariff_dz_2024.sqlite3 ./tariff_dz_2024.sqlite3
COPY deploy/create_admin.py ./deploy/create_admin.py

# مستخدم غير جذر + مجلد بيانات قابل للكتابة | non-root + writable data dir
RUN mkdir -p /data /app/uploads \
 && useradd -m appuser \
 && chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/info || exit 1

ENTRYPOINT ["tini","--"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1"]
