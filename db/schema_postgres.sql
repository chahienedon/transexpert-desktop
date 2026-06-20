-- ============================================================================
--  Transit Cadet — مخطط قاعدة بيانات التعريفة الجمركية (الإنتاج)
--  Production PostgreSQL schema for the customs tariff system.
--
--  ثلاثة ثوابت لا يجوز كسرها (invariants — protect in code review):
--   1) العمود الفقري للإصدارات (tariff_version): كل بيانات التعريفة مرتبطة
--      بإصدار، فتُحمَّل طبعة جديدة وتُفعَّل ذرّيًا دون أي نشر/تعديل كود.
--   2) سلسلة عُهدة المصدر: كل صف يحمل source_document_id + source_page (أو
--      legal_reference). لا تُقدَّم معلومة بلا مصدر قابل للمراجعة.
--   3) ثلاث حالات متمايزة للرسم التفضيلي:  0% ≠ مستثنى ≠ لا يوجد إجراء.
--      (preference_measure.measure_type يحفظ التمييز).
--
--  مفتاح التحقق (check_key): يُخزَّن كقيمة معتمَة منقولة حرفيًا من الكتاب
--  الرسمي — لا يُحسب أبدًا (لا توجد خوارزمية WCO؛ التفاصيل اصطلاح وطني غير
--  منشور). انظر app/hs_code.py.
--
--  للتشغيل | run:  psql "$DATABASE_URL" -f db/schema_postgres.sql
--  (أو دع SQLAlchemy/Alembic ينشئ الجداول — انظر app/models.py)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;     -- بحث ضبابي | trigram fuzzy
CREATE EXTENSION IF NOT EXISTS unaccent;    -- إزالة اللكنات الفرنسية
CREATE EXTENSION IF NOT EXISTS vector;      -- pgvector — بحث دلالي | semantic

-- ===== 1) الإصدارات والاستيراد | versioning & ingestion core ================

