from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.database import PostRepository
from app.main import app

AUTH = {"X-Admin-Token": "test-secret-token"}
SKILLS_DIR = str(Path(__file__).resolve().parents[2] / "skills")


def _client(tmp_path, monkeypatch):
    test_repo = PostRepository(str(tmp_path / "test.db"))
    monkeypatch.setattr("app.main.repo", test_repo)
    monkeypatch.setattr(settings, "dry_run", True)
    monkeypatch.setattr(settings, "admin_token", "test-secret-token")
    monkeypatch.setattr(settings, "llm_api_key", "")  # محاكاة آمنة بلا شبكة
    monkeypatch.setattr(settings, "skills_dir", SKILLS_DIR)
    return TestClient(app)


def _payload(**overrides):
    data = {
        "store_name": "متجر الاختبار",
        "product_title": "عبوة قهوة مختصة",
        "description": "قهوة عربية فاخرة للضيافة",
        "price": "120",
        "store_url": "https://example.com/p/1",
        "skill": "facebook-post-writer",
    }
    data.update(overrides)
    return data


def test_generate_requires_admin(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    # بلا رمز → 401
    assert client.post("/api/posts/generate", json=_payload()).status_code == 401
    # برمز صحيح → 201
    assert (
        client.post("/api/posts/generate", json=_payload(), headers=AUTH).status_code
        == 201
    )


def test_generate_creates_pending_draft(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    res = client.post("/api/posts/generate", json=_payload(), headers=AUTH)
    assert res.status_code == 201
    post = res.json()
    # الحالة الآمنة الافتراضية: بانتظار الموافقة
    assert post["status"] == "pending_approval"
    # النص المولّد يحوي اسم المنتج
    assert "عبوة قهوة مختصة" in post["message"]
    # رابط المتجر أُضيف مرة واحدة تلقائياً (لا تكرار من المهارة)
    assert post["message"].count("https://example.com/p/1") == 1
    # لا نشر قبل الموافقة
    pub = client.post(f"/api/posts/{post['id']}/publish", headers=AUTH)
    assert pub.status_code == 400


def test_generate_unknown_skill_rejected(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    res = client.post(
        "/api/posts/generate", json=_payload(skill="no-such-skill"), headers=AUTH
    )
    assert res.status_code == 404  # المهارة غير موجودة → 404 واضح
    assert res.json()["detail"]
