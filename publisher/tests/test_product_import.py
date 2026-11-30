"""اختبارات استيراد المنتجات JSON/CSV → مسودات pending_approval."""
import json

import pytest

from app.database import PostRepository
from app.models import PostStatus, ProviderType
from app.product_import import (
    ProductImportError,
    import_products,
    load_products,
    main,
)

VALID_ROWS = [
    {
        "product_title": "تيشيرت قطن",
        "description": "تيشيرت قطن بجودة عالية",
        "price": 199,
        "store_url": "https://example.com/p/1",
        "image_url": "https://example.com/img/1.jpg",
    },
    {
        "product_title": "حذاء رياضي",
        "description": "حذاء رياضي مريح للجري",
        "price": "299.50",
        "store_url": "https://example.com/p/2",
        "provider": "meta_pages",
    },
]


def _write_json(tmp_path, rows, name="products.json"):
    path = tmp_path / name
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return path


def _repo(tmp_path):
    return PostRepository(str(tmp_path / "import.db"))


# ---------- القارئ ----------

def test_load_json_list(tmp_path):
    path = _write_json(tmp_path, VALID_ROWS)
    rows = load_products(path)
    assert len(rows) == 2
    assert rows[0]["product_title"] == "تيشيرت قطن"


def test_load_json_wrapped_products_key(tmp_path):
    path = _write_json(tmp_path, {"products": VALID_ROWS})
    assert len(load_products(path)) == 2


def test_load_csv(tmp_path):
    path = tmp_path / "products.csv"
    path.write_text(
        "product_title,description,price,store_url\n"
        "كتاب,كتاب تعليمي ممتع,50,https://example.com/p/9\n",
        encoding="utf-8",
    )
    rows = load_products(path)
    assert len(rows) == 1
    assert rows[0]["product_title"] == "كتاب"


def test_missing_file_raises_safe_error(tmp_path):
    with pytest.raises(ProductImportError, match="غير موجود"):
        load_products(tmp_path / "nope.json")


def test_corrupt_json_raises_safe_error(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ProductImportError, match="غير صالح"):
        load_products(path)


def test_unsupported_extension(tmp_path):
    path = tmp_path / "products.txt"
    path.write_text("whatever", encoding="utf-8")
    with pytest.raises(ProductImportError, match="صيغة غير مدعومة"):
        load_products(path)


def test_csv_missing_required_columns(tmp_path):
    path = tmp_path / "products.csv"
    path.write_text("title,price\nfoo,1\n", encoding="utf-8")
    with pytest.raises(ProductImportError, match="أعمدة ناقصة"):
        load_products(path)


def test_error_message_exposes_filename_not_full_path(tmp_path):
    """الأخطاء تذكر اسم الملف فقط — لا مسار كامل حساس."""
    missing = tmp_path / "secret_dir" / "products.json"
    with pytest.raises(ProductImportError) as exc_info:
        load_products(missing)
    message = str(exc_info.value)
    assert "products.json" in message
    assert str(tmp_path) not in message


# ---------- الاستيراد ----------

def test_import_creates_pending_drafts(tmp_path):
    path = _write_json(tmp_path, VALID_ROWS)
    repo = _repo(tmp_path)
    report = import_products(
        path, repo,
        default_store_name="متجر الاختبار",
        default_provider=ProviderType.ONEPOST_RAPIDAPI,
    )
    assert report.imported == 2
    assert report.errors == []

    posts = repo.list_posts()
    assert len(posts) == 2
    assert all(p.status == PostStatus.PENDING_APPROVAL for p in posts)
    # الصف الأول: السعر رقم → نص في الرسالة
    first = next(p for p in posts if p.product_title == "تيشيرت قطن")
    assert "السعر: 199" in first.message
    assert "https://example.com/p/1" in first.message
    assert first.provider == ProviderType.ONEPOST_RAPIDAPI
    # الصف الثاني: provider محدد في الملف يتجاوز الافتراضي
    second = next(p for p in posts if p.product_title == "حذاء رياضي")
    assert second.provider == ProviderType.META_PAGES


