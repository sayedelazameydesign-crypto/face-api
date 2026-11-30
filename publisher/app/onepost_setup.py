"""Local OnePost Facebook authorization helper.

Uses the documented RapidAPI flow:
GET /providers -> POST /providers (if needed) -> POST /authorizations -> browser OAuth.
Secrets are loaded from environment/.env and are never printed.
"""
from __future__ import annotations

import argparse
import sys
import webbrowser
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import Settings


class SetupError(RuntimeError):
    """A safe, user-displayable setup error that never includes credentials."""


def _required(settings: Settings, names: tuple[str, ...]) -> None:
    missing = [name for name in names if not str(getattr(settings, name, "")).strip()]
    if missing:
        env_names = {
            "rapidapi_key": "RAPIDAPI_KEY",
            "onepost_secret_key": "ONEPOST_SECRET_KEY",
            "onepost_facebook_app_id": "ONEPOST_FACEBOOK_APP_ID",
            "onepost_facebook_app_secret": "ONEPOST_FACEBOOK_APP_SECRET",
        }
        raise SetupError("متغيرات البيئة المطلوبة غير مضبوطة: " + ", ".join(env_names[n] for n in missing))


def _request_json(response: httpx.Response, action: str) -> dict[str, Any]:
    if response.status_code < 200 or response.status_code >= 300:
        raise SetupError(f"فشل {action} لدى OnePost (HTTP {response.status_code}). راجع مفاتيح API والاشتراك دون مشاركة الأسرار.")
    try:
        data = response.json()
    except ValueError as exc:
        raise SetupError(f"استجابة غير صالحة أثناء {action} لدى OnePost.") from exc
    if not isinstance(data, dict):
        raise SetupError(f"استجابة غير متوقعة أثناء {action} لدى OnePost.")
    return data


def _client_headers(settings: Settings) -> dict[str, str]:
    return {
        "x-rapidapi-key": settings.rapidapi_key,
        "x-rapidapi-host": settings.rapidapi_host,
        "content-type": "application/json",
    }


def _client_params(settings: Settings) -> dict[str, str]:
    return {"secret_key": settings.onepost_secret_key}


def _base(settings: Settings) -> str:
    return settings.onepost_api_base.rstrip("/")


def _facebook_provider_id(settings: Settings, client: httpx.Client) -> int:
    response = client.get(
        f"{_base(settings)}/providers",
        headers=_client_headers(settings),
        params=_client_params(settings),
    )
    data = _request_json(response, "قراءة إعدادات Facebook Provider")
    providers = data.get("collection") or []
    for provider in providers:
        if (
            provider.get("type") == "Providers::Facebook"
            and str(provider.get("api_key", "")) == settings.onepost_facebook_app_id
            and str(provider.get("id", "")).isdigit()
        ):
            return int(provider["id"])

    response = client.post(
        f"{_base(settings)}/providers",
        headers=_client_headers(settings),
        params=_client_params(settings),
        json={
            "provider": {
                "api_key": settings.onepost_facebook_app_id,
                "api_secret_key": settings.onepost_facebook_app_secret,
                "callback_url": None,
                "type": "Providers::Facebook",
            }
        },
    )
    data = _request_json(response, "إنشاء Facebook Provider")
    provider_id = data.get("id")
    if not str(provider_id or "").isdigit():
        raise SetupError("لم تُرجع OnePost معرّفاً صالحاً للـFacebook Provider.")
    return int(provider_id)


def start_facebook_authorization(settings: Settings, client: httpx.Client) -> str:
    """Create a OnePost authorization URL; never visit it automatically."""
    _required(
        settings,
        (
            "rapidapi_key",
            "onepost_secret_key",
            "onepost_facebook_app_id",
            "onepost_facebook_app_secret",
        ),
    )
    provider_id = _facebook_provider_id(settings, client)
    response = client.post(
        f"{_base(settings)}/authorizations",
        headers=_client_headers(settings),
        params=_client_params(settings),
        json={"authorization": {"provider_id": provider_id}},
    )
    data = _request_json(response, "إنشاء رابط تفويض Facebook")
    login_url = data.get("url")
    if not isinstance(login_url, str):
        raise SetupError("لم تُرجع OnePost رابط تسجيل الدخول المتوقع.")
    parsed = urlsplit(login_url)
    if parsed.scheme != "https" or parsed.netloc != "api.getonepost.com" or parsed.path != "/users/auth/facebook":
        raise SetupError("رابط التفويض لا يطابق نطاق ومسار OnePost المتوقعين؛ لم يُعرض الرابط.")
    return login_url


def get_authorized_pages(settings: Settings, client: httpx.Client) -> list[dict[str, Any]]:
    _required(settings, ("rapidapi_key", "onepost_secret_key"))
    response = client.get(
        f"{_base(settings)}/authorized_pages",
        headers=_client_headers(settings),
        params=_client_params(settings),
    )
    data = _request_json(response, "قراءة الصفحات المفوّضة")
    collection = data.get("collection") or []
    if not isinstance(collection, list):
        raise SetupError("استجابة الصفحات المفوّضة غير صالحة.")
    return [
        {
            "id": item.get("id"),
            "name": item.get("name") or item.get("info", {}).get("name") or "(بدون اسم)",
            "type": item.get("type", ""),
        }
        for item in collection
        if isinstance(item, dict)
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="إعداد تفويض Facebook محلياً عبر OnePost/RapidAPI؛ لا يطبع مفاتيح الاعتماد."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    auth = commands.add_parser("start-facebook-auth", help="إنشاء رابط OAuth لصفحة Facebook")
    auth.add_argument("--open-browser", action="store_true", help="فتح رابط التفويض في المتصفح بعد عرضه")
    commands.add_parser("list-pages", help="عرض الصفحات المفوّضة ومعرّفاتها لاختيار ONEPOST_PAGE_ID")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = Settings()
    try:
        with httpx.Client(timeout=20.0) as client:
            if args.command == "start-facebook-auth":
                url = start_facebook_authorization(settings, client)
                print("أكمل تسجيل الدخول والموافقة بنفسك عبر رابط OnePost هذا:")
                print(url)
                print("بعد العودة، نفّذ: python -m app.onepost_setup list-pages")
                if args.open_browser:
                    webbrowser.open(url)
            else:
                pages = get_authorized_pages(settings, client)
                facebook_pages = [p for p in pages if str(p["type"]).startswith("AuthorizedPages::Facebook")]
                if not facebook_pages:
                    print("لم تُعثر على صفحة Facebook مفوّضة. أنشئ التفويض أولاً عبر start-facebook-auth.")
                    return 1
                print("Facebook AuthorizedPages:")
                for page in facebook_pages:
                    print(f"id={page['id']} | name={page['name']} | type={page['type']}")
                print("انسخ المعرّف المطلوب إلى ONEPOST_PAGE_ID في ملف .env المحلي.")
    except (SetupError, httpx.HTTPError) as exc:
        if isinstance(exc, SetupError):
            print(f"خطأ إعداد: {exc}", file=sys.stderr)
        else:
            print("تعذّر الاتصال بـOnePost. تحقق من الشبكة والإعدادات؛ لم تُعرض تفاصيل الاعتماد.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
