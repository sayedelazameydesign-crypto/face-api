# منصة نشر منشورات المتجر إلى صفحة فيسبوك (Store Facebook Publisher)

> هذا مكوّن النشر داخل monorepo العزامي. دليل بنية المستودع والمتجر في [README الجذري](../README.md).

مشروع جاهز للربط بين منشورات متجرك وصفحة **Facebook** مع **بوابة موافقة صريحة قبل النشر التلقائي**، ويدعم مسارين:

1. **OnePost عبر RapidAPI** — عبر خدمة OnePost مع موافقة يدوية قبل النشر.
2. **Meta Pages API** — الربط الرسمي المباشر عبر Meta Graph API.

كما يدعم وضع **محاكاة آمن (Dry-Run / Mock)** لاختبار الدورة كاملة (إنشاء → مراجعة → موافقة → نشر) قبل تفعيل النشر الفعلي.

## المزايا

- **فصل صارف بين التجهيز والنشر:** لا يُنشر أي محتوى إلا بعد موافقة صريحة (`pending_approval` → `approved` → `published`).
- **مصادقة إلزامية على عمليات الكتابة:** إنشاء/اعتماد/رفض/نشر تتطلب رمز `ADMIN_TOKEN` (رأس `X-Admin-Token` أو `Authorization: Bearer`). بدون الرمز → `401`؛ وبغير ضبطه أصلاً → `503` (آمن افتراضياً).
- **آمن افتراضياً:** `DRY_RUN=true` في وضع التطوير، وكل الأسرار في متغيرات البيئة (`.env`) خارج الكود وخارج Git.
- **تكامل OnePost مطابق للتوثيق الرسمي:** المسار الثلاثي `GET authorized_pages` → `POST posts` (مسودة) → `POST posts/{id}/publish` عبر `onepost1.p.rapidapi.com`.
- **واجهة ويب خفيفة** بالعربية (RTL) لإنشاء المسودات ومراجعة النص والاعتماد أو الرفض أو تنفيذ النشر.
- **API موحد** للاستخدام البرمجي أو الربط لاحقاً بأتمتة متجرك.
- **اختبارات آلية:** بوابة الموافقة، المصادقة، مسار النشر، وأداة تهيئة OnePost المحلية.
- **GitHub Actions CI:** تشغيل الاختبارات تلقائياً عند كل push/PR.

## بنية المشروع

```text
publisher/
├── .env.example
├── requirements.txt
├── README.md
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── onepost_setup.py        # CLI: ربط Facebook عبر OnePost
│   ├── product_import.py       # CLI: استيراد منتجات JSON/CSV → مسودات
│   ├── publishers/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── onepost_rapidapi.py
│   │   └── meta_pages.py
│   ├── main.py
│   └── templates/
│       └── index.html
└── tests/
    ├── test_publisher_flow.py
    ├── test_onepost_flow.py
    ├── test_onepost_setup.py
    └── test_product_import.py
```

## المتطلبات

- Python 3.11+
- اتصال إنترنت (للنشر الفعلي فقط؛ وضع المحاكاة يعمل دون إنترنت)

## خطوات التشغيل محلياً

### 1) تهيئة البيئة وتشغيل الاختبارات

```bash
python -m venv .venv
# على Windows: .venv\Scripts\activate
# على Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # على Linux/macOS: cp .env.example .env
pytest -q
```

### 2) تشغيل الخادم والواجهة

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

