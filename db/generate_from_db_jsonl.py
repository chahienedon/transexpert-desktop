import json
import random
import sqlite3
# في حال كنت تستخدم PostgreSQL في الإنتاج، قم بإلغاء تعليق السطر التالي وتثبيت psycopg2
# import psycopg2

# =====================================================================
# 1. الأمثلة المرجعية عالية الجودة (المدمجة لضمان جودة المفاهيم والقوانين)
# =====================================================================
CURATED_HIGH_QUALITY_EXAMPLES = [
    {"instruction": "ما هو رمز النظام المنسق HS Code لخوادم الكمبيوتر (Servers)؟", "input": "", "output": "تُصنف خوادم معالجة البيانات (Servers) تحت البند التعريفي 8471.41 من التعريفة الجمركية الجزائرية، وتخضع لحقوق جمركية (DD) بنسبة 5% ورسم على القيمة المضافة (TVA) بنسبة 19%."},
    {"instruction": "شحال جمركة كابلات الريزو الفيبر أوبتيك في الدزاير؟", "input": "", "output": "كابلات الألياف البصرية (Fibre Optic) تُصنف تحت الرمز 8544.70. تخضع لحقوق جمركية (DD) بنسبة 15%، الرسم على القيمة المضافة (TVA) 19%، وتستوجب الحصول على رخصة مسبقة من وزارة البريد والمواصلات السلكية واللاسلكية."},
    {"instruction": "Comment calculer la valeur en douane CIF pour une déclaration en Algérie?", "input": "", "output": "La valeur en douane (CIF) est égale au coût de la marchandise (FOB) additionné aux frais de transport international et d'assurance jusqu'au port ou aéroport de débarquement en Algérie. C'est sur cette assiette que se calculent le DD et la TVA."},
    {"instruction": "هل يمكن إدخال معدات تصوير للمعارض بنظام الإدخال المؤقت؟", "input": "", "output": "نعم، يُسمح بإدخال معدات العرض والتصوير المخصصة للتظاهرات والمعارض الدولية تحت نظام القبول المؤقت (Admission Temporaire) مع تعليق دفع الرسوم الجمركية والضريبية، بشرط تقديم تعهد كتابي بإعادة تصديرها بعد انتهاء المعرض."},
    {"instruction": "ما هو الرسم الداخلي للاستهلاك (TIC) وكيف يُطبق في الجزائر؟", "input": "", "output": "الرسم الداخلي للاستهلاك (TIC - Taxe Intérieure de Consommation) هو ضريبة تُفرض على بعض السلع الفاخرة أو الموجهة استهلاكياً (مثل التبغ، السيارات الفارهة، وبعض الأجهزة الإلكترونية) وتُحسب نسبتها على أساس القيمة CIF زائد الحقوق الجمركية."},
    {"instruction": "Quels sont les avantages douaniers dans le cadre de la ZLECAf en Algérie?", "input": "", "output": "Dans le cadre de la ZLECAf (Zone de Libre-Échange Continentale Africaine), les produits originaires des pays membres bénéficient d'un démantèlement tarifaire progressif pouvant aller jusqu'à l'exonération totale des droits de douane, sous réserve de présenter un certificat d'origine ZLECAf conforme."},
    {"instruction": "واش هما لوراق المطلوبين باش نخرج سلعة مستوردة من البور؟", "input": "", "output": "لإتمام الجمركة وإخراج السلعة من الميناء تحتاج إلى: 1) الفاتورة التجارية الموطنة (Facture domiciliée). 2) سند الشحن (BL). 3) قائمة التعبئة (Packing List). 4) شهادة المنشأ (Certificat d'origine). 5) التصريح الجمركي (D10) المسجل في نظام الجمارك."},
    {"instruction": "ما هو البند التعريفي لبطاريات تخزين الطاقة الشمسية؟", "input": "", "output": "تُصنف بطاريات التخزين (بما فيها بطاريات الليثيوم للأنظمة الشمسية) تحت الفصل 85، الرمز التعريفي 8507.60. تخضع لرسم جمركي (DD) 15% ورسم على القيمة المضافة 19%، مع ضرورة الالتزام بمعايير السلامة عند النقل والتفريغ."},
    {"instruction": "Comment s'effectue le contrôle de conformité aux frontières algériennes?", "input": "", "output": "Le contrôle de conformité est effectué conjointement par les douanes et les services du ministère du Commerce (ou autorités techniques compétentes). Il vise à vérifier la conformité aux normes algériennes (étiquetage, sécurité, qualité) avant la mainlevée."},
    {"instruction": "ماذا يحدث في حال الجمركة بالتصريح الخاطئ للقيمة؟", "input": "", "output": "التصريح الخاطئ بقيمة أقل من القيمة الحقيقية يُصنف كجنحة جمركية وفق قانون الجمارك الجزائري. يؤدي ذلك إلى إعادة التقييم الإجباري وفق قاعدة بيانات الجمارك، فرض غرامات مالية قد تصل إلى ضعف مبلغ التهرب، وحجز البضاعة حتى تسوية الوضعية."},
    {"instruction": "ما هو رمز HS Code لأجهزة التوزيع والشبكات Switches؟", "input": "", "output": "تُصنف موزعات الشبكات (Switches) وأجهزة التوجيه (Routers) تحت البند 8517.62 من جدول التعريفة الجمركية الجزائرية، وتطبق عليها حقوق جمركية بنسبة 5% و TVA بنسبة 19%."},
    {"instruction": "ما هو الفرق بين نظام التصدير النهائي والتصدير المؤقت؟", "input": "", "output": "التصدير النهائي هو خروج البضاعة الجزائرية للبيع الدائم في الخارج مع الاستفادة من الإعفاءات التصديرية. أما التصدير المؤقت فهو إرسال معدات أو بضائع للخارج لغرض التصليح أو العرض مع العودة مجدداً إلى الجزائر دون دفع رسوم استيراد جديدة عند عودتها."},
    {"instruction": "Qu'est-ce que la taxe DAPS et quand est-elle appliquée?", "input": "", "output": "Le DAPS (Droit Additionnel Provisoire de Sauvegarde) est une taxe de protection de la production nationale en Algérie. Elle s'applique aux produits importés ayant un équivalent fabriqué localement, avec des taux variant de 30% à 200% selon la position tarifaire."},
    {"instruction": "كيف أتحقق من نسبة الرسم الجمركي في منصة TRANSEXPERT CHN؟", "input": "", "output": "يمكنك التحقق عبر إدخال اسم المنتج أو كود النظام المنسق (HS Code) في شريط البحث الذكي لمنصة TRANSEXPERT CHN. ستظهر لك البطاقة الجمركية الكاملة شاملة نسبة DD، TVA، DAPS، والشروط التنظيمية المرتبطة بالبند."},
    {"instruction": "ما هي شروط الإعفاء الجمركي الممنوح للأجهزة الطبية؟", "input": "", "output": "تستفيد الأجهزة والمعدات الطبية المستوردة من طرف المؤسسات الاستشفائية أو ضمن برامج الاستثمار المعتمدة من تخفيضات أو إعفاءات في الحقوق الجمركية (DD) والرسم على القيمة المضافة وفق الجداول المحددة سنوياً في قانون المالية."},
    {"instruction": "شحال تخلص TVA على كاميرات المراقبة في الجزائر؟", "input": "", "output": "الرسم على القيمة المضافة (TVA) المطبق على كاميرات المراقبة (HS 8525.89) في الجزائر هو النسبة العادية 19%، وتُحسب بعد إضافة الحقوق الجمركية (DD 15%) إلى القيمة CIF."},
    {"instruction": "Quelles sont les sanctions en cas de fausse déclaration d'espèce tarifaire?", "input": "", "output": "La fausse déclaration d'espèce (mauvais code SH) visant à éluder des droits de douane est sanctionnée par la confiscation des marchandises, une amende fiscale et le rappel des droits compromises conformément au Code des Douanes algérien."},
    {"instruction": "ما هي صلاحية التصريح الجمركي بعد تسليمه؟", "input": "", "output": "التصريح الجمركي المفصل (D10) يجب إتمامه وتسديد الحقوق والرسوم المترتبة عليه في الآجال القانونية المحددة بعد التسجيل، لتفادي إحالة البضاعة إلى الإيداع الجمركي أو فرض غرامات التأخير."},
    {"instruction": "هل يمكن تعديل التصريح الجمركي بعد إرساله في النظام؟", "input": "", "output": "يُسمح بتعديل التصريح الجمركي قبل فحص البضاعة أو قبل إتخاذ قرار المفتش ببدء المعاينة المادية. بعد بدء الفحص لا يُسمح بالتعديل إلا في حالات استثنائية وبموافقة قابض الجمارك."},
    {"instruction": "كيف يساهم الذكاء الاصطناعي TRANSEXPERT CHN في تقليل أخطاء الجمركة؟", "input": "", "output": "يقوم النظام بربط الوصف التجاري الغامض للمنتج مع الكود التعريفي الدقيق (HS Code) بالاعتماد على التشريعات الجزائرية المحدثة، مما يمنع التصريح الخاطئ ويحسب التكلفة الإجمالية (DD, TVA, DAPS) بدقة وحتمية."}
]