-- العمود الفقري للتحديث الديناميكي | the dynamic-update activation spine
CREATE TABLE tariff_version (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,                 -- "TN-2026"
    country         TEXT NOT NULL,
    title           TEXT,
    hs_edition      TEXT,                                 -- "HS2017" | "HS2022"
    edition_year    INTEGER,
    status          TEXT NOT NULL DEFAULT 'draft',        -- draft|active|archived
    effective_from  DATE,
    effective_to    DATE,
    activated_at    TIMESTAMPTZ,
    source_note     TEXT,                                 -- مرجع الجريدة الرسمية
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- إصدار واحد فقط نشط | exactly one active edition at any time
CREATE UNIQUE INDEX one_active_version ON tariff_version (status) WHERE status = 'active';

-- الوثائق المرفوعة (جذر كل استشهاد) | uploaded files (provenance root)
CREATE TABLE source_document (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT REFERENCES tariff_version(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    storage_uri     TEXT,                                 -- S3/MinIO أو مسار محلي
    file_type       TEXT,                                 -- pdf|xlsx|csv
    sha256          TEXT UNIQUE,                          -- منع التكرار | dedupe
    page_count      INTEGER,
    language        TEXT,                                 -- ar|fr|mixed
    ingestion_status TEXT DEFAULT 'pending',
    uploaded_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- مهمة استيراد لكل ملف (للمراقبة) | one pipeline run per upload
CREATE TABLE ingestion_job (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id     BIGINT REFERENCES source_document(id) ON DELETE CASCADE,
    version_id      BIGINT REFERENCES tariff_version(id) ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'queued',
    rows_extracted  INTEGER DEFAULT 0,
    chunks_created  INTEGER DEFAULT 0,
    error_text      TEXT,
    started_at      TIMESTAMPTZ,
    finished_at     TIMESTAMPTZ
);

-- ===== 2) الهرم: الأقسام/الفصول/البنود | HS hierarchy =======================

CREATE TABLE hs_section (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    code            TEXT NOT NULL,                        -- "I".."XXI"
    title_ar        TEXT,
    title_fr        TEXT,
    notes           TEXT,
    UNIQUE (version_id, code)
);

CREATE TABLE hs_chapter (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    section_id      BIGINT REFERENCES hs_section(id) ON DELETE SET NULL,
    code            CHAR(2) NOT NULL,                     -- "01".."99"
    title_ar        TEXT,
    title_fr        TEXT,
    chapter_notes   TEXT,
    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_page     INTEGER,
    UNIQUE (version_id, code)
);

CREATE TABLE hs_heading (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    chapter_id      BIGINT NOT NULL REFERENCES hs_chapter(id) ON DELETE CASCADE,
    parent_heading_id BIGINT REFERENCES hs_heading(id) ON DELETE SET NULL,
    code            VARCHAR(6) NOT NULL,                  -- "8517" أو "851712"
    level           SMALLINT,                             -- 4 أو 6
    title_ar        TEXT,
    title_fr        TEXT,
    source_page     INTEGER,
    UNIQUE (version_id, code)
);

-- ===== 3) المناطق الجغرافية والاتفاقيات | geography & agreements ============

-- بلدان وتكتّلات | countries and blocs
CREATE TABLE geographical_area (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    area_type       TEXT NOT NULL,                        -- country|bloc
    iso_code        TEXT,                                 -- ISO 3166 (للبلدان)
    code            TEXT UNIQUE,                          -- معرّف داخلي
    name_ar         TEXT,
    name_fr         TEXT
);

-- عضوية التكتّل مؤرَّخة (انضمام/تعليق ليس تغييرًا في المخطط) | dated membership
CREATE TABLE area_membership (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bloc_id         BIGINT NOT NULL REFERENCES geographical_area(id) ON DELETE CASCADE,
    member_id       BIGINT NOT NULL REFERENCES geographical_area(id) ON DELETE CASCADE,
    valid_from      DATE,
    valid_to        DATE
);
CREATE INDEX ix_membership ON area_membership (bloc_id, member_id, valid_from);

-- قواعد المنشأ قابلة لإعادة الاستخدام | reusable rules of origin
CREATE TABLE rule_of_origin (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name            TEXT NOT NULL,                        -- "PEM" | "GAFTA-40VA" ...
    value_added_pct NUMERIC(6,3),
    change_of_heading BOOLEAN,
    product_specific_rules JSONB,                         -- قواعد خاصة بكل HS6
    notes           TEXT
);

-- الاتفاقية/النظام القانوني | the legal instrument
CREATE TABLE trade_agreement (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,                 -- GAFTA|AGADIR|EU_ASSOC|AFCFTA|MFN...
    name_ar         TEXT,
    name_fr         TEXT,
    agreement_type  TEXT,                                 -- customs_union|reciprocal_fta
                                                          --  |unilateral_preference|mfn_baseline
    direction       TEXT,                                 -- preference_we_apply|preference_we_receive
    rule_of_origin_id BIGINT REFERENCES rule_of_origin(id) ON DELETE SET NULL,
    legal_base      TEXT,
    in_force_from   DATE,
    in_force_to     DATE,
    notes           TEXT
);

-- مصفوفة التراكم المؤرَّخة | dated diagonal-cumulation lookup
CREATE TABLE cumulation_matrix (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_of_origin_id BIGINT REFERENCES rule_of_origin(id) ON DELETE CASCADE,
    partner_a_id    BIGINT REFERENCES geographical_area(id) ON DELETE CASCADE,
    partner_b_id    BIGINT REFERENCES geographical_area(id) ON DELETE CASCADE,
    valid_from      DATE,
    valid_to        DATE
);

-- ===== 4) سطر التعريفة | the tariff line ====================================

CREATE TABLE tariff_item (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    heading_id      BIGINT REFERENCES hs_heading(id) ON DELETE SET NULL,
    parent_id       BIGINT REFERENCES tariff_item(id) ON DELETE SET NULL,

    code            VARCHAR(12) NOT NULL,                 -- الكود الوطني (طوله حسب البلد: تحقّق!)
    check_key       VARCHAR(2),                           -- مفتاح التحقق — قيمة معتمَة منقولة، لا تُحسب
    chapter_code    CHAR(2)  NOT NULL,                    -- مشتق للفهرسة
    heading_code    VARCHAR(6) NOT NULL,
    hs6             CHAR(6)  NOT NULL,                     -- الجزء الدولي WCO

    description_ar  TEXT,
    description_fr  TEXT,
    unit_qty        TEXT,                                 -- UQN — وحدة الكمية التكميلية
    supplementary_unit TEXT,                              -- الوحدة التي يُضرب بها الرسم النوعي
    is_leaf         BOOLEAN NOT NULL DEFAULT TRUE,

    search_text     TEXT,                                 -- نص مطبّع (يملؤه التطبيق)
    search_tsv      TSVECTOR,
    embedding       VECTOR(1024),                         -- BGE-M3 = 1024 (يطابق EMBEDDING_DIM)

    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_page     INTEGER,
    source_ref      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (version_id, code)
);

