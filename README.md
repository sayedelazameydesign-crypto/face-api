# العزامي للتصميم والطباعة — monorepo

هذا المستودع يجمع مصدر المتجر العربي وخدمة النشر إلى Facebook في مشروع واحد، مع إبقاء كل مكوّن مستقلاً في التشغيل والنشر حتى لا تتداخل اعتماديات Node/Python أو أسرار كل خدمة.

## المكونات

- [`storefront/`](storefront/README.md): متجر التصميم والطباعة؛ React/Vite للواجهة، وExpress/tRPC/Drizzle للخادم، مع حفظ الملفات في تخزين المشروع الخاص والطلبات عبر WhatsApp.
- [`publisher/`](publisher/README.md): API نشر Python/FastAPI إلى Facebook عبر OnePost/RapidAPI أو Meta Pages API. يتضمن بوابة موافقة على المحتوى، مصادقة للإدارة، وأداة CLI محلية لتفويض صفحة OnePost.

## تشغيل المتجر

يتطلب Node.js 22 وpnpm 10.18 وقاعدة MySQL وخدمات Manus التي يعتمد عليها التخزين/المصادقة. ابدأ من:

```bash
cd storefront
pnpm install --frozen-lockfile
cp .env.example .env
pnpm check
pnpm test
pnpm build
pnpm dev
```

املأ إعدادات `.env` محلياً أو عبر مدير أسرار الاستضافة. لا تضع كلمة مرور الإدارة أو مفاتيح Manus أو اتصال قاعدة البيانات في GitHub أو داخل ملفات المصدر. أوامر `pnpm db:migrate` و`pnpm db:push` تتصل بقاعدة بيانات؛ لا تشغّلها على بيانات الإنتاج دون قرار منفصل.

## تشغيل خدمة النشر

يتطلب Python 3.11 أو أحدث. أنشئ البيئة وثبّت الاعتماديات من جذر المستودع، ثم شغّل الخدمة من مجلدها كي تُقرأ إعدادات `.env` المحلية:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r publisher/requirements.txt
cd publisher
cp .env.example .env
pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

لتجهيز تفويض OnePost محلياً، ضع بيانات OnePost/RapidAPI وبيانات تطبيق Meta Developer في `publisher/.env`، ثم نفّذ:

```bash
python -m app.onepost_setup start-facebook-auth
python -m app.onepost_setup list-pages
```

أكمل تسجيل الدخول بنفسك، واختر معرّف صفحة Facebook الظاهر لتعيينه في `ONEPOST_PAGE_ID`. تبدأ الخدمة بوضع محاكاة آمن؛ لا تُفعّل النشر الحقيقي قبل مراجعة المتغيرات وضبط رمز الإدارة.

## CI والأسرار

GitHub Actions يشغّل اختبارات Python وفحوص المتجر (TypeScript، Vitest، وبناء الإنتاج). ملفات `.env` والاعتماديات ومخرجات البناء والسجلات مستثناة عبر `.gitignore`. يحتوي `.env.example` على أسماء المتغيرات وعناصر نائبة فقط، ولا يتضمن أي قيمة سرية.

هذا التوحيد يجمع الشيفرة في مستودع واحد؛ لا يدمج الخدمتين في عملية تشغيل واحدة، ولا ينشر المتجر أو يهيّئ قاعدة بيانات أو أسرار استضافة تلقائياً.