ثم افتح [http://127.0.0.1:8000](http://127.0.0.1:8000) لإنشاء المسودات ومراجعة النص والاعتماد قبل النشر.

### 3) تفعيل المصادقة (إلزامي لعمليات الكتابة)

```bash
# وليد رمز إدارة قوي:
python -c "import secrets;print(secrets.token_urlsafe(32))"
# ضع الناتج في .env كـ: ADMIN_TOKEN=...
```

بدون `ADMIN_TOKEN` مضبوط تُرفض عمليات الكتابة بـ `503`، وبوجوده يلزم إرساله في كل طلب كتابة عبر `X-Admin-Token` أو `Authorization: Bearer <token>`.

### 4) تفعيل النشر الفعلي بعد التحقق

- في `.env` اضبط `DRY_RUN=false` **و** `ADMIN_TOKEN` بقيمة قوية.
- إذا اخترت **OnePost عبر RapidAPI**:
  1. جهّز حساب OnePost API ومفتاح RapidAPI، وأنشئ تطبيقاً في Meta for Developers. اتبع [دليل OnePost لتسجيل الدخول عبر Facebook](https://rapidapi.com/onepost/api/onepost1/tutorials/sign-in-with-facebook) وأضف `https://api.getonepost.com/users/auth/facebook/callback` كعنوان OAuth المسموح في تطبيق Meta.
  2. ضع `RAPIDAPI_KEY` و`ONEPOST_SECRET_KEY` و`ONEPOST_FACEBOOK_APP_ID` و`ONEPOST_FACEBOOK_APP_SECRET` في `.env` المحلي فقط. لذلك لا يقتصر الإعداد على المتغيرات الأربع المذكورة سابقاً.
  3. شغّل `python -m app.onepost_setup start-facebook-auth`، ثم افتح الرابط الذي يعرضه البرنامج وسجّل الدخول إلى Facebook بنفسك. لا يفتح CLI الرابط تلقائياً ما لم تضف `--open-browser`.
  4. بعد الموافقة، شغّل `python -m app.onepost_setup list-pages` واختر معرّف صفحة Facebook الظاهر وضعه في `ONEPOST_PAGE_ID`.
  5. أبقِ `DRY_RUN=true` حتى تراجع الإعداد. النشر يتبع: التحقق من الصفحة → إنشاء مسودة → نشرها.
- بيانات `app.onepost.fr` لا تُفترض تلقائياً أنها بيانات OnePost API؛ يستخدم CLI بيانات اعتماد OnePost/RapidAPI المخصصة لهذا الـAPI.
- إذا اخترت **Meta Pages API**: ضع `META_PAGE_ID` و `META_PAGE_ACCESS_TOKEN` بصلاحيات الصفحة المناسبة.

## واجهة API

| الطريقة | المسار | الوصف |
| --- | --- | --- |
| `GET` | `/` | لوحة التحكم (واجهة ويب) |
| `GET` | `/health` | فحص صحة الخدمة ووضع التشغيل وحالة المصادقة |
| `POST` | `/api/posts` | إنشاء مسودة منشور بانتظار الموافقة — **يتطلب مصادقة** |
| `GET` | `/api/posts` | قائمة جميع المنشورات (قراءة فقط) |
| `POST` | `/api/posts/{id}/approve` | اعتماد نص المنشور — **يتطلب مصادقة** |
| `POST` | `/api/posts/{id}/reject` | رفض المنشور — **يتطلب مصادقة** |
| `POST` | `/api/posts/{id}/publish` | تنفيذ النشر — **يتطلب مصادقة وحالة `approved`** |
| `POST` | `/api/posts/generate` | توليد نص منشور من مهارة `SKILL.md` ومسودة `pending_approval` — **يتطلب مصادقة** |

### توليد المنشورات من مهارات «مصنع المهارات»

المستودع يضم مجلد `skills/` (في جذر monorepo) يحوي مهارات قابلة لإعادة الاستخدام
بصيغة `SKILL.md` (اسم/وصف/دور/خطوات/شكل مخرجات/ممنوعات/طلبات اختبار)، وفق منهجية
«مصنع مهارات الذكاء الاصطناعي». الخدمة تقرأ المهارة وتحقنها في LLM لتوليد نص
المنشور، ثم تنشئ **مسودة `pending_approval`** تخضع لبوابة الموافقة نفسها (لا نشر
تلقائي).

```bash
curl -X POST http://127.0.0.1:8000/api/posts/generate \
  -H "X-Admin-Token: $ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "store_name": "العزامي",
    "product_title": "عبوة قهوة مختصة",
    "description": "قهوة عربية فاخرة للضيافة",
    "price": "120",
    "store_url": "https://store.example.com/p/1",
    "skill": "facebook-post-writer"
  }'
```

- المهارة الافتراضية `facebook-post-writer`؛ بدّل `skill` لأي مهارة في `skills/`.
- **وضع المحاكاة الآمن:** إن لم يُضبط `LLM_API_URL`/`LLM_API_KEY` يُرجع التوليد
  قالباً حتمياً دون شبكة (مناسب للاختبارات و`DRY_RUN`)، ويعود إليه تلقائياً عند فشل
  أي استدعاء شبكي.
- اضبط `SKILLS_DIR` (افتراضياً `../skills` عند التشغيل من `publisher/`) لمسار المهارات.

مثال على طلب كتابة:

```bash
curl -X POST http://127.0.0.1:8000/api/posts/1/publish \
  -H "X-Admin-Token: $ADMIN_TOKEN"
```

## نماذج البيانات

```text
ProviderType: onepost_rapidapi | meta_pages
PostStatus:   pending_approval | approved | rejected | published | failed
```

## الأمان وحماية الأسرار

- **المصادقة قبل أي كتابة:** كل من `/api/posts` (إنشاء)، `approve`، `reject`، `publish` محمية بـ `require_admin` — الاعتماد على بوابة الموافقة وحدها لا يكفي لأنها لا تتحقق من هوية المستدعي.
- **آمن افتراضياً:** `ADMIN_TOKEN` فارغ = `503` على كل عمليات الكتابة (لا نشر على الإطلاق)، ومقارنته مقاومة لهجمات التوقيت.
- جميع المفاتيح (`RAPIDAPI_KEY`، `ONEPOST_SECRET_KEY`، `META_PAGE_ACCESS_TOKEN`) تُقرأ من متغيرات البيئة فقط ولا تُطبع في الاستجابات أو تُحفظ في الكود أو المستودع.
- ملف `.env` مُدرج في `.gitignore` ولا يُرفع إلى Git إطلاقاً.
- على GitHub: استخدم **Settings → Secrets and variables → Actions** (GitHub Secrets) عند النشر الآلي، وضع القيم هناك فقط.
- التحقق من المدخلات عبر Pydantic (`HttpUrl` وقيود الأطوال) يمنع الروابط غير الصالحة والنصوص الفارغة.
- بوابة النشر تمنع صراحةً أي محاولة نشر لمسودة في حالة `pending_approval` أو `rejected` (رغم المصادقة).

## رفع المشروع إلى GitHub

```bash
git init
git add .
git commit -m "feat: add store facebook publisher with approval gate and dual providers"
git branch -M main
git remote add origin <رابط_مستودع_GitHub_الخاص_بك>
git push -u origin main
```

## استيراد المنتجات من JSON/CSV (CLI)

تولّد مسودات تلقائياً من ملف منتجات — **دون نشر مباشر**؛ كل صف صالح يصبح مسودة `pending_approval` تخضع لبوابة الموافقة نفسها:

```bash
# من مجلد publisher/
python -m app.product_import products.json --store-name "اسم متجرك"
python -m app.product_import products.csv --store-name "اسم متجرك" --dry-run   # تحقق فقط
python -m app.product_import products.json --store-name "..." --provider meta_pages
```

**صيغة JSON** (يدعم أيضاً `{"products": [...]}` و CSV بنفس الأعمدة):

```json
[
  {
    "product_title": "عبوة قهوة مختصة",
    "description": "قهوة عربية فاخرة للضيافة",
    "price": 120,
    "store_url": "https://example-store.com/p/1",
    "image_url": "https://example-store.com/img/1.jpg",
    "provider": "onepost_rapidapi"
  }
]
```

| الحقل | إلزامي | ملاحظات |
| --- | --- | --- |
| `product_title` | ✅ | اسم المنتج |
| `description` | ✅ | يصبح نص المنشور (+ سطر `السعر:` عند وجود `price`) |
| `store_url` | ✅ | رابط المنتج — يُضاف تلقائياً للرسالة |
| `price` | ❌ | رقم أو نص |
| `image_url` | ❌ | رابط صورة |
| `provider` | ❌ | `onepost_rapidapi` أو `meta_pages` (يتجاوز `DEFAULT_PROVIDER`) |
| `store_name` | ❌ | يُعوَّض بـ `--store-name` |

**قواعد السلوك:**
- الصفوف التالفة (حقل ناقص/رابط غير صالح) **تُتخطى مع تقرير بالصف والسبب** — لا انهيار للملف كله.
- أكواد الخروج: `0` نجاح · `1` خطأ ملف (غير موجود/صيغة/JSON تالف) · `2` استيراد جزئي.
- رسائل الخطأ تعرض **اسم الملف فقط** دون مسارات حساسة.
- `--dry-run` يتحقق دون كتابة أي شيء.

## الاختبارات

```bash
pytest -q
```

الاختبارات الآلية (28) تتحقق من:

1. إنشاء مسودة بحالة `pending_approval` وفشل النشر قبل الموافقة (HTTP 400).
2. نجاح الدورة بعد الموافقة مع معرف نشر محاكاة (`dryrun_onepost_...`).
3. رفض عمليات الكتابة بلا رمز أو برمز خاطئ (401)، وقبول `X-Admin-Token` و`Bearer`.
4. تعطيل الكتابة بـ 503 عند عدم ضبط `ADMIN_TOKEN`.
5. مطابقة مسار OnePost للتوثيق: `authorized_pages` → `posts` → `posts/{id}/publish`.
6. رفض النشر لصفحة غير مفوّضة، وغياب أي شبكة في وضع المحاكاة.
7. قراءة JSON/CSV، تخطي الصفوف التالفة، `dry-run` بلا كتابة، وأكواد خروج CLI، وعدم كشف المسارات الحساسة.

## إمكانيات تطوير لاحقة (اختيارية)

- جدولة النشر (Scheduling) وواجهة مصادقة للمستخدمين.
- ربط مباشر بقاعدة بيانات المتجر (بديل ملفات JSON/CSV).