def test_dry_run_saves_nothing(tmp_path):
    path = _write_json(tmp_path, VALID_ROWS)
    repo = _repo(tmp_path)
    report = import_products(
        path, repo,
        default_store_name="متجر الاختبار",
        default_provider=ProviderType.ONEPOST_RAPIDAPI,
        dry_run=True,
    )
    assert report.imported == 2
    assert repo.list_posts() == []


def test_invalid_rows_skipped_valid_imported(tmp_path):
    rows = [
        VALID_ROWS[0],
        {"product_title": "ناقص", "description": "صف بلا رابط"},  # store_url ناقص
        {"product_title": "سيئ", "description": "رابط غير صالح", "store_url": "not-a-url"},
    ]
    path = _write_json(tmp_path, rows)
    repo = _repo(tmp_path)
    report = import_products(
        path, repo,
        default_store_name="متجر الاختبار",
        default_provider=ProviderType.ONEPOST_RAPIDAPI,
    )
    assert report.imported == 1
    assert report.skipped == 2
    assert "الصف 2" in report.errors[0]
    assert "الصف 3" in report.errors[1]
    assert len(repo.list_posts()) == 1


def test_empty_file_raises(tmp_path):
    path = _write_json(tmp_path, [])
    with pytest.raises(ProductImportError, match="لا توجد صفوف"):
        import_products(
            path, _repo(tmp_path),
            default_store_name="متجر",
            default_provider=ProviderType.ONEPOST_RAPIDAPI,
        )


def test_missing_store_name_anywhere_skips_row(tmp_path):
    """بدون store_name في الصف ولا في --store-name → تخطي الصف لا انهيار."""
    path = _write_json(tmp_path, [VALID_ROWS[0]])
    repo = _repo(tmp_path)
    report = import_products(
        path, repo,
        default_store_name="",
        default_provider=ProviderType.ONEPOST_RAPIDAPI,
    )
    assert report.imported == 0
    assert report.skipped == 1
    assert repo.list_posts() == []


# ---------- CLI ----------

def test_cli_success_exit_zero(tmp_path, monkeypatch, capsys):
    path = _write_json(tmp_path, VALID_ROWS)
    monkeypatch.setattr(
        "app.product_import.settings.database_url",
        f"sqlite:///{tmp_path / 'cli.db'}",
    )
    exit_code = main([str(path), "--store-name", "متجر CLI"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "2" in out and "مسودة" in out


def test_cli_partial_failure_exit_two(tmp_path, monkeypatch, capsys):
    rows = [VALID_ROWS[0], {"product_title": "ناقص", "description": "بلا رابط"}]
    path = _write_json(tmp_path, rows)
    monkeypatch.setattr(
        "app.product_import.settings.database_url",
        f"sqlite:///{tmp_path / 'cli.db'}",
    )
    exit_code = main([str(path), "--store-name", "متجر CLI"])
    assert exit_code == 2
    assert "الصف 2" in capsys.readouterr().out


def test_cli_file_error_exit_one(tmp_path, monkeypatch, capsys):
    path = tmp_path / "missing.json"
    monkeypatch.setattr(
        "app.product_import.settings.database_url",
        f"sqlite:///{tmp_path / 'cli.db'}",
    )
    exit_code = main([str(path), "--store-name", "متجر"])
    assert exit_code == 1
    assert "غير موجود" in capsys.readouterr().err


def test_cli_dry_run_exit_zero(tmp_path, monkeypatch, capsys):
    path = _write_json(tmp_path, VALID_ROWS)
    db = tmp_path / "cli.db"
    monkeypatch.setattr("app.product_import.settings.database_url", f"sqlite:///{db}")
    exit_code = main([str(path), "--store-name", "متجر", "--dry-run"])
    assert exit_code == 0
    assert "dry-run" in capsys.readouterr().out
    # لا قاعدة بيانات منشورة في dry-run ما لم يكن موجوداً أصلاً
    if db.exists():
        repo = PostRepository(str(db))
        assert repo.list_posts() == []
