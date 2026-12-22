from pydantic import BaseModel


class Post(BaseModel):
    id: int
    title: str
    body: str
    author: str
    created_at: str
    updated_at: str | None = None


class PostSummary(BaseModel):
    id: int
    title: str
    author: str
    created_at: str
    comment_count: int


class PostList(BaseModel):
    items: list[PostSummary]
    page: int
    size: int
    total: int


class Comment(BaseModel):
    id: int
    post_id: int
    body: str
    author: str
    created_at: str


class PostDetail(Post):
    comments: list[Comment]
    comment_count: int


class Deleted(BaseModel):
    id: int
