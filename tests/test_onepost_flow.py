"""يتحقق من أن موصل OnePost يتبع المسار الموثّق على RapidAPI:

GET authorized_pages → POST posts (مسودة) → POST posts/{id}/publish
"""
import asyncio
import json

import httpx
import pytest

from app.config import settings
from app.models import PostRecord, PostStatus, ProviderType
from app.publishers.onepost_rapidapi import OnePostRapidAPIPublisher


def _post_record() -> PostRecord:
    return PostRecord(
        id=42,
        store_name="متجر الاختبار",
        product_title="منتج",
        message="نص المنشور المعتمد",
        store_url="https://example.com/p/1",
        image_url=None,
        provider=ProviderType.ONEPOST_RAPIDAPI,
        status=PostStatus.APPROVED,
        created_at="2026-01-01T00:00:00+00:00",
        updated_at="2026-01-01T00:00:00+00:00",
    )


class FakeTransport(httpx.AsyncBaseTransport):
    """يسجّل المسارات المُستهدفة ويجيب وفق مسار OnePost الموثّق."""

    def __init__(self, page_id: int = 11):
        self.requests: list[tuple[str, str]] = []
        self.page_id = page_id

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))

        if request.method == "GET" and path.endswith("/authorized_pages"):
            return httpx.Response(
                200,
                json={
                    "collection": [
                        {"id": 11, "type": "AuthorizedPages::Facebook", "name": "Page"},
                        {"id": 12, "type": "AuthorizedPages::Instagram", "name": "Ig"},
                    ]
                },
            )
        if request.method == "POST" and path.endswith("/posts"):
            body = json.loads(request.content)
            assert body["authorized_page_ids"] == [self.page_id]
            assert body["body"] == "نص المنشور المعتمد"
            return httpx.Response(201, json={"id": 10, "state": "draft"})
        if request.method == "POST" and path.endswith("/posts/10/publish"):
            return httpx.Response(200, json={"id": 10, "state": "publishing"})
        return httpx.Response(404, json={"error": "not found"})


def _install_fake_client(monkeypatch, transport: FakeTransport) -> None:
    class ClientWrapper(httpx.AsyncClient):
        def __init__(self, *args, **kwargs):
            kwargs.pop("transport", None)
            kwargs.pop("timeout", None)
            super().__init__(transport=transport)

    monkeypatch.setattr("app.publishers.onepost_rapidapi.httpx.AsyncClient", ClientWrapper)


@pytest.fixture()
def live_settings(monkeypatch):
    monkeypatch.setattr(settings, "dry_run", False)
    monkeypatch.setattr(settings, "rapidapi_key", "test-key")
    monkeypatch.setattr(settings, "onepost_secret_key", "sk-test")
    monkeypatch.setattr(settings, "onepost_page_id", "11")
    return settings


def test_onepost_flow_matches_documented_api(live_settings, monkeypatch):
    transport = FakeTransport(page_id=11)
    _install_fake_client(monkeypatch, transport)
    publisher = OnePostRapidAPIPublisher(live_settings)

    result = asyncio.run(publisher.publish(_post_record()))

    assert result.success is True
    assert result.external_post_id == "10"
    assert transport.requests == [
        ("GET", "/api/v1/authorized_pages"),
        ("POST", "/api/v1/posts"),
        ("POST", "/api/v1/posts/10/publish"),
    ], "يجب أن يتبع النشر المسار الثلاثي الموثّق بالترتيب"


def test_onepost_rejects_unknown_page(live_settings, monkeypatch):
    transport = FakeTransport()
    _install_fake_client(monkeypatch, transport)
    monkeypatch.setattr(settings, "onepost_page_id", "999")  # غير مفوّضة

    publisher = OnePostRapidAPIPublisher(live_settings)
    result = asyncio.run(publisher.publish(_post_record()))

    assert result.success is False
    assert "999" in (result.error_message or "")
    # لا نُنشئ مسودة إن كانت الصفحة غير مفوّضة
    assert all(path != "/api/v1/posts" for _, path in transport.requests)


def test_onepost_dry_run_skips_network(live_settings, monkeypatch):
    monkeypatch.setattr(settings, "dry_run", True)
    transport = FakeTransport()
    _install_fake_client(monkeypatch, transport)
    publisher = OnePostRapidAPIPublisher(live_settings)

    result = asyncio.run(publisher.publish(_post_record()))

    assert result.success is True
    assert result.external_post_id == "dryrun_onepost_42"
    assert transport.requests == [], "وضع المحاكاة لا يُرسل أي طلب خارجي"
