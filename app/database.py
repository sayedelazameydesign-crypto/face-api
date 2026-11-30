import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from app.models import CreatePostRequest, PostRecord, PostStatus, ProviderType


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PostRepository:
    def __init__(self, db_path: str = "posts.db") -> None:
        if db_path.startswith("sqlite:///"):
            db_path = db_path.replace("sqlite:///", "", 1)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    store_name TEXT NOT NULL,
                    product_title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    store_url TEXT NOT NULL,
                    image_url TEXT,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    external_post_id TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def create_draft(self, payload: CreatePostRequest) -> PostRecord:
        now = _utc_now()
        formatted_message = f"{payload.message.strip()}\n\nرابط المتجر: {str(payload.store_url)}"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO posts (
                    store_name, product_title, message, store_url, image_url,
                    provider, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.store_name.strip(),
                    payload.product_title.strip(),
                    formatted_message,
                    str(payload.store_url),
                    str(payload.image_url) if payload.image_url else None,
                    payload.provider.value,
                    PostStatus.PENDING_APPROVAL.value,
                    now,
                    now,
                ),
            )
            conn.commit()
            post_id = int(cur.lastrowid)
        record = self.get_by_id(post_id)
        assert record is not None
        return record

    def list_posts(self) -> List[PostRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM posts ORDER BY id DESC").fetchall()
        return [self._row_to_record(r) for r in rows]

    def get_by_id(self, post_id: int) -> Optional[PostRecord]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        return self._row_to_record(row) if row else None

    def update_status(
        self,
        post_id: int,
        status: PostStatus,
        external_post_id: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> Optional[PostRecord]:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE posts
                SET status = ?, external_post_id = ?, error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (status.value, external_post_id, error_message, now, post_id),
            )
            conn.commit()
        return self.get_by_id(post_id)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> PostRecord:
        return PostRecord(
            id=row["id"],
            store_name=row["store_name"],
            product_title=row["product_title"],
            message=row["message"],
            store_url=row["store_url"],
            image_url=row["image_url"],
            provider=ProviderType(row["provider"]),
            status=PostStatus(row["status"]),
            external_post_id=row["external_post_id"],
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