# =====================================================================
# 2. قوالب الأسئلة المتنوعة (للتنويع وتفادي الحفظ التلقائي للنموذج)
# =====================================================================
AR_TEMPLATES = [
    "ما هو البند التعريفي والرسوم الجمركية المطبقة على ({name}) في الجزائر؟",
    "شحال جمركة ({name}) وواش هو كود HS Code ديالها؟",
    "أريد استيراد ({name}) إلى الجزائر، ما هي نسبة الرسم الجمركي (DD) وTVA؟",
    "ما هو التصنيف الجمركي لبضاعة: {name}؟",
    "اعطني التفاصيل التعريفية والضريبية الخاصة بـ {name} حسب التعريفة الجزائرية."
]

FR_TEMPLATES = [
    "Quel est le code SH (HS Code) et le taux de droit de douane pour : {name} en Algérie ?",
    "Comment dédouaner ({name}) et quelles sont les taxes applicables (DD/TVA) ?",
    "Quelle est la position tarifaire algérienne pour {name} ?",
    "Donnez-moi la fiche tarifaire complète pour l'importation de : {name}."
]

# =====================================================================
# 3. دالة استخراج البيانات من قاعدة البيانات
# =====================================================================
def fetch_tariff_items_from_db(db_path="customs.db"):
    """
    تقوم هذه الدالة بسحب البنود الجمركية وأسعار الرسوم من قاعدة البيانات.
    تعتمد على ربط tariff_item مع duty_rate و duty_type.
    """
    query = """
    SELECT 
        ti.code AS hs_code,
        COALESCE(ti.description_ar, '') AS desc_ar,
        COALESCE(ti.description_fr, '') AS desc_fr,
        MAX(CASE WHEN dt.code IN ('DD', 'DI') THEN dr.rate_percent END) AS dd_rate,
        MAX(CASE WHEN dt.code = 'TVA' THEN dr.rate_percent END) AS tva_rate
    FROM tariff_item ti
    LEFT JOIN duty_rate dr ON ti.id = dr.tariff_item_id
    LEFT JOIN duty_type dt ON dt.id = dr.duty_type_id
    WHERE ti.is_leaf = 1
    GROUP BY ti.id, ti.code, ti.description_ar, ti.description_fr;
    """
    
    try:
        # الاتصال بقاعدة بيانات SQLite (أو استبداله بـ psycopg2.connect لـ PostgreSQL)
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(query)
        rows = cursor.fetchall()
        conn.close()
        
        items = []
        for row in rows:
            hs_code, desc_ar, desc_fr, dd_rate, tva_rate = row
            # تجاهل البنود التي لا تحتوي على وصف واضح
            if not desc_ar and not desc_fr:
                continue
            items.append({
                "hs_code": hs_code,
                "desc_ar": desc_ar.strip(),
                "desc_fr": desc_fr.strip(),
                "dd_rate": dd_rate if dd_rate is not None else 0.0,
                "tva_rate": tva_rate if tva_rate is not None else 19.0
            })
        return items
    except Exception as e:
        print(f"⚠️ تنبيه: تعذر الاتصال بقاعدة البيانات ({e}). سنستخدم بيانات تجريبية بديلة للاختبار.")
        return get_fallback_mock_items()

