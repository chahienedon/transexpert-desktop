"""Transit Cadet — نظام إدارة التعريفة الجمركية الذكي.

Smart customs tariff management system for import/export agencies.

Package layout / بنية الحزمة:
    app.normalize   -> تطبيع النصوص (عربي/فرنسي)  | text normalization
    app.hs_code     -> تحليل أكواد HS ومفتاح التحقق | HS code parsing + check key
    app.search      -> محرك البحث الهجين            | hybrid search engine
    app.config      -> الإعدادات                     | settings
    app.ingestion   -> استيراد PDF/Excel             | data ingestion (RAG)
    app.main        -> واجهة FastAPI                  | REST API
"""

__version__ = "0.1.0"
