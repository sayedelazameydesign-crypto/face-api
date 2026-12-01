from pathlib import Path

from app.skills import list_skills, load_skill

SKILLS_DIR = str(Path(__file__).resolve().parents[2] / "skills")


def test_parse_skill_fields():
    skill = load_skill("facebook-post-writer", SKILLS_DIR)
    assert skill.name == "facebook-post-writer"
    assert skill.role
    assert len(skill.steps) >= 1
    assert len(skill.prohibitions) >= 1
    assert skill.body.strip()  # جسم المهارة التفصيلي موجود


def test_system_prompt_contains_sections():
    skill = load_skill("facebook-post-writer", SKILLS_DIR)
    prompt = skill.build_system_prompt()
    assert skill.role in prompt
    assert skill.steps[0] in prompt
    assert skill.prohibitions[0] in prompt
    assert skill.body.strip() in prompt


def test_list_and_missing_skill():
    names = list_skills(SKILLS_DIR)
    assert "facebook-post-writer" in names
    assert "product-description-writer" in names
    assert "whatsapp-order-triage" in names
    try:
        load_skill("does-not-exist", SKILLS_DIR)
        assert False, "كان يجب رفع FileNotFoundError"
    except FileNotFoundError:
        pass