CREATE FUNCTION tariff_item_tsv() RETURNS trigger AS $$
BEGIN
    -- 'simple' عمدًا: لا نثق بمُجذّر العربية المدمج؛ نعتمد التطبيع المسبق + trgm
    NEW.search_tsv := to_tsvector('simple', coalesce(NEW.search_text, '')) ||
                      to_tsvector('simple', coalesce(NEW.code, ''));
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_tariff_item_tsv
    BEFORE INSERT OR UPDATE OF search_text, code ON tariff_item
    FOR EACH ROW EXECUTE FUNCTION tariff_item_tsv();

CREATE INDEX ix_item_version   ON tariff_item (version_id);
CREATE INDEX ix_item_code      ON tariff_item (version_id, code);
CREATE INDEX ix_item_chapter   ON tariff_item (version_id, chapter_code);
CREATE INDEX ix_item_heading   ON tariff_item (version_id, heading_code);
CREATE INDEX ix_item_tsv       ON tariff_item USING GIN (search_tsv);
CREATE INDEX ix_item_trgm      ON tariff_item USING GIN (search_text gin_trgm_ops);
CREATE INDEX ix_item_embedding ON tariff_item USING hnsw (embedding vector_cosine_ops);

-- مرادفات/أسماء شائعة (تُشغّل البحث بالاسم) | aliases drive product-name search
CREATE TABLE product_alias (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  BIGINT NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    alias           TEXT NOT NULL,
    alias_norm      TEXT NOT NULL,
    lang            TEXT,                                 -- ar|fr|en
    alias_type      TEXT,                                 -- synonym|commercial|misspelling|brand
    source          TEXT
);
CREATE INDEX ix_alias_norm ON product_alias USING GIN (alias_norm gin_trgm_ops);
CREATE INDEX ix_alias_item ON product_alias (tariff_item_id);

-- ===== 5) الرسوم المحلية (سلسلة الضرائب) | domestic levy cascade ============

CREATE TABLE duty_type (
    id          SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,                     -- DI|TVA|DC|TIC|para_fiscal|safeguard
    name_ar     TEXT,
    name_fr     TEXT,
    description TEXT
);

CREATE TABLE duty_rate (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  BIGINT NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    duty_type_id    SMALLINT NOT NULL REFERENCES duty_type(id),

    rate_type       TEXT,                                 -- ad_valorem|specific|compound|alternative
    rate_percent    NUMERIC(7,4),                         -- قيمي (٪)
    rate_specific   NUMERIC(14,4),                        -- نوعي (مبلغ/وحدة)
    currency        TEXT,
    per_unit        TEXT,
    assiette_base   TEXT,                                 -- الوعاء: ما يُحسب عليه الرسم قانونًا
    cascade_order   SMALLINT,                             -- ترتيب الاحتساب في السلسلة

    valid_from      DATE,                                 -- لا يُحدَّث الصف؛ يُستبدل بصف مؤرَّخ جديد
    valid_to        DATE,
    notes           TEXT,
    legal_reference TEXT,
    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_page     INTEGER
);
CREATE INDEX ix_duty_item  ON duty_rate (tariff_item_id, version_id);
CREATE INDEX ix_duty_valid ON duty_rate (valid_from, valid_to);

-- ===== 6) الإجراءات التفضيلية (نمط TARIC) | preferential measures ===========
--  صفّ واحد لكل (سلعة × منطقة منشأ × اتفاقية × فترة).
--  measure_type يحفظ الحالات الثلاث:  tariff_preference (قد يكون 0%) /
--  exclusion_negative_list (مستثنى) / غياب الصف = mfn (لا إجراء تفضيلي).

CREATE TABLE preference_measure (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  BIGINT REFERENCES tariff_item(id) ON DELETE CASCADE,
    hs_code_from    VARCHAR(12),                          -- بديل: مدى أكواد بدل صنف مفرد
    hs_code_to      VARCHAR(12),
    origin_area_id  BIGINT NOT NULL REFERENCES geographical_area(id) ON DELETE CASCADE,
    agreement_id    BIGINT NOT NULL REFERENCES trade_agreement(id) ON DELETE CASCADE,

    measure_type    TEXT NOT NULL,                        -- mfn|tariff_preference
                                                          --  |preferential_quota|exclusion_negative_list
    rate_type       TEXT,                                 -- ad_valorem|specific|compound|formula
    rate_value      NUMERIC(14,4),
    rate_currency   TEXT,
    rate_unit       TEXT,
    phase_down_year INTEGER,                              -- للتفكيك التدريجي
    precedence      SMALLINT,
    valid_from      DATE,
    valid_to        DATE,
    legal_base      TEXT,
    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_page     INTEGER
);
CREATE INDEX ix_pref_item   ON preference_measure (tariff_item_id, version_id);
CREATE INDEX ix_pref_origin ON preference_measure (origin_area_id, agreement_id);
CREATE INDEX ix_pref_valid  ON preference_measure (valid_from, valid_to);

