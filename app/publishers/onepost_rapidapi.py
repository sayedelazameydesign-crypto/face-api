from typing import Any, Dict, Optional

import httpx

from app.config import Settings
from app.models import PostRecord
from app.publishers.base import BasePublisher, PublishResult


class OnePostRapidAPIPublisher(BasePublisher):
    """موصل OnePost مطابق للمسار الموثّق على RapidAPI:

    1) GET  /authorized_pages        → جلب معرّفات الصفحات المفوّضة
    2) POST /posts                   → إنشاء مسودة (state=draft)
    3) POST /posts/{id}/publish      → نشر المسودة

    المراجع:
    - https://rapidapi.com/onepost/api/onepost1/tutorials/post-with-facebook-&-instagram
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _headers(self) -> Dict[str, str]:
        return {
            "x-rapidapi-key": self.settings.rapidapi_key,
            "x-rapidapi-host": self.settings.rapidapi_host,
            "content-type": "application/json",
        }

    def _params(self) -> Dict[str, str]:
        return {"secret_key": self.settings.onepost_secret_key}

    async def publish(self, post: PostRecord) -> PublishResult:
        if self.settings.dry_run:
            return PublishResult(
                success=True,
                external_post_id=f"dryrun_onepost_{post.id}",
            )

        if (
            not self.settings.rapidapi_key
            or not self.settings.onepost_secret_key
            or not self.settings.onepost_page_id
        ):
            return PublishResult(
                success=False,
                error_message=(
                    "إعدادات RAPIDAPI_KEY أو ONEPOST_SECRET_KEY أو ONEPOST_PAGE_ID غير مكتملة."
                ),
            )

        try:
            page_id = int(self.settings.onepost_page_id)
        except ValueError:
            return PublishResult(
                success=False,
                error_message="ONEPOST_PAGE_ID يجب أن يكون معرّفًا رقميًا من استجابة authorized_pages.",
            )

        base = self.settings.onepost_api_base.rstrip("/")

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                # الخطوة 1: التحقق من وجود الصفحة المفوّضة (AuthorizedPage)
                pages_res = await client.get(
                    f"{base}/authorized_pages",
                    headers=self._headers(),
                    params=self._params(),
                )
                if pages_res.status_code != 200:
                    return PublishResult(
                        success=False,
                        error_message=(
                            f"فشل جلب الصفحات المفوّضة من OnePost (HTTP {pages_res.status_code}). "
                            "تأكد من إكمال Sign in with Facebook على RapidAPI."
                        ),
                    )
                collection = pages_res.json().get("collection") or []
                valid_ids = {
                    int(item["id"])
                    for item in collection
                    if str(item.get("type", "")).startswith("AuthorizedPages::Facebook")
                    and str(item.get("id", "")).isdigit()
                }
                if page_id not in valid_ids:
                    return PublishResult(
                        success=False,
                        error_message=(
                            f"الصفحة {page_id} غير موجودة ضمن الصفحات المفوّضة في OnePost. "
                            "اختر معرّفًا صالحًا من authorized_pages."
                        ),
                    )

                # الخطوة 2: إنشاء مسودة النشر
                post_payload: Dict[str, Any] = {
                    "authorized_page_ids": [page_id],
                    "body": post.message,
                }
                if post.image_url:
                    post_payload["image_url"] = post.image_url

                draft_res = await client.post(
                    f"{base}/posts",
                    headers=self._headers(),
                    params=self._params(),
                    json=post_payload,
                )
                if draft_res.status_code not in (200, 201):
                    return PublishResult(
                        success=False,
                        error_message=f"فشل إنشاء مسودة OnePost (HTTP {draft_res.status_code}).",
                    )
                draft = draft_res.json()
                draft_id = draft.get("id")
                if draft_id is None:
                    return PublishResult(
                        success=False,
                        error_message="استجابة OnePost لا تتضمن معرّف مسودة (id).",
                    )

                # الخطوة 3: نشر المسودة
                publish_res = await client.post(
                    f"{base}/posts/{draft_id}/publish",
                    headers=self._headers(),
                    params=self._params(),
                )
                if publish_res.status_code not in (200, 201):
                    return PublishResult(
                        success=False,
                        error_message=f"فشل نشر المسودة عبر OnePost (HTTP {publish_res.status_code}).",
                    )
                return PublishResult(success=True, external_post_id=str(draft_id))

        except httpx.HTTPError as exc:
            return PublishResult(
                success=False,
                error_message=f"خطأ شبكة أثناء الاتصال بـ OnePost: {exc}",
            )
