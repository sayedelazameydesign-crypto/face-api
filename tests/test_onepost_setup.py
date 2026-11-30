import httpx
import pytest

from app.config import Settings
from app.onepost_setup import (
    SetupError,
    get_authorized_pages,
    start_facebook_authorization,
)


BASE = "https://onepost1.p.rapidapi.com/api/v1"


def _settings(**overrides):
    values = {
        "rapidapi_key": "rapid-secret-test",
        "onepost_secret_key": "sk-test-secret",
        "onepost_facebook_app_id": "meta-app-id",
        "onepost_facebook_app_secret": "meta-app-secret",
        "onepost_api_base": BASE,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_start_auth_reuses_matching_facebook_provider():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/providers"):
            return httpx.Response(200, json={"collection": [
                {"id": 8, "type": "Providers::Facebook", "api_key": "meta-app-id", "api_secret_key": "must-not-print"}
            ]})
        if request.method == "POST" and request.url.path.endswith("/authorizations"):
            assert request.read().decode() == '{"authorization":{"provider_id":8}}'
            return httpx.Response(201, json={
                "url": "https://api.getonepost.com/users/auth/facebook?provider_id=8&public_key=pk-test"
            })
        return httpx.Response(404, json={})

    with _client(handler) as client:
        url = start_facebook_authorization(_settings(), client)

    assert url.startswith("https://api.getonepost.com/users/auth/facebook?")
    assert seen == [
        ("GET", "/api/v1/providers"),
        ("POST", "/api/v1/authorizations"),
    ]


def test_start_auth_creates_provider_then_authorization():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json={"collection": []})
        if request.url.path.endswith("/providers"):
            body = request.read().decode()
            assert '"api_key":"meta-app-id"' in body
            assert '"api_secret_key":"meta-app-secret"' in body
            assert '"type":"Providers::Facebook"' in body
            return httpx.Response(201, json={"id": 22, "type": "Providers::Facebook"})
        if request.url.path.endswith("/authorizations"):
            assert '"provider_id":22' in request.read().decode()
            return httpx.Response(201, json={
                "url": "https://api.getonepost.com/users/auth/facebook?provider_id=22&public_key=pk-test"
            })
        return httpx.Response(404, json={})

    with _client(handler) as client:
        start_facebook_authorization(_settings(), client)

    assert seen == [
        ("GET", "/api/v1/providers"),
        ("POST", "/api/v1/providers"),
        ("POST", "/api/v1/authorizations"),
    ]


def test_auth_url_must_match_official_host_and_path():
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"collection": [
                {"id": 8, "type": "Providers::Facebook", "api_key": "meta-app-id"}
            ]})
        return httpx.Response(201, json={"url": "https://evil.example/login"})

    with _client(handler) as client, pytest.raises(SetupError, match="لم يُعرض الرابط"):
        start_facebook_authorization(_settings(), client)


def test_setup_requires_meta_app_credentials_before_network():
    called = False

    def handler(request):
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    with _client(handler) as client, pytest.raises(SetupError, match="ONEPOST_FACEBOOK_APP_SECRET"):
        start_facebook_authorization(_settings(onepost_facebook_app_secret=""), client)
    assert called is False


def test_list_pages_returns_only_non_sensitive_fields():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/api/v1/authorized_pages"
        return httpx.Response(200, json={"collection": [
            {
                "id": 11,
                "name": "Page name",
                "type": "AuthorizedPages::Facebook",
                "access_token": "should-never-be-returned",
                "info": {"name": "Nested name"},
            }
        ]})

    with _client(handler) as client:
        pages = get_authorized_pages(_settings(), client)

    assert pages == [{"id": 11, "name": "Page name", "type": "AuthorizedPages::Facebook"}]
    assert "access_token" not in str(pages)
    assert "should-never-be-returned" not in str(pages)
