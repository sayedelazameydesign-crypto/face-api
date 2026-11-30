from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.database import PostRepository
from app.models import CreatePostRequest, PostRecord, PostStatus
from app.publishers import get_publisher

app = FastAPI(title="Store Facebook Publisher", version="1.0.0")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
repo = PostRepository(settings.database_url)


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
        },
    )


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "dry_run": settings.dry_run}


@app.post("/api/posts", response_model=PostRecord, status_code=201)
def create_post_draft(payload: CreatePostRequest) -> PostRecord:
    return repo.create_draft(payload)


@app.get("/api/posts", response_model=List[PostRecord])
def list_all_posts() -> List[PostRecord]:
    return repo.list_posts()


@app.post("/api/posts/{post_id}/approve", response_model=PostRecord)
def approve_post(post_id: int) -> PostRecord:
    post = repo.get_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="المنشور غير موجود.")
    if post.status == PostStatus.PUBLISHED:
        return post
    updated = repo.update_status(post_id, PostStatus.APPROVED)
    assert updated is not None
    return updated


@app.post("/api/posts/{post_id}/reject", response_model=PostRecord)
def reject_post(post_id: int) -> PostRecord:
    post = repo.get_by_id(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="المنشور غير موجود.")
    updated = repo.update_status(post_id, PostStatus.REJECTED)
    assert updated is not None
    return updated


@app.post("/api/posts/{post_id}/publish", response_model=PostRecord)
async def publish_approved_post(post_id: int) -> PostRecord:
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
