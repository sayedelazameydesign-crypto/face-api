"""مولّد مهارات «مصنع المهارات» من نصوص المفكرات/المستندات.

يستخرج الحقول الإلزامية السبعة (الاسم، الوصف، الدور، الخطوات، المخرجات،
الممنوعات، طلبات الاختبار) من نص حر أو مستند مُصدَّر، ويحفظها في
``skills/<name>/SKILL.md`` بالصيغة التي يقرؤها محمّل ``publisher/app/skills.py``
بالضبط (frontmatter بمفاتيح قوائم مُجهّزة).

خالٍ من أي اعتماديات خارجية (stdlib فقط). يفهم الصيغتين:
- مفكّرة بعناوين (مثل ``## الوصف``).
- ملف SKILL.md جاهز (frontmatter بين ---).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

# الكلمات المفتاحية المعروفة لكل حقل (عربية/إنجليزية)، تُطابَق بعد تنظيف العنوان.
KNOWN_FIELDS: Dict[str, List[str]] = {
    "name": ["الاسم", "name"],
    "description": ["الوصف", "description"],
    "role": ["الدور", "role"],
    "steps": ["الخطوات", "steps"],
    "output": ["المخرجات", "شكل المخرجات", "output"],
    "prohibitions": ["الممنوعات", "القيود", "prohibitions", "constraints"],
    "tests": ["طلبات الاختبار", "الاختبارات", "tests"],
}


def _norm_heading(line: str) -> str:
    s = line.strip()
    s = re.sub(r"^#{1,6}\s*", "", s)
    s = s.strip().rstrip(":").strip()
    return s


def _match_field(heading: str) -> Optional[str]:
    norm = _norm_heading(heading)
    low = norm.lower()
    for field, keys in KNOWN_FIELDS.items():
        for k in keys:
            kl = k.lower()
            if kl == low or low.startswith(kl + " ") or low.endswith(" " + kl):
                return field
    return None


def _parse_frontmatter_block(fm_text: str) -> Dict[str, object]:
    """يوزّع كتلة frontmatter (بين ---) لحقول عددية وقوائم مُجهّزة."""
    data: Dict[str, object] = {}
    current_list: Optional[str] = None
    for raw in fm_text.splitlines():
        if not raw.strip():
            continue
        if raw[0] in (" ", "\t"):
            item = raw.strip()
            if item.startswith("- "):
                item = item[2:]
            if current_list and isinstance(data.get(current_list), list):
                data[current_list].append(item)  # type: ignore[union-attr]
            continue
        if ":" in raw:
            key, _, val = raw.partition(":")
            key, val = key.strip(), val.strip()
            if val == "":
                current_list = key
                data[key] = []
            else:
                current_list = None
                data[key] = val
    return data


def _split_list_and_scalar(lines: List[str]) -> tuple[Optional[List[str]], Optional[str]]:
    list_items: List[str] = []
    scalar_parts: List[str] = []
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        m = re.match(r"^([-*]|\d+[.)])\s+(.*)$", s)
        if m:
            list_items.append(m.group(2).strip())
        else:
            scalar_parts.append(s)
    if list_items:
        return list_items, None
    if scalar_parts:
        return None, " ".join(scalar_parts)
    return None, None


def parse_notebook_text(text: str) -> Dict[str, object]:
    """يوزّع نص مفكّرة/مستنداً (عناوين أو frontmatter) إلى حقول المهارة."""
    stripped = text.lstrip()
    if stripped.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            fields = _parse_frontmatter_block(parts[1])
            body = parts[2].lstrip("\n").strip()
            return {"fields": fields, "body": body}

    fields: Dict[str, object] = {}
    body_parts: List[str] = []
    current: Optional[str] = None
    buffer: List[str] = []
    title: Optional[str] = None

    def flush() -> None:
        nonlocal current, buffer
        if current is None:
            if buffer:
                body_parts.extend(buffer)
        else:
            items, scalar = _split_list_and_scalar(buffer)
            if isinstance(items, list) and items:
                existing = fields.get(current)
                if isinstance(existing, list):
                    existing.extend(items)
                else:
                    fields[current] = list(items)
            elif scalar is not None:
                fields[current] = scalar
        buffer = []

    for line in text.splitlines():
        field = _match_field(line)
        is_heading = line.strip().startswith("#") or field is not None
        if is_heading:
            flush()
            # عنوان H1 بلا حقل معروف → مرشّح لاسم المهارة
            if field is None and line.strip().startswith("#") and title is None:
                title = _norm_heading(line)
            current = field
            continue
        buffer.append(line)

    flush()

    if "name" not in fields and title:
        fields["name"] = title

    return {
        "fields": fields,
        "body": "\n".join(p.strip() for p in body_parts if p.strip()),
    }


def slugify(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9\u0600-\u06ff]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "untitled-skill"


def render_skill_md(
    fields: Dict[str, object],
    body: str,
    *,
    name_override: Optional[str] = None,
) -> str:
    name = str(fields.get("name") or name_override or "")
    description = str(fields.get("description") or "")
    if not name:
        raise ValueError("تعذّر تحديد اسم المهارة: أضف حقلاً 'الاسم' أو مرّر --name.")
    if not description:
        raise ValueError("تعذّر تحديد وصف المهارة: أضف حقلاً 'الوصف'.")

    lines: List[str] = ["---"]
    lines.append(f"name: {name}")
    lines.append(f"description: {description}")
    if fields.get("role"):
        lines.append(f"role: {fields['role']}")
    for key in ("steps", "prohibitions", "tests"):
        val = fields.get(key)
        if isinstance(val, list) and val:
            lines.append(f"{key}:")
            for item in val:
                lines.append(f"  - {item}")
    if fields.get("output"):
        lines.append(f"output: {fields['output']}")
    lines.append("---")
    if body:
        lines.append("")
        lines.append(body)
    return "\n".join(lines) + "\n"


def generate_skill(
    text: str,
    *,
    name: Optional[str] = None,
    skills_dir: str = "skills",
    dry_run: bool = False,
) -> str:
    """يولّد SKILL.md من نص ويعيد مسار الملف (أو النص إن كان dry_run)."""
    parsed = parse_notebook_text(text)
    fields = parsed["fields"]  # type: ignore[assignment]
    md = render_skill_md(
        fields, parsed["body"], name_override=name  # type: ignore[arg-type]
    )
    if dry_run:
        return md
    skill_name = slugify(str(fields.get("name") or name))
    target = Path(skills_dir) / skill_name / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(md, encoding="utf-8")
    return str(target)
