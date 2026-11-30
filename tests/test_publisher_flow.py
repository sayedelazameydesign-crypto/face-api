from fastapi.testclient import TestClient

from app.config import settings
from app.database import PostRepository
from app.main import app, repo


def test_approval_required_before_publish(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    test_repo = PostRepository(str(db_file))
    monkeypatch.setattr("app.main.repo", test_repo)
    monkeypatch.setattr(settings, "dry_run", True)

    client = TestClient(app)
    create_res = client.post(
        "/api/posts",
        json={
            "store_name": "متجر الاختبار",
            "product_title": "منتج تجريبي",
            "message": "عرض خاص لفترة محدودة",
            "store_url": "https://example.com/item/1",
            "provider": "onepost_rapidapi",
        },
    )
    assert create_res.status_code == 201
    post = create_res.json()
    assert post["status"] == "pending_approval"
    assert "https://example.com/item/1" in post["message"]

    # محاولة النشر قبل الموافقة يجب أن تفشل بـ 400
    early_publish = client.post(f"/api/posts/{post['id']}/publish")
    assert early_publish.status_code == 400

    # الموافقة ثم النشر
    approve_res = client.post(f"/api/posts/{post['id']}/approve")
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    publish_res = client.post(f"/api/posts/{post['id']}/publish")
    assert publish_res.status_code == 200
    assert publish_res.json()["status"] == "published"
    assert publish_res.json()["external_post_id"].startswith("dryrun_onepost_")
    assert repo is not None
