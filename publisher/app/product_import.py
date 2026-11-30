"""استيراد منتجات من JSON/CSV إلى مسودات نشر بانتظار الموافقة.

لا ينشر أي محتوى مباشرة أبداً: كل صف صالح يُنشئ مسودة بحالة
`pending_approval` تخضع لبوابة المصادقة والاعتماد نفسها.

الرسائل تعرض اسم الملف فقط دون مسارات كاملة (حماية المسارات الحساسة).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, ValidationError, field_validator

from app.config import settings
from app.database import PostRepository
from app.models import CreatePostRequest, ProviderType

_REQUIRED_CSV_COLUMNS = ("product_title", "description", "store_url")


class ProductImportError(RuntimeError):
    """خطأ على مستوى الملف — الرسالة آمنة للعرض (اسم الملف فقط)."""


class ProductRow(BaseModel):
    """صف منتج واحد من الملف — مُتحقَّق منه بشكل مستقل."""

    product_title: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=5, max_length=1800)
    store_url: HttpUrl
    price: str | None = None
    image_url: HttpUrl | None = None
    provider: ProviderType | None = None
    store_name: str | None = Field(default=None, min_length=2, max_length=120)
    id: str | None = Field(default=None, max_length=64)

    @field_validator("price", mode="before")
    @classmethod
    def _coerce_price(cls, value: Any) -> str | None:
        """يقبل السعر رقماً أو نصاً ويوحّده نصاً (199.0 → "199")."""
        if value is None:
            return None
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        text = str(value).strip()
        return text or None

    def build_message(self) -> str:
        parts = [self.description.strip()]
        if self.price:
            parts.append(f"السعر: {self.price}")
        return "\n".join(parts)


@dataclass
class ImportReport:
    """نتيجة الاستيراد — آمنة للعرض."""

    imported: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def skipped(self) -> int:
        return len(self.errors)


def _normalize_raw(raw: dict[str, Any]) -> dict[str, Any]:
    """يُزيل القيم الفارغة (مثل أعمدة CSV الفارغة) قبل التحقق."""
    cleaned: dict[str, Any] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        cleaned[key] = value
    return cleaned


def load_products(path: Path) -> list[dict[str, Any]]:
    """يقرأ ملف JSON أو CSV إلى صفوف خام. الأخطاء تذكر اسم الملف فقط."""
    name = path.name
    if not path.is_file():
        raise ProductImportError(f"الملف غير موجود: {name}")

    suffix = path.suffix.lower()
    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProductImportError(f"ملف JSON غير صالح: {name}") from exc
        if isinstance(data, dict):
            data = data.get("products")
        if not isinstance(data, list):
            raise ProductImportError(f"JSON يجب أن يحتوي قائمة منتجات: {name}")
        rows: list[dict[str, Any]] = []
        for index, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                raise ProductImportError(f"الصف {index} ليس كائناً: {name}")
            rows.append(item)
        return rows

    if suffix == ".csv":
        try:
            with path.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if not reader.fieldnames:
                    raise ProductImportError(f"CSV بلا صف عناوين: {name}")
                missing = set(_REQUIRED_CSV_COLUMNS) - set(reader.fieldnames)
                if missing:
                    raise ProductImportError(
                        f"أعمدة ناقصة في {name}: {', '.join(sorted(missing))}"
                    )
                return [
                    {k: v for k, v in row.items() if isinstance(k, str)}
                    for row in reader
                ]
        except UnicodeDecodeError as exc:
            raise ProductImportError(f"تعذّرت قراءة CSV: {name}") from exc

    raise ProductImportError(
        f"صيغة غير مدعومة ({suffix or 'بلا امتداد'}) — استخدم .json أو .csv: {name}"
    )


def _row_error(index: int, exc: ValidationError) -> str:
    issues = []
    for err in exc.errors()[:3]:
        location = ".".join(str(part) for part in err["loc"]) or "?"
        issues.append(f"{location}: {err['msg']}")
    return f"الصف {index}: " + "؛ ".join(issues)


def import_products(
    path: Path,
    repo: PostRepository,
    *,
    default_store_name: str,
    default_provider: ProviderType,
    dry_run: bool = False,
) -> ImportReport:
    """يحوّل صفوف الملف إلى مسودات `pending_approval` (أو يتحقق فقط في dry-run)."""
    rows = load_products(path)
    if not rows:
        raise ProductImportError(f"لا توجد صفوف في الملف: {path.name}")

    report = ImportReport()
    for index, raw in enumerate(rows, start=1):
        try:
            row = ProductRow.model_validate(_normalize_raw(raw))
            request = CreatePostRequest(
                store_name=row.store_name or default_store_name,
                product_title=row.product_title,
                message=row.build_message(),
                store_url=row.store_url,
                image_url=row.image_url,
                provider=row.provider or default_provider,
            )
        except ValidationError as exc:
            report.errors.append(_row_error(index, exc))
            continue
        if not dry_run:
            repo.create_draft(request)
        report.imported += 1
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="product_import",
        description=(
            "استيراد منتجات JSON/CSV إلى مسودات نشر بانتظار الموافقة "
            "(لا ينشر مباشرة)."
        ),
    )
    parser.add_argument("file", help="ملف .json أو .csv")
    parser.add_argument(
        "--store-name",
        default="",
        help="اسم المتجر الافتراضي لصفوف لا تحوي store_name",
    )
    parser.add_argument(
        "--provider",
        choices=[provider.value for provider in ProviderType],
        default=None,
        help="مزود افتراضي (يتجاوز DEFAULT_PROVIDER)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="تحقق من الصفوف دون حفظ أي مسودة",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    try:
        default_provider = (
            ProviderType(args.provider)
            if args.provider
            else ProviderType(settings.default_provider)
        )
    except ValueError:
        print("خطأ: DEFAULT_PROVIDER غير صالح في إعدادات البيئة.", file=sys.stderr)
        return 1

    path = Path(args.file)
    try:
        repo = PostRepository(settings.database_url)
        report = import_products(
            path,
            repo,
            default_store_name=args.store_name.strip(),
            default_provider=default_provider,
            dry_run=args.dry_run,
        )
    except ProductImportError as exc:
        print(f"خطأ: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[تجربة] صفوف صالحة: {report.imported} — لن تُحفظ مسودات (dry-run).")
    else:
        print(f"✓ حُفظت {report.imported} مسودة بانتظار الموافقة.")
    for error in report.errors:
        print(f"  ✗ {error}")
    if report.errors:
        total = report.imported + report.skipped
        print(f"تم تخطي {report.skipped} صف من {total}.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
