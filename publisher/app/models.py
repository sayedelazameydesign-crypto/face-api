from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, HttpUrl


class ProviderType(str, Enum):
    ONEPOST_RAPIDAPI = "onepost_rapidapi"
    META_PAGES = "meta_pages"


class PostStatus(str, Enum):
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    FAILED = "failed"


class CreatePostRequest(BaseModel):
    store_name: str = Field(..., min_length=2, max_length=120)
    product_title: str = Field(..., min_length=2, max_length=200)
    message: str = Field(..., min_length=5, max_length=2000)
    store_url: HttpUrl
    image_url: Optional[HttpUrl] = None
    provider: ProviderType = ProviderType.ONEPOST_RAPIDAPI


class PostRecord(BaseModel):
    id: int
    store_name: str
    product_title: str
    message: str
    store_url: str
    image_url: Optional[str] = None
    provider: ProviderType
    status: PostStatus
    external_post_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str
