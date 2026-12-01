import fs from "fs";
import path from "path";

/** مهارة مستخرجة من ملف SKILL.md (منهجية مصنع المهارات). */
export interface Skill {
  name: string;
  description: string;
  role: string;
  steps: string[];
  output: string;
  prohibitions: string[];
  tests: string[];
  body: string;
}

/** مجلد المهارات. افتراضياً جذر المستودع/skills؛ تجاوزه عبر SKILLS_DIR للإنتاج. */
export function skillsDir(): string {
  if (process.env.SKILLS_DIR) return path.resolve(process.env.SKILLS_DIR);
  // من storefront/server/_core/ إلى جذر المستودع ثم skills/
  return path.resolve(import.meta.dirname, "..", "..", "..", "skills");
}

function parseFrontmatter(text: string): { fields: Record<string, unknown>; body: string } {
  const stripped = text.replace(/^﻿/, "").replace(/^\s*/, "");
  if (!stripped.startsWith("---")) return { fields: {}, body: text.trim() };
  const parts = text.split("---");
  if (parts.length < 3) return { fields: {}, body: text.trim() };
  const fm = parts[1];
  const body = parts.slice(2).join("---").replace(/^\n/, "").trim();
  const fields: Record<string, unknown> = {};
  let current: string | null = null;
  for (const rawLine of fm.split("\n")) {
    if (!rawLine.trim()) continue;
    const indented = rawLine[0] === " " || rawLine[0] === "\t";
    if (indented) {
      let item = rawLine.trim();
      if (item.startsWith("- ")) item = item.slice(2);
      if (current && Array.isArray(fields[current])) {
        (fields[current] as string[]).push(item);
      }
      continue;
    }
    const idx = rawLine.indexOf(":");
    if (idx !== -1) {
      const key = rawLine.slice(0, idx).trim();
      const val = rawLine.slice(idx + 1).trim();
      if (val === "") {
        current = key;
        fields[key] = [];
      } else {
        current = null;
        fields[key] = val;
      }
    }
  }
  return { fields, body };
}

function asList(v: unknown): string[] {
  return Array.isArray(v) ? (v as string[]) : [];
}

export function parseSkillFile(filePath: string): Skill {
  const text = fs.readFileSync(filePath, "utf-8");
  const { fields, body } = parseFrontmatter(text);
  return {
    name: String(fields.name ?? path.basename(path.dirname(filePath))),
    description: String(fields.description ?? ""),
    role: String(fields.role ?? ""),
    steps: asList(fields.steps),
    output: String(fields.output ?? ""),
    prohibitions: asList(fields.prohibitions),
    tests: asList(fields.tests),
    body,
  };
}

export function listSkills(dir?: string): string[] {
  const base = dir ?? skillsDir();
  if (!fs.existsSync(base)) return [];
  return fs
    .readdirSync(base)
    .filter((d) => fs.existsSync(path.join(base, d, "SKILL.md")))
    .sort();
}

export function loadSkill(name: string, dir?: string): Skill {
  const base = dir ?? skillsDir();
  const p = path.join(base, name, "SKILL.md");
  if (!fs.existsSync(p)) {
    throw new Error(`المهارة '${name}' غير موجودة في ${base}`);
  }
  return parseSkillFile(p);
}

export function buildSkillSystemPrompt(skill: Skill, extras = ""): string {
  const lines: string[] = [];
  if (skill.role) lines.push(`الدور: ${skill.role}`);
  lines.push(`المهمة: ${skill.description}`);
  if (skill.steps.length) {
    lines.push("الخطوات المتسلسلة:");
    skill.steps.forEach((s, i) => lines.push(`  ${i + 1}. ${s}`));
  }
  if (skill.output) lines.push(`شكل المخرجات المطلوب: ${skill.output}`);
  if (skill.prohibitions.length) {
    lines.push("الممنوعات:");
    skill.prohibitions.forEach((p) => lines.push(`  - ${p}`));
  }
  if (extras) lines.push(extras);
  lines.push("=== تعليمات المهارة التفصيلية ===");
  lines.push(skill.body.trim());
  return lines.join("\n");
}
