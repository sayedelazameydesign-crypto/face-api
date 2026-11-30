from fastapi.testclient import TestClient

from app.config import settings
from app.database import PostRepository
from app.main import app, repo

AUTH_HEADERS = {"X-Admin-Token": "test-secret-token"}


def _client(tmp_path, monkeypatch, admin_token: str = "test-secret-token") -> TestClient:
    db_file = tmp_path / "test.db"
    test_repo = PostRepository(str(db_file))
    monkeypatch.setattr("app.main.repo", test_repo)
    monkeypatch.setattr(settings, "dry_run", True)
    monkeypatch.setattr(settings, "admin_token", admin_token)
    return TestClient(app)


def _draft_payload() -> dict:
    return {
        "store_name": "متجر الاختبار",
        "product_title": "منتج تجريبي",
        "message": "عرض خاص لفترة محدودة",
        "store_url": "https://example.com/item/1",
        "provider": "onepost_rapidapi",
    }


def test_approval_required_before_publish(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)

    create_res = client.post("/api/posts", json=_draft_payload(), headers=AUTH_HEADERS)
    assert create_res.status_code == 201
    post = create_res.json()
    assert post["status"] == "pending_approval"
    assert "https://example.com/item/1" in post["message"]

    # محاولة النشر قبل الموافقة يجب أن تفشل بـ 400
    early_publish = client.post(f"/api/posts/{post['id']}/publish", headers=AUTH_HEADERS)
    assert early_publish.status_code == 400

    # الموافقة ثم النشر
    approve_res = client.post(f"/api/posts/{post['id']}/approve", headers=AUTH_HEADERS)
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    publish_res = client.post(f"/api/posts/{post['id']}/publish", headers=AUTH_HEADERS)
    assert publish_res.status_code == 200
    assert publish_res.json()["status"] == "published"
    assert publish_res.json()["external_post_id"].startswith("dryrun_onepost_")
    assert repo is not None


def test_writes_require_valid_admin_token(tmp_path, monkeypatch):
    """عمليات الكتابة بلا رمز صحيح تُرفض — بوابة الموافقة وحدها لا تكفي."""
    client = _client(tmp_path, monkeypatch, admin_token="correct-token")

    # بلا رمز إطلاقاً
    assert client.post("/api/posts", json=_draft_payload()).status_code == 401

    # برمز خاطئ
    wrong = client.post(
        "/api/posts", json=_draft_payload(), headers={"X-Admin-Token": "wrong"}
    )
    assert wrong.status_code == 401

    # رمز صحيح → إنشاء ناجح
    ok = client.post("/api/posts", json=_draft_payload(), headers={"X-Admin-Token": "correct-token"})
    assert ok.status_code == 201
    post_id = ok.json()["id"]

    # الاعتماد والنشر بلا رمز → 401
    assert client.post(f"/api/posts/{post_id}/approve").status_code == 401
    assert client.post(f"/api/posts/{post_id}/publish").status_code == 401

    # بطاقة Bearer مقبولة أيضاً
    approve = client.post(
        f"/api/posts/{post_id}/approve",
        headers={"Authorization": "Bearer correct-token"},
    )
    assert approve.status_code == 200


def test_unconfigured_admin_token_disables_writes(tmp_path, monkeypatch):
    """ADMIN_TOKEN فارغ → 503 على عمليات الكتابة (آمن افتراضياً)."""
    client = _client(tmp_path, monkeypatch, admin_token="")

    res = client.post("/api/posts", json=_draft_payload(), headers=AUTH_HEADERS)
    assert res.status_code == 503

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["auth_enabled"] is False
