#!/usr/bin/env python3
"""واجهة سطر الأوامر لمولّد مهارات «مصنع المهارات».

أمثلة:
  # توليد من ملف مُصدَّر من المفكّرة (Markdown/نص):
  python scripts/notebook_to_skills.py notebook_export.md --skills-dir skills

  # معاينة بلا كتابة:
  python scripts/notebook_to_skills.py notebook_export.md --dry-run

  # تمرير نص مباشر:
  python scripts/notebook_to_skills.py --text "$(cat doc.md)" --name my-skill

  # سرد/التحقق من المهارات الموجودة:
  python scripts/notebook_to_skills.py --list
  python scripts/notebook_to_skills.py --check
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_generator import generate_skill, parse_notebook_text

DEFAULT_SKILLS_DIR = "skills"


def _list(skills_dir: str) -> None:
    base = Path(skills_dir)
    if not base.is_dir():
        print(f"(لا يوجد مجلد مهارات في: {skills_dir})")
        return
    names = sorted(p.parent.name for p in base.glob("*/SKILL.md"))
    print(f"المهارات في '{skills_dir}':")
    for n in names:
        print(f"  - {n}")


def _check(skills_dir: str) -> int:
    base = Path(skills_dir)
    if not base.is_dir():
        print(f"خطأ: مجلد المهارات غير موجود: {skills_dir}", file=sys.stderr)
        return 2
    files = list(base.glob("*/SKILL.md"))
    if not files:
        print("لا توجد مهارات للتحقق.")
        return 0
    ok = 0
    for f in files:
        parsed = parse_notebook_text(f.read_text(encoding="utf-8"))
        fields = parsed["fields"]  # type: ignore[assignment]
        name = fields.get("name")  # type: ignore[assignment]
        desc = fields.get("description")  # type: ignore[assignment]
        status = "✓" if (name and desc) else "✗ (ناقص name/description)"
        print(f"  {status} {f.parent.name}")
        ok += 1 if (name and desc) else 0
    print(f"تم التحقق من {len(files)} مهارة؛ {ok} صالحة.")
    return 0 if ok == len(files) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="يولّد ملفات SKILL.md من نصوص المفكرات/المستندات."
    )
    parser.add_argument("source", nargs="?", help="مسار ملف النص/المستند المُصدَّر")
    parser.add_argument("--text", help="نص خام مباشر بدلاً من ملف")
    parser.add_argument("--name", help="تجاوز/تحديد اسم المهارة صراحةً")
    parser.add_argument(
        "--skills-dir", default=DEFAULT_SKILLS_DIR, help="مجلد المهارات (افتراضي: skills)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="اطبع SKILL.md دون كتابته"
    )
    parser.add_argument("--list", action="store_true", help="سرد المهارات الموجودة")
    parser.add_argument("--check", action="store_true", help="تحقق من صحة المهارات الموجودة")
    args = parser.parse_args(argv)

    if args.list:
        _list(args.skills_dir)
        return 0
    if args.check:
        return _check(args.skills_dir)

    if args.text:
        text = args.text
    elif args.source:
        text = Path(args.source).read_text(encoding="utf-8")
    else:
        parser.error("يجب تمرير source أو --text")
        return 2

    try:
        result = generate_skill(
            text, name=args.name, skills_dir=args.skills_dir, dry_run=args.dry_run
        )
    except ValueError as exc:
        print(f"خطأ: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(result)
    else:
        print(f"تم إنشاء المهارة: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
