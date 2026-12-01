from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.config import settings
from app.database import PostRepository
from app.llm_client import resolve_chat_completions_url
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


def test_resolve_chat_completions_url_variants():
    expected = "https://api.example.com/v1/chat/completions"
    assert resolve_chat_completions_url("https://api.example.com") == expected
    assert resolve_chat_completions_url("https://api.example.com/") == expected
    assert resolve_chat_completions_url("https://api.example.com/v1") == expected
    assert resolve_chat_completions_url("https://api.example.com/v1/") == expected
    assert (
        resolve_chat_completions_url("https://api.example.com/v1/chat/completions")
        == expected
    )


def test_generate_approve_publish_cycle_with_llm_provider(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "llm_api_url", "https://api.example.com")
    monkeypatch.setattr(settings, "llm_api_key", "sk-test-only")

    captured = {}

    async def fake_post(self, url, *, headers=None, json=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "🔥 كروت شخصية مطفية 350 جرام — اطلبها الآن بسعر 450 ج.م!"
                        }
                    }
                ]
            },
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    # 1) توليد المسودة عبر مزود LLM → تبقى pending_approval حتماً
    gen = client.post(
        "/api/posts/generate",
        json=_payload(
            product_title="كروت شخصية مطفية 350 جرام",
            description="1000 كارت وجهين سلوفان مط",
            price="450 ج.م",
        ),
        headers={"Authorization": "Bearer test-secret-token"},
    )
    assert gen.status_code == 201
    post = gen.json()
    post_id = post["id"]
    assert post["status"] == "pending_approval"
    assert "كروت شخصية مطفية 350 جرام" in post["message"]
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["json"]["messages"][0]["role"] == "system"

    # 2) منع النشر قبل الاعتماد حتى مع رمز الإدارة الصحيح
    premature = client.post(f"/api/posts/{post_id}/publish", headers=AUTH)
    assert premature.status_code == 400

    # 3) منع الاعتماد بدون رمز الإدارة
    assert client.post(f"/api/posts/{post_id}/approve").status_code == 401

    # 4) اعتماد المسودة → approved
    approved = client.post(f"/api/posts/{post_id}/approve", headers=AUTH)
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    # 5) تنفيذ النشر في وضع DRY_RUN=true → published بمعرّف محاكاة آمن
    published = client.post(f"/api/posts/{post_id}/publish", headers=AUTH)
    assert published.status_code == 200
    pub_data = published.json()
    assert pub_data["status"] == "published"
    assert pub_data["external_post_id"].startswith("dryrun_")
