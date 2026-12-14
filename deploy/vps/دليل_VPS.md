# دليل نشر TRANSEXPERT على خادم سحابي (VPS) يعمل ٢٤/٧

يشغّل هذا الدليل منصة **TRANSEXPERT** على خادم سحابي يعمل على مدار الساعة —
متاحة من أي مكان عبر نطاقك الخاص برابط `https` آمن، **حتى عند إطفاء جهازك**.

التقنية: حاوية Docker للتطبيق (FastAPI) + خادم **Caddy** الذي يوفّر شهادة
**HTTPS تلقائية ومجانية** (Let's Encrypt). قاعدة بياناتك محفوظة بشكل دائم في
تخزين مستقل (Docker volume). كل شيء يبدأ تلقائيًا عند إعادة تشغيل الخادم.

```
متصفحك  ─HTTPS─►  نطاقك (سجل A → IP الخادم)  ─►  Caddy :443  ─►  التطبيق :8000  ─►  /data (قاعدة دائمة)
```

---

## ما ستحتاجه

1. **خادم VPS** بنظام **Ubuntu 22.04 أو 24.04**، بذاكرة **1 غيغابايت على الأقل**
   (تكفي تمامًا لمستخدم واحد). مزوّدون اقتصاديون: Hetzner، DigitalOcean، Vultr،
   Contabo، OVH — تبدأ الأسعار من ~4–5 دولار/شهر.

2. **نطاق** (مثل `example.com`) مع إمكانية تعديل سجلات DNS الخاصة به.

3. برنامج للاتصال بالخادم: **SSH** (موجود في ويندوز 10/11 عبر PowerShell) أو
   PuTTY، و**SCP/WinSCP** لرفع الملفات.

---

## الخطوات

### الخطوة 1 — أنشئ الخادم

من لوحة مزوّد الـ VPS أنشئ خادمًا بنظام Ubuntu، واحفظ:

- **عنوان IP** العام للخادم.
- بيانات الدخول (يُفضَّل مفتاح SSH؛ وإلا كلمة مرور root).

اتصل به من جهازك:

```bash
ssh root@IP_الخادم
```

### الخطوة 2 — وجّه نطاقك إلى الخادم

في إعدادات DNS لنطاقك، أضِف سجلًّا:

| النوع | الاسم | القيمة |
|------|-------|--------|
| `A` | `app` (أو ما تريد) | `IP_الخادم` |

فيصبح عنوان منصتك `app.example.com`.

> إن كان نطاقك على **Cloudflare**: اجعل السجل **DNS only** (السحابة رمادية، غير
> مُفعَّلة الوكالة) كي يحصل Caddy على شهادة Let's Encrypt مباشرة. يمكن تفعيل
> وكالة Cloudflare لاحقًا إن رغبت.

### الخطوة 3 — ارفع ملفات المشروع إلى الخادم

من جهازك (في مجلد المشروع)، ارفع المجلد كاملًا. مثال بـ SCP:

```bash
scp -r "D:\transexpert" root@IP_الخادم:/opt/transexpert
```

(أو استخدم **WinSCP** بالسحب والإفلات إلى `/opt/transexpert`، أو `git clone` إن
كان مشروعك على مستودع.)

### الخطوة 4 — اضبط الإعداد وشغّل التهيئة

على الخادم:

```bash
cd /opt/transexpert/deploy/vps
cp .env.vps.example .env
nano .env            # ضع DOMAIN=app.example.com (ومفتاح Gemini إن رغبت)
sudo bash bootstrap_vps.sh
```

يقوم السكربت بتثبيت Docker، فتح المنافذ 80/443، ثم بناء المنصة وتشغيلها.

### الخطوة 5 — أنشئ حساب المدير

```bash
docker compose exec app python deploy/create_admin.py
```

أدخل بريدك وكلمة مرور قوية — هذه بيانات دخولك للمنصة.

**تم!** افتح من أي جهاز: `https://app.example.com` وسجّل الدخول.
(قد تستغرق شهادة HTTPS دقيقة عند أول فتح.)

---

## نقل بياناتك الحالية (اختياري)

إن كنت تستخدم نسخة سطح المكتب ولديك عملاء/تصاريح في `agency.sqlite3` وتريد
نقلها:

```bash
# 1) انسخ قاعدتك المحلية إلى الخادم
scp "D:\transexpert\agency.sqlite3" root@IP_الخادم:/tmp/agency.sqlite3
# 2) على الخادم: أوقف التطبيق، ضَع الملف في الـ volume، أعِد التشغيل
cd /opt/transexpert/deploy/vps
docker compose stop app
VOL=$(docker volume ls --format '{{.Name}}' | grep tc_data$)
docker run --rm -v "$VOL":/data -v /tmp:/src alpine sh -c "cp /src/agency.sqlite3 /data/agency.sqlite3"
docker compose start app
```

عندها لن تحتاج الخطوة 5 (المستخدمون موجودون مسبقًا).

---

## التشغيل والصيانة

**كل شيء تلقائي:** الحاويات تعيد التشغيل ذاتيًا (`restart: unless-stopped`)
وتبدأ مع إقلاع الخادم.

| العملية | الأمر (من `deploy/vps`) |
|---|---|
| عرض الحالة | `docker compose ps` |
| متابعة السجلات | `docker compose logs -f` |
| إيقاف | `docker compose down` |
| تشغيل | `docker compose up -d` |
| تحديث بعد تعديل الكود | `docker compose up -d --build` |
| نسخة احتياطية | `bash backup.sh` |
| إضافة مدير آخر | `docker compose exec app python deploy/create_admin.py` |

**النسخ الاحتياطي:** بياناتك في volume باسم `..._tc_data`. `backup.sh` ينشئ ملف
`.tar.gz` مؤرّخًا. انسخه دوريًا إلى مكان آمن خارج الخادم.

**تحديث التعريفة الجمركية:** استبدل `tariff_dz_2024.sqlite3` في المشروع ثم
`docker compose up -d --build`.

---

## الأمان (مفعّل)

- **HTTPS تلقائي** عبر Caddy + Let's Encrypt (تجديد تلقائي).
- **تسجيل دخول إجباري** لكل العمليات؛ لا وصول لمجهول.
- ترويسات أمان (HSTS/CSP)، إخفاء `/docs`، وتحديد محاولات الدخول.
- التطبيق **غير منشور للمضيف** مباشرة — Caddy وحده منفذ الدخول.
- جدار ناري يسمح فقط بـ SSH و80 و443.

**نصائح إضافية موصى بها:**

- استخدم **مفاتيح SSH** بدل كلمة مرور root، وعطّل دخول root بكلمة مرور.
- شغّل التحديثات: `apt update && apt upgrade -y` دوريًا.
- (اختياري) ثبّت `fail2ban` لحماية SSH: `apt install -y fail2ban`.
- استخدم كلمة مرور طويلة وفريدة لحساب المدير.

---

## حل المشكلات

| العرض | الحل |
|---|---|
| المتصفح لا يفتح / لا شهادة | تأكد أن سجل A يشير لـ IP الصحيح وأن 80/443 مفتوحان؛ انتظر انتشار DNS (دقائق–ساعات). راجع `docker compose logs caddy`. |
| `502 Bad Gateway` | التطبيق يُقلع أو تعطّل: `docker compose logs -f app`. |
| «cannot connect to the Docker daemon» | أعد الدخول أو `sudo systemctl start docker`. |
| شهادة Let's Encrypt تفشل | غالبًا DNS لم ينتشر بعد، أو 80 مغلق (Caddy يحتاجه للتحقّق)، أو نطاقك على Cloudflare بوكالة مفعّلة — اجعله DNS only مؤقتًا. |
| نسيت كلمة مرور المدير | أنشئ مديرًا جديدًا: `docker compose exec app python deploy/create_admin.py`. |

---

## ملفات هذا المجلد

| الملف | الوظيفة |
|---|---|
| `Dockerfile` | صورة خادم التطبيق (Python + FastAPI) |
| `docker-compose.yml` | التطبيق + Caddy + التخزين الدائم |
| `Caddyfile` | الوكيل العكسي مع HTTPS تلقائي |
| `.env.vps.example` | نموذج الإعدادات (انسخه إلى `.env`) |
| `bootstrap_vps.sh` | تهيئة الخادم بأمر واحد |
| `backup.sh` | نسخة احتياطية من بيانات الوكالة |

هل تريد أن أضيف **تشغيلًا آليًا للنسخ الاحتياطي** (cron يومي) أو طبقة
**Cloudflare Access**؟ أخبرني.
