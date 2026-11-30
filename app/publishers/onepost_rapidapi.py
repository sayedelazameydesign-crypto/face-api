import httpx

from app.config import Settings
from app.models import PostRecord
from app.publishers.base import BasePublisher, PublishResult


class OnePostRapidAPIPublisher(BasePublisher):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def publish(self, post: PostRecord) -> PublishResult:
        if self.settings.dry_run:
            return PublishResult(
                success=True,
                external_post_id=f"dryrun_onepost_{post.id}",
            )

        if not self.settings.rapidapi_key or not self.settings.onepost_page_id:
            return PublishResult(
                success=False,
                error_message="إعدادات RAPIDAPI_KEY أو ONEPOST_PAGE_ID غير مكتملة.",
            )

        headers = {
            "X-RapidAPI-Key": self.settings.rapidapi_key,
            "X-RapidAPI-Host": self.settings.rapidapi_host,
            "Content-Type": "application/json",
        }
        payload = {
            "platform": "facebook",
            "page_id": self.settings.onepost_page_id,
            "message": post.message,
            "link": post.store_url,
        }
        if post.image_url:
            payload["image_url"] = post.image_url

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(
                    self.settings.onepost_endpoint_url,
                    headers=headers,
                    json=payload,
                )
            if response.status_code in (200, 201):
                data = response.json() if response.content else {}
                ext_id = str(data.get("id") or data.get("post_id") or f"onepost_{post.id}")
                return PublishResult(success=True, external_post_id=ext_id)
            return PublishResult(
                success=False,
                error_message=f"فشل النشر عبر OnePost (HTTP {response.status_code}).",
            )
        except httpx.HTTPError as exc:
            return PublishResult(success=False, error_message=f"خطأ شبكة أثناء الاتصال بـ OnePost: {exc}")
