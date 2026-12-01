"""محمّل مهارات «مصنع المهارات» (SKILL.md).

يحلّل ملف SKILL.md (frontmatter بصيغة YAML مبسّطة + جسم) ويبني prompt نظام
مركّباً يُحقن في طلبات LLM. التحليل خالٍ من الاعتماديات الخارجية ليبقى خفيفاً
ومتوافقاً مع بيئة النشر الحالية.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class Skill:
    name: str
    description: str
    role: str = ""
    steps: List[str] = field(default_factory=list)
    output: str = ""
    prohibitions: List[str] = field(default_factory=list)
    tests: List[str] = field(default_factory=list)
    body: str = ""

    def build_system_prompt(self, extras: str = "") -> str:
        """يجمع حقول المهارة في نص prompt نظام جاهز للحقن في LLM."""
        lines: List[str] = []
        if self.role:
            lines.append(f"الدور: {self.role}")
        lines.append(f"المهمة: {self.description}")
        if self.steps:
            lines.append("الخطوات المتسلسلة:")
            lines.extend(f"  {i}. {s}" for i, s in enumerate(self.steps, 1))
        if self.output:
            lines.append(f"شكل المخرجات المطلوب: {self.output}")
        if self.prohibitions:
            lines.append("الممنوعات:")
            lines.extend(f"  - {p}" for p in self.prohibitions)
        if extras:
            lines.append(extras)
        lines.append("=== تعليمات المهارة التفصيلية ===")
        lines.append(self.body.strip())
        return "\n".join(lines)


def _parse_frontmatter(text: str) -> tuple[Dict[str, object], str]:
    """يوزّع frontmatter محصوراً بين --- و--- ويعيد (الحقول، الجسم).

    يدعم القيم الأحادية ``مفتاح: قيمة`` والقوائم ``مفتاح:`` متبوعة بأسطر
    مجهّزة ``- `` (بمسافة بادئة). لا يعتمد على PyYAML.
    """
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return {}, text.strip()

    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text.strip()
    fm_text, body = parts[1], parts[2].lstrip("\n")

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
    return data, body


def parse_skill_file(path) -> Skill:
    text = Path(path).read_text(encoding="utf-8")
    fm, body = _parse_frontmatter(text)
    _as_list = lambda v: v if isinstance(v, list) else []  # noqa: E731
    return Skill(
        name=str(fm.get("name", Path(path).parent.name)),
        description=str(fm.get("description", "")),
        role=str(fm.get("role", "")),
        steps=_as_list(fm.get("steps")),
        output=str(fm.get("output", "")),
        prohibitions=_as_list(fm.get("prohibitions")),
        tests=_as_list(fm.get("tests")),
        body=body,
    )


def list_skills(skills_dir: str) -> List[str]:
    base = Path(skills_dir)
    if not base.is_dir():
        return []
    return sorted(p.parent.name for p in base.glob("*/SKILL.md"))


def load_skill(name: str, skills_dir: str) -> Skill:
    path = Path(skills_dir) / name / "SKILL.md"
    if not path.is_file():
        raise FileNotFoundError(
            f"المهارة '{name}' غير موجودة في {skills_dir} (توقّع: {path})"
        )
    return parse_skill_file(path)
