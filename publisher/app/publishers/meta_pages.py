from typing import Optional

import httpx

from app.config import Settings
from app.models import PostRecord
from app.publishers.base import BasePublisher, PublishResult


class MetaPagesPublisher(BasePublisher):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def publish(self, post: PostRecord) -> PublishResult:
        if self.settings.dry_run:
            return PublishResult(
                success=True,
                external_post_id=f"dryrun_meta_{post.id}",
            )

        if not self.settings.meta_page_id or not self.settings.meta_page_access_token:
            return PublishResult(
                success=False,
                error_message="إعدادات META_PAGE_ID أو META_PAGE_ACCESS_TOKEN غير مكتملة.",
            )

        url = (
            f"https://graph.facebook.com/{self.settings.meta_graph_version}/"
            f"{self.settings.meta_page_id}/feed"
        )
        data = {
            "message": post.message,
            "link": post.store_url,
            "access_token": self.settings.meta_page_access_token,
        }

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(url, data=data)
            if response.status_code in (200, 201):
                body = response.json() if response.content else {}
                ext_id = str(body.get("id") or f"meta_{post.id}")
                return PublishResult(success=True, external_post_id=ext_id)
            # لا نعرض جسم الاستجابة كاملاً لتجنّب تسريب أي بيانات حساسة
            return PublishResult(
                success=False,
                error_message=f"فشل النشر عبر Meta Graph API (HTTP {response.status_code}).",
            )
        except httpx.HTTPError as exc:
            return PublishResult(success=False, error_message=f"خطأ شبكة أثناء الاتصال بـ Meta: {exc}")
