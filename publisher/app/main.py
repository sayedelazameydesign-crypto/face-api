import hashlib
import hmac
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, HttpUrl

from app.config import settings
from app.database import PostRepository
from app.llm_client import generate_post_text
from app.models import CreatePostRequest, PostRecord, PostStatus, ProviderType
from app.publishers import get_publisher
from app.skills import load_skill

app = FastAPI(title="Store Facebook Publisher", version="1.2.0")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
repo = PostRepository(settings.database_url)


class GeneratePostRequest(BaseModel):
    store_name: str = Field(..., min_length=2, max_length=120)
    product_title: str = Field(..., min_length=2, max_length=200)
    description: str = Field("", max_length=2000)
    price: Optional[str] = None
    store_url: HttpUrl
    image_url: Optional[HttpUrl] = None
    provider: ProviderType = ProviderType.ONEPOST_RAPIDAPI
    skill: str = "facebook-post-writer"


def _tokens_match(provided: str, configured: str) -> bool:
    """مقارنة مقاومة لهجمات التوقيت حتى للقيم غير ASCII."""
    return hmac.compare_digest(
        hashlib.sha256(provided.encode("utf-8")).digest(),
        hashlib.sha256(configured.encode("utf-8")).digest(),
    )


def require_admin(
    x_admin_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    """بوابة حماية عمليات الكتابة: إنشاء/اعتماد/رفض/نشر.

    - ADMIN_TOKEN غير مضبوط → 503 (لا نشر على الإطلاق حتى تُكوَّن المصادقة).
    - رمز مفقود أو خاطئ → 401.
    """
    configured = settings.admin_token.strip()
    if not configured:
        raise HTTPException(
            status_code=503,
            detail="العمليات معطّلة: لم يتم ضبط ADMIN_TOKEN في بيئة التشغيل.",
        )

    provided: Optional[str] = None
    if x_admin_token and x_admin_token.strip():
        provided = x_admin_token.strip()
    elif authorization and authorization.startswith("Bearer "):
        provided = authorization[len("Bearer "):].strip()

    if not provided or not _tokens_match(provided, configured):
        raise HTTPException(
            status_code=401,
            detail="رمز الإدارة مفقود أو غير صحيح.",
        )


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request) -> HTMLResponse:
    posts = repo.list_posts()
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "posts": posts,
            "dry_run": settings.dry_run,
            "default_provider": settings.default_provider,
            "auth_enabled": settings.auth_enabled,
        },
    )


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "dry_run": settings.dry_run,
        "auth_enabled": settings.auth_enabled,
    }


@app.post("/api/posts", response_model=PostRecord, status_code=201)
def create_post_draft(
    payload: CreatePostRequest,
    _: None = Depends(require_admin),
) -> PostRecord:
    return repo.create_draft(payload)


@app.post("/api/posts/generate", response_model=PostRecord, status_code=201)
async def generate_post_draft(
    payload: GeneratePostRequest,
    _: None = Depends(require_admin),
) -> PostRecord:
    """يولّد نص منشور من مهارة (SKILL.md) ثم ينشئ مسودة pending_approval.

    لا يُنشر تلقائياً؛ يمرّ حتماً ببوابة الموافقة (approve → publish) كبقية المسودات.
    إن تعذّر LLM (أو لم يُضبط مفتاحه) يُرجع قالباً حتمياً آمناً دون شبكة.
    """
    try:
        skill = load_skill(payload.skill, settings.skills_dir)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"المهارة '{payload.skill}' غير موجودة في {settings.skills_dir}.",
        )
    product = {
        "product_title": payload.product_title,
        "description": payload.description,
        "price": payload.price,
        "store_url": str(payload.store_url),
    }
    generated = await generate_post_text(skill, product)
    create = CreatePostRequest(
        store_name=payload.store_name,
        product_title=payload.product_title,
        message=generated,
        store_url=payload.store_url,
        image_url=payload.image_url,
        provider=payload.provider,
    )
    return repo.create_draft(create)


@app.get("/api/posts", response_model=List[PostRecord])
def list_all_posts() -> List[PostRecord]:
    return repo.list_posts()


@app.post("/api/posts/{post_id}/approve", response_model=PostRecord)
def approve_post(
    post_id: int,
    _: None = Depends(require_admin),
) -> PostRecord:
    post = repo.get_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="المنشور غير موجود.")
    if post.status == PostStatus.PUBLISHED:
        return post
    updated = repo.update_status(post_id, PostStatus.APPROVED)
    assert updated is not None
    return updated


@app.post("/api/posts/{post_id}/reject", response_model=PostRecord)
def reject_post(
    post_id: int,
    _: None = Depends(require_admin),
) -> PostRecord:
    post = repo.get_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="المنشور غير موجود.")
    updated = repo.update_status(post_id, PostStatus.REJECTED)
    assert updated is not None
    return updated


@app.post("/api/posts/{post_id}/publish", response_model=PostRecord)
async def publish_approved_post(
    post_id: int,
    _: None = Depends(require_admin),
) -> PostRecord:
    post = repo.get_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="المنشور غير موجود.")
    if post.status != PostStatus.APPROVED:
        raise HTTPException(
            status_code=400,
            detail="يجب اعتماد نص المنشور أولاً قبل تنفيذ النشر.",
        )

    publisher = get_publisher(post.provider, settings)
    result = await publisher.publish(post)

    if result.success:
        updated = repo.update_status(
            post_id,
            PostStatus.PUBLISHED,
            external_post_id=result.external_post_id,
            error_message=None,
        )
    else:
        updated = repo.update_status(
            post_id,
            PostStatus.FAILED,
            error_message=result.error_message,
        )
    assert updated is not None
    return updated