def get_fallback_mock_items():
    """بيانات تجريبية تعمل تلقائياً في حال لم يتم العثور على ملف قاعدة البيانات بعد"""
    return [
        {"hs_code": "8525.89.00", "desc_ar": "كاميرات تلفزيونية، كاميرات رقمية وكاميرات تسجيل فيديو", "desc_fr": "Caméras de télévision, appareils photographiques numériques et caméscopes", "dd_rate": 15.0, "tva_rate": 19.0},
        {"hs_code": "8531.10.00", "desc_ar": "أجهزة إنذار ضد السرقة أو الحريق والأجهزة المماثلة", "desc_fr": "Avertisseurs électriques de vol ou d'incendie et appareils similaires", "dd_rate": 15.0, "tva_rate": 19.0},
        {"hs_code": "8471.30.00", "desc_ar": "آلات معالجة معلومات ذاتية الحركة، يقل وزنها عن 10 كغ (كمبيوتر محمول)", "desc_fr": "Machines automatiques de traitement de l'information portatives (< 10 kg)", "dd_rate": 5.0, "tva_rate": 19.0},
        {"hs_code": "8517.62.00", "desc_ar": "آلات وأجهزة لاستقبال أو تحويل أو نقل الصوت أو الصورة (موزعات وشبكات)", "desc_fr": "Machines pour la réception, la conversion et la transmission (Routeurs/Switches)", "dd_rate": 5.0, "tva_rate": 19.0},
        {"hs_code": "8544.70.00", "desc_ar": "كابلات ألياف بصرية", "desc_fr": "Câbles de fibres optiques", "dd_rate": 15.0, "tva_rate": 19.0},
        {"hs_code": "8507.60.00", "desc_ar": "مراكم كهربائية بأيونات الليثيوم (بطاريات الليثيوم)", "desc_fr": "Accumulateurs au lithium-ion", "dd_rate": 15.0, "tva_rate": 19.0},
        {"hs_code": "8528.52.00", "desc_ar": "شاشات عرض قادرة على الاتصال مباشرة بآلات معالجة المعلومات", "desc_fr": "Moniteurs capables de se connecter directement à une machine de traitement de l'information", "dd_rate": 30.0, "tva_rate": 19.0},
    ]

