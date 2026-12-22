import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from board.core.models import Comment, Post, PostSummary, User

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    github_url TEXT NOT NULL,
    demo_url TEXT NOT NULL,
    deploy_url TEXT NOT NULL,
    author TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id),
    body TEXT NOT NULL,
    author TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_post_id ON comments(post_id);
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT PRIMARY KEY,
    username TEXT NOT NULL REFERENCES users(username),
    created_at TEXT NOT NULL
);
"""

POST_COLUMNS = "id, title, description, github_url, demo_url, deploy_url, author, created_at, updated_at"
LINK_COLUMNS = ("github_url", "demo_url", "deploy_url")


def _migrate(conn: sqlite3.Connection) -> None:
    """초기 버전(body 컬럼) DB를 서비스 소개 구조로 바꾼다."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(posts)")}
    if "body" in cols and "description" not in cols:
        conn.execute("ALTER TABLE posts RENAME COLUMN body TO description")
    for col in LINK_COLUMNS:
        if col not in cols:
            conn.execute(f"ALTER TABLE posts ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")


def now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Repository:
    """SQL만 담당한다. 연결은 호출마다 새로 열고 닫는다."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'posts'"
            ).fetchone():
                _migrate(conn)
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    # --- posts ---

    def list_posts(
        self, query: str | None, limit: int, offset: int
    ) -> tuple[list[PostSummary], int]:
        where = "p.deleted_at IS NULL"
        params: list[object] = []
        if query:
            pattern = f"%{escape_like(query)}%"
            where += " AND (p.title LIKE ? ESCAPE '\\' OR p.description LIKE ? ESCAPE '\\')"
            params += [pattern, pattern]
        with self._connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) FROM posts p WHERE {where}", params
            ).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT p.id, p.title, p.author, p.created_at,
                       (SELECT COUNT(*) FROM comments c
                         WHERE c.post_id = p.id AND c.deleted_at IS NULL) AS comment_count
                  FROM posts p
                 WHERE {where}
                 ORDER BY p.created_at DESC, p.id DESC
                 LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        return [PostSummary(**dict(r)) for r in rows], total

    def get_post(self, post_id: int) -> Post | None:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT {POST_COLUMNS} FROM posts WHERE id = ? AND deleted_at IS NULL",
                (post_id,),
            ).fetchone()
        return Post(**dict(row)) if row else None

    def insert_post(
        self,
        title: str,
        description: str,
        github_url: str,
        demo_url: str,
        deploy_url: str,
        author: str,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO posts"
                " (title, description, github_url, demo_url, deploy_url, author, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (title, description, github_url, demo_url, deploy_url, author, now_utc()),
            )
            return int(cur.lastrowid)

    def update_post(
        self,
        post_id: int,
        title: str | None = None,
        description: str | None = None,
        github_url: str | None = None,
        demo_url: str | None = None,
        deploy_url: str | None = None,
    ) -> None:
        """None인 필드는 그대로 둔다."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE posts SET"
                "  title = COALESCE(?, title),"
                "  description = COALESCE(?, description),"
                "  github_url = COALESCE(?, github_url),"
                "  demo_url = COALESCE(?, demo_url),"
                "  deploy_url = COALESCE(?, deploy_url),"
                "  updated_at = ?"
                " WHERE id = ? AND deleted_at IS NULL",
                (title, description, github_url, demo_url, deploy_url, now_utc(), post_id),
            )

    def soft_delete_post(self, post_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE posts SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                (now_utc(), post_id),
            )

    # --- comments ---

    def list_comments(self, post_id: int, limit: int) -> tuple[list[Comment], int]:
        with self._connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM comments WHERE post_id = ? AND deleted_at IS NULL",
                (post_id,),
            ).fetchone()[0]
            rows = conn.execute(
                "SELECT id, post_id, body, author, created_at FROM comments"
                " WHERE post_id = ? AND deleted_at IS NULL"
                " ORDER BY created_at ASC, id ASC LIMIT ?",
                (post_id, limit),
            ).fetchall()
        return [Comment(**dict(r)) for r in rows], total

    def get_comment(self, comment_id: int) -> Comment | None:
        """삭제되지 않은 글에 달린, 삭제되지 않은 댓글만 돌려준다."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT c.id, c.post_id, c.body, c.author, c.created_at"
                "  FROM comments c JOIN posts p ON p.id = c.post_id"
                " WHERE c.id = ? AND c.deleted_at IS NULL AND p.deleted_at IS NULL",
                (comment_id,),
            ).fetchone()
        return Comment(**dict(row)) if row else None

    def insert_comment(self, post_id: int, body: str, author: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO comments (post_id, body, author, created_at) VALUES (?, ?, ?, ?)",
                (post_id, body, author, now_utc()),
            )
            return int(cur.lastrowid)

    def soft_delete_comment(self, comment_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE comments SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                (now_utc(), comment_id),
            )

    # --- 사용자와 토큰 ---

    def insert_user(self, username: str, password_hash: str) -> User | None:
        """같은 아이디(대소문자 무시)가 있으면 None."""
        created_at = now_utc()
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (username, password_hash, created_at),
                )
        except sqlite3.IntegrityError:
            return None
        return User(username=username, created_at=created_at)

    def get_user(self, username: str) -> tuple[User, str] | None:
        """(사용자, 비밀번호 해시)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT username, password_hash, created_at FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if row is None:
            return None
        return User(username=row["username"], created_at=row["created_at"]), row["password_hash"]

    def insert_token(self, token_hash: str, username: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tokens (token_hash, username, created_at) VALUES (?, ?, ?)",
                (token_hash, username, now_utc()),
            )

    def get_token_user(self, token_hash: str) -> User | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT u.username, u.created_at FROM tokens t JOIN users u ON u.username = t.username "
                "WHERE t.token_hash = ?",
                (token_hash,),
            ).fetchone()
        return None if row is None else User(username=row["username"], created_at=row["created_at"])

    def delete_token(self, token_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM tokens WHERE token_hash = ?", (token_hash,))