-- شروط الأهلية (إثبات المنشأ...) | eligibility conditions (proof of origin, quota)
CREATE TABLE measure_condition (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    preference_measure_id BIGINT NOT NULL REFERENCES preference_measure(id) ON DELETE CASCADE,
    condition_type  TEXT NOT NULL,                        -- proof_of_origin|quota|licence|end_use
    document_code   TEXT                                  -- EUR.1|EUR-MED|GAFTA_COO|REX...
                                                          --  ملاحظة: A.TR اتحاد جمركي، ليس إثبات منشأ
);
CREATE INDEX ix_cond_measure ON measure_condition (preference_measure_id);

-- ===== 7) القيود والملاحظات القانونية | restrictions & legal notes ==========

CREATE TABLE restriction (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  BIGINT NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    direction       TEXT NOT NULL,                        -- import|export|both
    kind            TEXT NOT NULL,                        -- prohibited|license_required|quota
                                                          --  |sanitary|phytosanitary|technical_norm
                                                          --  |dual_use_strategic|cites|other
    authority       TEXT,
    description_ar  TEXT,
    description_fr  TEXT,
    legal_reference TEXT,
    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_page     INTEGER
);
CREATE INDEX ix_restr_item ON restriction (tariff_item_id, version_id);

CREATE TABLE legal_note (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    scope           TEXT NOT NULL,                        -- section|chapter|heading|item|general
    ref_code        TEXT,                                 -- الكود/المعرّف المرتبط
    note_number     TEXT,
    note_ar         TEXT,
    note_fr         TEXT,
    legal_reference TEXT,
    source_document_id BIGINT REFERENCES source_document(id) ON DELETE SET NULL,
    source_article  TEXT,
    source_page     INTEGER
);
CREATE INDEX ix_note_ref ON legal_note (version_id, scope, ref_code);

-- ===== 8) طبقة RAG | citation-grounded RAG layer ============================
--  عقد العُهدة: page_number إلزامي. أي مقطع بلا مصدر كامل يُرفض إلى
--  chunk_quarantine ولا يُضمَّن ولا يُقدَّم أبدًا.

CREATE TABLE rag_chunk (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id     BIGINT NOT NULL REFERENCES source_document(id) ON DELETE CASCADE,
    version_id      BIGINT NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  BIGINT REFERENCES tariff_item(id) ON DELETE SET NULL,
    chunk_index     INTEGER NOT NULL,
    content         TEXT NOT NULL,
    content_norm    TEXT,
    content_lang    TEXT,
    page_number     INTEGER NOT NULL,                     -- ← إلزامي | provenance contract
    page_range      TEXT,
    section_ref     TEXT,
    chapter_ref     TEXT,
    article_ref     TEXT,
    bbox            JSONB,
    embedding       VECTOR(1024),
    search_tsv      TSVECTOR,
    metadata        JSONB
);
CREATE INDEX ix_chunk_doc       ON rag_chunk (document_id, page_number);
CREATE INDEX ix_chunk_version   ON rag_chunk (version_id);
CREATE INDEX ix_chunk_embedding ON rag_chunk USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ix_chunk_tsv       ON rag_chunk USING GIN (search_tsv);
CREATE INDEX ix_chunk_trgm      ON rag_chunk USING GIN (content_norm gin_trgm_ops);

-- طابور الإصلاح البشري للمقاطع الفاقدة للمصدر | quarantine: no citation -> not served
CREATE TABLE chunk_quarantine (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id     BIGINT REFERENCES source_document(id) ON DELETE CASCADE,
    version_id      BIGINT REFERENCES tariff_version(id) ON DELETE CASCADE,
    chunk_index     INTEGER,
    content         TEXT,
    reject_reason   TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ===== 9) المستخدمون والتدقيق | auth & audit ================================

CREATE TABLE app_user (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email           TEXT UNIQUE NOT NULL,
    display_name    TEXT,
    role            TEXT NOT NULL DEFAULT 'viewer',       -- admin|editor|viewer
    password_hash   TEXT,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id        BIGINT REFERENCES app_user(id) ON DELETE SET NULL,
    action          TEXT NOT NULL,                        -- insert|update|delete|activate_version
    entity_table    TEXT,
    entity_id       BIGINT,
    version_id      BIGINT REFERENCES tariff_version(id) ON DELETE SET NULL,
    diff            JSONB,
    note            TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
