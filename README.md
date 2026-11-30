# منصة نشر منشورات المتجر إلى صفحة فيسبوك (Store Facebook Publisher)

مشروع جاهز للربط بين منشورات متجرك وصفحة **Facebook** مع **بوابة موافقة صريحة قبل النشر التلقائي**، ويدعم مسارين:

1. **OnePost عبر RapidAPI** — عبر خدمة OnePost مع موافقة يدوية قبل النشر.
2. **Meta Pages API** — الربط الرسمي المباشر عبر Meta Graph API.

كما يدعم وضع **محاكاة آمن (Dry-Run / Mock)** لاختبار الدورة كاملة (إنشاء → مراجعة → موافقة → نشر) قبل تفعيل النشر الفعلي.

## المزايا

- **فصل صارف بين التجهيز والنشر:** لا يُنشر أي محتوى إلا بعد موافقة صريحة (`pending_approval` → `approved` → `published`).
- **آمن افتراضياً:** `DRY_RUN=true` في وضع التطوير، وكل الأسرار في متغيرات البيئة (`.env`) خارج الكود وخارج Git.
- **واجهة ويب خفيفة** بالعربية (RTL) لإنشاء المسودات ومراجعة النص والاعتماد أو الرفض أو تنفيذ النشر.
- **API موحد** للاستخدام البرمجي أو الربط لاحقاً بأتمتة متجرك.
- **اختبارات آلية** تتحقق من منع النشر قبل الموافقة ومن نجاح الدورة بعد الموافقة.

## بنية المشروع

```text
store-fb-publisher/
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── publishers/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── onepost_rapidapi.py
│   │   └── meta_pages.py
│   ├── main.py
│   └── templates/
│       └── index.html
└── tests/
    └── test_publisher_flow.py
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

### 3) تفعيل النشر الفعلي بعد التحقق

- في `.env` اضبط `DRY_RUN=false`.
- إذا اخترت **OnePost عبر RapidAPI**: ضع `RAPIDAPI_KEY` و `ONEPOST_PAGE_ID` وتأكد من endpoint المنشور وفق اشتراكك الفعلي في RapidAPI.
- إذا اخترت **Meta Pages API**: ضع `META_PAGE_ID` و `META_PAGE_ACCESS_TOKEN` بصلاحيات الصفحة المناسبة.

## واجهة API

| الطريقة | المسار | الوصف |
| --- | --- | --- |
| `GET` | `/` | لوحة التحكم (واجهة ويب) |
| `GET` | `/health` | فحص صحة الخدمة ووضع التشغيل |
| `POST` | `/api/posts` | إنشاء مسودة منشور بانتظار الموافقة |
| `GET` | `/api/posts` | قائمة جميع المنشورات |
| `POST` | `/api/posts/{id}/approve` | اعتماد نص المنشور |
| `POST` | `/api/posts/{id}/reject` | رفض المنشور |
| `POST` | `/api/posts/{id}/publish` | تنفيذ النشر — **يتطلب حالة `approved` فقط** |

## نماذج البيانات

```text
ProviderType: onepost_rapidapi | meta_pages
PostStatus:   pending_approval | approved | rejected | published | failed
```

## الأمان وحماية الأسرار

- جميع المفاتيح (`RAPIDAPI_KEY`، `META_PAGE_ACCESS_TOKEN`) تُقرأ من متغيرات البيئة فقط ولا تُطبع في الاستجابات أو تُحفظ في الكود أو المستودع.
- ملف `.env` مُدرج في `.gitignore` ولا يُرفع إلى Git إطلاقاً.
- على GitHub: استخدم **Settings → Secrets and variables → Actions** (GitHub Secrets) عند النشر الآلي، وضع القيم هناك فقط.
- التحقق من المدخلات عبر Pydantic (`HttpUrl` وقيود الأطوال) يمنع الروابط غير الصالحة والنصوص الفارغة.
- بوابة النشر تمنع صراحةً أي محاولة نشر لمسودة في حالة `pending_approval` أو `rejected`.

## رفع المشروع إلى GitHub

```bash
git init
git add .
git commit -m "feat: add store facebook publisher with approval gate and dual providers"
git branch -M main
git remote add origin <رابط_مستودع_GitHub_الخاص_بك>
git push -u origin main
```

## الاختبارات

```bash
pytest -q
```

الاختبار الأساسي يتحقق من:

1. إنشاء مسودة بحالة `pending_approval`.
2. فشل محاولة النشر قبل الموافقة (HTTP 400).
3. نجاح الدورة بعد الموافقة مع معرف نشر محاكاة (`dryrun_onepost_...`).

## إمكانيات تطوير لاحقة (اختيارية)

- أداة سطر أوامر (CLI) لإنشاء المسودات من الطرفية.
- ربط مباشر ببيانات منتجات المتجر (JSON/CSV أو قاعدة بيانات) لتوليد المسودات تلقائياً.
- جدولة النشر (Scheduling) وواجهة مصادقة للمستخدمين.