# =====================================================================
# 4. محرك توليد الأسئلة والأجوبة (Dataset Builder)
# =====================================================================
def generate_customs_dataset(db_path="customs.db", target_count=2000, output_file="algeria_customs_dataset.jsonl"):
    print("⏳ جارٍ جلب البيانات الجمركية من الجداول...")
    tariff_items = fetch_tariff_items_from_db(db_path)
    print(f"✅ تم جلب {len(tariff_items)} بند تعريفي بنجاح.")
    
    dataset = []
    
    # 1. إضافة الأمثلة المرجعية عالية الجودة أولاً (مع تكرار خفيف لتعزيز المفاهيم)
    print("📌 إدراج الأمثلة المرجعية عالية الجودة (القوانين والإجراءات)...")
    for example in CURATED_HIGH_QUALITY_EXAMPLES:
        dataset.append(example)
        # نكرر الأمثلة القانونية المفاهيمية مرتين لضمان تشرب النموذج لها أثناء Fine-Tuning
        dataset.append(example)

    # 2. توليد آلاف الأسئلة المشتقة من جداول التعريفة
    print(f"🔄 جارٍ توليد الأسئلة المشتقة للوصول إلى {target_count} مثال...")
    
    while len(dataset) < target_count:
        item = random.choice(tariff_items)
        
        # تحديد اللغة: 75% بالعربية (فصحى وعامية) و 25% بالفرنسية
        lang = random.choices(["ar", "fr"], weights=[0.75, 0.25])[0]
        
        if lang == "ar" and item["desc_ar"]:
            name = item["desc_ar"]
            q = random.choice(AR_TEMPLATES).format(name=name)
            a = (
                f"تُصنف بضاعة ({name}) تحت البند التعريفي الجزائري: HS Code {item['hs_code']}. "
                f"نسب الرسوم المطبقة حالياً هي: "
                f"الحقوق الجمركية (DD) = {int(item['dd_rate']) if item['dd_rate'].is_integer() else item['dd_rate']}%, "
                f"الرسم على القيمة المضافة (TVA) = {int(item['tva_rate']) if item['tva_rate'].is_integer() else item['tva_rate']}%. "
                f"يُنصح دائماً بالتأكد من القيمة المرجعية والقيود التقنية ذات الصلة قبل التصريح الجمركي."
            )
        elif lang == "fr" and item["desc_fr"]:
            name = item["desc_fr"]
            q = random.choice(FR_TEMPLATES).format(name=name)
            a = (
                f"Le produit ({name}) est classé sous la position tarifaire algérienne SH {item['hs_code']}. "
                f"Les droits et taxes applicables sont : "
                f"Droit de Douane (DD) = {int(item['dd_rate']) if item['dd_rate'].is_integer() else item['dd_rate']}%, "
                f"TVA = {int(item['tva_rate']) if item['tva_rate'].is_integer() else item['tva_rate']}%. "
                f"Vérifiez les éventuelles restrictions réglementaires avant le dédouanement."
            )
        else:
            continue
            
        dataset.append({
            "instruction": q,
            "input": "",
            "output": a
        })
    
    # 3. خلط البيانات جيداً لضمان عدم تسلسل الأمثلة حسب الفصل الجمركي
    random.shuffle(dataset)
    
    # 4. تقليص أو ضبط العدد إلى الحد المطلوب بالضبط
    final_dataset = dataset[:target_count]
    
    # 5. الحفظ في ملف JSONL
    print(f"💾 جارٍ حفظ الملف النهائي ({output_file})...")
    with open(output_file, "w", encoding="utf-8") as f:
        for entry in final_dataset:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            
    print(f"🚀 اكتمل بنجاح! تم إنشاء الملف '{output_file}' ويحتوي على {len(final_dataset)} سؤال وجواب جاهز للتدريب.")

# =====================================================================
# التشغيل المباشر
# =====================================================================
if __name__ == "__main__":
    # يمكنك تغيير "customs.db" إلى مسار قاعدة بياناتك، وضبط target_count للعدد الذي تريده (مثلاً 1000، 3000، أو 5000)
    generate_customs_dataset(db_path="customs.db", target_count=2500, output_file="algeria_customs_dataset.jsonl")