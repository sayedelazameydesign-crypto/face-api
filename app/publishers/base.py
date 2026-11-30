from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from app.models import PostRecord


@dataclass
class PublishResult:
    success: bool
    external_post_id: Optional[str] = None
    error_message: Optional[str] = None


class BasePublisher(ABC):
    @abstractmethod
    async def publish(self, post: PostRecord) -> PublishResult:
        raise NotImplementedError
