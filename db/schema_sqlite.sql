-- ============================================================================
--  Transit Cadet — مخطط SQLite للنموذج التجريبي | prototype schema (SQLite)
--
--  نسخة مبسّطة وفيّة من مخطط الإنتاج (db/schema_postgres.sql) تعمل بلا خادم.
--  ما حُذف للتبسيط: أعمدة المتجهات (البحث الدلالي) وtsvector، وجداول
--  التراكم/العضوية المؤرَّخة/الحجر الصحي للمقاطع. ما بقي يطابق الإنتاج اسمًا
--  وبنيةً — بما فيه نموذج الإجراءات التفضيلية (preference_measure) الذي يميّز
--  الحالات الثلاث: 0% ≠ مستثنى ≠ لا إجراء.
-- ============================================================================
PRAGMA foreign_keys = ON;

CREATE TABLE tariff_version (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT NOT NULL UNIQUE,
    country         TEXT NOT NULL,
    title           TEXT,
    hs_edition      TEXT,
    edition_year    INTEGER,
    status          TEXT NOT NULL DEFAULT 'draft',        -- draft|active|archived
    effective_from  TEXT,
    effective_to    TEXT,
    activated_at    TEXT,
    source_note     TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE source_document (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER REFERENCES tariff_version(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    file_type       TEXT,
    sha256          TEXT,
    page_count      INTEGER,
    language        TEXT,
    uploaded_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE hs_chapter (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    code            TEXT NOT NULL,
    title_ar        TEXT,
    title_fr        TEXT,
    chapter_notes   TEXT,
    source_page     INTEGER,
    UNIQUE (version_id, code)
);

CREATE TABLE hs_heading (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    chapter_id      INTEGER REFERENCES hs_chapter(id) ON DELETE CASCADE,
    code            TEXT NOT NULL,
    title_ar        TEXT,
    title_fr        TEXT,
    source_page     INTEGER,
    UNIQUE (version_id, code)
);

CREATE TABLE geographical_area (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    area_type       TEXT NOT NULL,                        -- country|bloc
    iso_code        TEXT,
    code            TEXT UNIQUE,
    name_ar         TEXT,
    name_fr         TEXT
);

CREATE TABLE trade_agreement (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT NOT NULL UNIQUE,
    name_ar         TEXT,
    name_fr         TEXT,
    agreement_type  TEXT,
    direction       TEXT,
    in_force_from   TEXT,
    in_force_to     TEXT,
    notes           TEXT
);

CREATE TABLE tariff_item (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    heading_id      INTEGER REFERENCES hs_heading(id) ON DELETE SET NULL,
    parent_id       INTEGER REFERENCES tariff_item(id) ON DELETE SET NULL,
    code            TEXT NOT NULL,
    check_key       TEXT,                                 -- قيمة معتمَة منقولة، لا تُحسب
    chapter_code    TEXT NOT NULL,
    heading_code    TEXT NOT NULL,
    hs6             TEXT NOT NULL,
    description_ar  TEXT,
    description_fr  TEXT,
    unit_qty        TEXT,
    supplementary_unit TEXT,
    is_leaf         INTEGER NOT NULL DEFAULT 1,
    search_text     TEXT,
    source_page     INTEGER,
    source_ref      TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (version_id, code)
);
CREATE INDEX ix_item_chapter ON tariff_item (version_id, chapter_code);
CREATE INDEX ix_item_heading ON tariff_item (version_id, heading_code);
CREATE INDEX ix_item_code    ON tariff_item (version_id, code);

CREATE TABLE product_alias (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  INTEGER NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    alias           TEXT NOT NULL,
    alias_norm      TEXT NOT NULL,
    lang            TEXT,
    alias_type      TEXT,
    source          TEXT
);
CREATE INDEX ix_alias_norm ON product_alias (alias_norm);
CREATE INDEX ix_alias_item ON product_alias (tariff_item_id);

CREATE TABLE duty_type (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name_ar     TEXT,
    name_fr     TEXT,
    description TEXT
);

-- الرسوم المحلية فقط (الوعاء + ترتيب الاحتساب) | domestic levies only
CREATE TABLE duty_rate (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  INTEGER NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    duty_type_id    INTEGER NOT NULL REFERENCES duty_type(id),
    rate_type       TEXT,                                 -- ad_valorem|specific|compound
    rate_percent    REAL,
    rate_specific   REAL,
    currency        TEXT,
    per_unit        TEXT,
    assiette_base   TEXT,
    cascade_order   INTEGER,
    valid_from      TEXT,
    valid_to        TEXT,
    notes           TEXT,
    legal_reference TEXT,
    source_page     INTEGER
);
CREATE INDEX ix_duty_item ON duty_rate (tariff_item_id, version_id);

-- الإجراءات التفضيلية (سلعة × منطقة × اتفاقية × فترة) | preferential measures
CREATE TABLE preference_measure (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  INTEGER REFERENCES tariff_item(id) ON DELETE CASCADE,
    origin_area_id  INTEGER NOT NULL REFERENCES geographical_area(id) ON DELETE CASCADE,
    agreement_id    INTEGER NOT NULL REFERENCES trade_agreement(id) ON DELETE CASCADE,
    measure_type    TEXT NOT NULL,                        -- mfn|tariff_preference
                                                          --  |preferential_quota|exclusion_negative_list
    rate_type       TEXT,
    rate_value      REAL,
    rate_currency   TEXT,
    rate_unit       TEXT,
    phase_down_year INTEGER,
    precedence      INTEGER,
    valid_from      TEXT,
    valid_to        TEXT,
    legal_base      TEXT,
    source_page     INTEGER
);
CREATE INDEX ix_pref_item   ON preference_measure (tariff_item_id, version_id);
CREATE INDEX ix_pref_origin ON preference_measure (origin_area_id, agreement_id);

CREATE TABLE measure_condition (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    preference_measure_id INTEGER NOT NULL REFERENCES preference_measure(id) ON DELETE CASCADE,
    condition_type  TEXT NOT NULL,
    document_code   TEXT
);
CREATE INDEX ix_cond_measure ON measure_condition (preference_measure_id);

CREATE TABLE restriction (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  INTEGER NOT NULL REFERENCES tariff_item(id) ON DELETE CASCADE,
    direction       TEXT NOT NULL,
    kind            TEXT NOT NULL,
    authority       TEXT,
    description_ar  TEXT,
    description_fr  TEXT,
    legal_reference TEXT,
    source_page     INTEGER
);
CREATE INDEX ix_restr_item ON restriction (tariff_item_id, version_id);

CREATE TABLE legal_note (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    version_id      INTEGER NOT NULL REFERENCES tariff_version(id) ON DELETE CASCADE,
    scope           TEXT NOT NULL,
    ref_code        TEXT,
    note_number     TEXT,
    note_ar         TEXT,
    note_fr         TEXT,
    legal_reference TEXT,
    source_article  TEXT,
    source_page     INTEGER
);
CREATE INDEX ix_note_ref ON legal_note (version_id, scope, ref_code);

-- مقاطع RAG بلا متجه (البحث الدلالي معطّل في النموذج) | no vector column here
CREATE TABLE rag_chunk (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id     INTEGER NOT NULL REFERENCES source_document(id) ON DELETE CASCADE,
    version_id      INTEGER REFERENCES tariff_version(id) ON DELETE CASCADE,
    tariff_item_id  INTEGER REFERENCES tariff_item(id) ON DELETE SET NULL,
    chunk_index     INTEGER NOT NULL,
    content         TEXT NOT NULL,
    content_norm    TEXT,
    content_lang    TEXT,
    page_number     INTEGER NOT NULL,
    page_range      TEXT,
    article_ref     TEXT,
    metadata        TEXT
);
CREATE INDEX ix_chunk_doc ON rag_chunk (document_id, page_number);

CREATE TABLE audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id        INTEGER,
    action          TEXT NOT NULL,
    entity_table    TEXT,
    entity_id       INTEGER,
    version_id      INTEGER REFERENCES tariff_version(id) ON DELETE SET NULL,
    note            TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- منظور مسطّح للقراءة (راحة) | flat read-view: HS code + duty + VAT + regs + date.
-- يعرض الحقول الستة المطلوبة دون خسارة النموذج الغني (الأوعية/التدرّج/الحالات الثلاث
-- تبقى في duty_rate/preference_measure). للإصدار النشط فقط: ... WHERE active=1.
CREATE VIEW IF NOT EXISTS v_tariff_flat AS
SELECT
    ti.version_id,
    ti.code                                          AS hs_code,
    ti.check_key                                     AS cle,
    COALESCE(ti.description_ar, ti.description_fr)    AS product_desc,
    -- الرسم الجمركي: تقبل DD (محمّل PDF) و DI (محمّل Excel/البذرة) | accept both duty codes
    (SELECT dr.rate_percent FROM duty_rate dr JOIN duty_type dt ON dt.id = dr.duty_type_id
       WHERE dr.tariff_item_id = ti.id AND dt.code IN ('DD','DI')  LIMIT 1)  AS customs_duty,
    (SELECT dr.rate_percent FROM duty_rate dr JOIN duty_type dt ON dt.id = dr.duty_type_id
       WHERE dr.tariff_item_id = ti.id AND dt.code = 'TVA' LIMIT 1)  AS vat_rate,
    (SELECT GROUP_CONCAT(r.description_ar, ' | ') FROM restriction r
       WHERE r.tariff_item_id = ti.id)               AS regulations,
    ti.source_page                                   AS source_page,
    tv.effective_from                                AS last_updated,
    (tv.status = 'active')                           AS is_active
FROM tariff_item ti
JOIN tariff_version tv ON tv.id = ti.version_id;
