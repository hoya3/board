import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ApiError, api, type PostDetail } from "../api";
import { Alert, Empty, Loading, errorMessage } from "../components";
import { formatDateTime, safeHref } from "../format";
import { href, loginPath, navigate } from "../router";

const COMMENT_MAX = 1000;

function LinkButton({ url, label }: { url: string; label: string }) {
  const safe = safeHref(url);
  if (!safe) {
    return (
      <span className="btn link-btn" aria-disabled="true" title="열 수 없는 주소">
        {label}
      </span>
    );
  }
  return (
    <a className="btn link-btn" href={safe} target="_blank" rel="noopener noreferrer" title={safe}>
      {label}
      <svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true">
        <path
          fill="currentColor"
          d="M3.75 2h3.5a.75.75 0 0 1 0 1.5h-3.5a.25.25 0 0 0-.25.25v8.5c0 .14.11.25.25.25h8.5a.25.25 0 0 0 .25-.25v-3.5a.75.75 0 0 1 1.5 0v3.5A1.75 1.75 0 0 1 12.25 14h-8.5A1.75 1.75 0 0 1 2 12.25v-8.5C2 2.78 2.78 2 3.75 2Zm6.85-.5h3.65a.25.25 0 0 1 .25.25v3.65a.25.25 0 0 1-.43.17L12.75 4.2 8.78 8.18a.75.75 0 0 1-1.06-1.06l3.97-3.98-1.37-1.36a.25.25 0 0 1 .17-.43Z"
        />
      </svg>
      <span className="sr-only">(새 탭)</span>
    </a>
  );
}

export default function DetailPage({ id, username }: { id: number; username: string | null }) {
  const [post, setPost] = useState<PostDetail | null>(null);
  const [loadError, setLoadError] = useState<{ message: string; notFound: boolean } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [commentError, setCommentError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setPost(await api.getPost(id));
      setLoadError(null);
    } catch (e) {
      setLoadError({ message: errorMessage(e), notFound: e instanceof ApiError && e.status === 404 });
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loadError) {
    return loadError.notFound ? (
      <Empty title={loadError.message}>
        <a href={href("/")}>목록으로 가기</a>
      </Empty>
    ) : (
      <Alert>{loadError.message}</Alert>
    );
  }
  if (!post) return <Loading />;

  const isAuthor = username !== null && username === post.author;

  async function onDeletePost() {
    if (!post || !window.confirm(`‘${post.title}’ 글을 삭제할까요? 댓글도 함께 보이지 않게 됩니다.`)) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.deletePost(post.id);
      navigate("/", { replace: true });
    } catch (e) {
      setActionError(errorMessage(e));
      setBusy(false);
    }
  }

  async function onAddComment(e: FormEvent) {
    e.preventDefault();
    if (!post) return;
    setBusy(true);
    setCommentError(null);
    try {
      await api.addComment(post.id, comment);
      setComment("");
      await load();
    } catch (err) {
      setCommentError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteComment(commentId: number) {
    if (!window.confirm("이 댓글을 삭제할까요?")) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.deleteComment(commentId);
      await load();
    } catch (e) {
      setActionError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="detail">
      <p className="back">
        <a href={href("/")}>← 목록</a>
      </p>

      <header className="detail-head">
        <h1 className="detail-title">{post.title}</h1>
        <p className="detail-meta">
          <span className="post-author">{post.author}</span>
          <span aria-hidden="true">·</span>
          <span>
            작성 <time dateTime={post.created_at}>{formatDateTime(post.created_at)}</time>
          </span>
          {post.updated_at && (
            <>
              <span aria-hidden="true">·</span>
              <span>
                수정 <time dateTime={post.updated_at}>{formatDateTime(post.updated_at)}</time>
              </span>
            </>
          )}
        </p>
        {isAuthor && (
          <div className="owner-actions">
            <a className="btn btn-sm" href={href(`/posts/${post.id}/edit`)}>
              수정
            </a>
            <button type="button" className="btn btn-sm btn-danger" onClick={onDeletePost} disabled={busy}>
              삭제
            </button>
          </div>
        )}
      </header>

      {actionError && <Alert>{actionError}</Alert>}

      <div className="links">
        <LinkButton url={post.github_url} label="GitHub" />
        <LinkButton url={post.demo_url} label="데모 영상" />
        <LinkButton url={post.deploy_url} label="배포 사이트" />
      </div>

      <div className="description">{post.description}</div>

      <section className="comments" aria-labelledby="comments-title">
        <h2 id="comments-title" className="section-title">
          댓글 <span className="count">{post.comment_count}</span>
        </h2>

        {post.comments.length === 0 ? (
          <p className="muted">아직 댓글이 없습니다.</p>
        ) : (
          <ol className="comment-list">
            {post.comments.map((c) => (
              <li key={c.id} className="comment">
                <div className="comment-head">
                  <span className="post-author">{c.author}</span>
                  {c.author === post.author && <span className="badge">작성자</span>}
                  <time className="muted" dateTime={c.created_at}>
                    {formatDateTime(c.created_at)}
                  </time>
                  {username !== null && username === c.author && (
                    <button
                      type="button"
                      className="link-button danger comment-delete"
                      onClick={() => onDeleteComment(c.id)}
                      disabled={busy}
                    >
                      삭제
                    </button>
                  )}
                </div>
                <p className="comment-body">{c.body}</p>
              </li>
            ))}
          </ol>
        )}
        {post.comment_count > post.comments.length && (
          <p className="muted">오래된 댓글 {post.comments.length}개까지만 보입니다.</p>
        )}

        {username ? (
          <form className="comment-form" onSubmit={onAddComment}>
            <label htmlFor="comment" className="sr-only">
              댓글
            </label>
            <textarea
              id="comment"
              className="input"
              rows={3}
              required
              maxLength={COMMENT_MAX}
              placeholder="의견이나 질문을 남겨 주세요."
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              aria-invalid={commentError ? true : undefined}
              aria-describedby={commentError ? "comment-error" : undefined}
            />
            {commentError && (
              <p id="comment-error" className="field-error">
                {commentError}
              </p>
            )}
            <div className="form-row-end">
              <span className="counter">
                {comment.length} / {COMMENT_MAX}
              </span>
              <button type="submit" className="btn btn-primary" disabled={busy || comment.trim() === ""}>
                댓글 달기
              </button>
            </div>
          </form>
        ) : (
          <p className="login-prompt">
            <a href={href(loginPath())}>로그인</a>하면 댓글을 남길 수 있습니다.
          </p>
        )}
      </section>
    </article>
  );
}
