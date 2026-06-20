# الخطوط | Fonts

ضع هنا خطًّا عربيًّا احترافيًّا ليُحمَّل محليًّا (دون إنترنت) في الواجهة.
الواجهة تطلب الملفّ `Cairo.woff2`؛ إن لم يوجد تسقط تلقائيًّا على خطّ النظام
(Segoe UI / Tahoma) بلا أيّ خطأ.

## كيف تُضيف خطًّا

1. نزّل خطًّا مرخّصًا للاستخدام التجاري (SIL OFL مثلًا):
   - **Cairo** — https://fonts.google.com/specimen/Cairo
   - **Tajawal** — https://fonts.google.com/specimen/Tajawal
   - **IBM Plex Sans Arabic** — https://fonts.google.com/specimen/IBM+Plex+Sans+Arabic
2. حوّله إلى `woff2` (عبر أداة مثل google-webfonts-helper) وسمِّه `Cairo.woff2`.
3. ضعه في هذا المجلّد: `app/static/fonts/Cairo.woff2`.
4. يُخدَم تلقائيًّا على `/static/fonts/Cairo.woff2` (تركيب StaticFiles في `app/main.py`).

> لتغيير الاسم/العائلة عدّل قاعدة `@font-face` في `app/static/index.html`.
