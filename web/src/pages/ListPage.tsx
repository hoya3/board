import { useEffect, useState, type FormEvent } from "react";
import { api, type PostList } from "../api";
import { Alert, Empty, Loading, errorMessage } from "../components";
import { formatDate } from "../format";
import { href, listPath, navigate } from "../router";
import { useUsername } from "../session";

const PAGE_SIZE = 20;

export default function ListPage({ q, page }: { q: string; page: number }) {
  const username = useUsername();
  const [data, setData] = useState<PostList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState(q);

  useEffect(() => {
    let alive = true;
    api
      .listPosts({ q: q || undefined, page, size: PAGE_SIZE })
      .then((d) => alive && setData(d))
      .catch((e) => alive && setError(errorMessage(e)));
    return () => {
      alive = false;
    };
  }, [q, page]);

  function onSearch(e: FormEvent) {
    e.preventDefault();
    navigate(listPath(input.trim(), 1));
  }

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <section>
      <div className="page-head">
        <div>
          <h1 className="page-title">웹 서비스 소개</h1>
          <p className="page-desc">직접 만든 웹 서비스를 GitHub, 데모 영상, 배포 주소와 함께 소개해 보세요.</p>
        </div>
        <a className="btn btn-primary" href={href(username ? "/posts/new" : `/login?next=${encodeURIComponent("/posts/new")}`)}>
          새 글 쓰기
        </a>
      </div>

      <form className="search" role="search" onSubmit={onSearch}>
        <label htmlFor="q" className="sr-only">
          검색어
        </label>
        <input
          id="q"
          type="search"
          className="input"
          placeholder="서비스 이름이나 설명으로 검색"
          value={input}
          maxLength={100}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" className="btn">
          검색
        </button>
        {q && (
          <a className="btn btn-ghost" href={href("/")}>
            초기화
          </a>
        )}
      </form>

      {error && <Alert>{error}</Alert>}
      {!error && !data && <Loading />}

      {data && (
        <>
          <p className="result-meta">
            {q ? (
              <>
                ‘<span className="q-text">{q}</span>’ 검색 결과 {data.total}개
              </>
            ) : (
              <>전체 {data.total}개</>
            )}
          </p>

          {data.items.length === 0 ? (
            q ? (
              <Empty title="검색 결과가 없습니다.">
                다른 검색어로 찾아보거나 <a href={href("/")}>전체 목록</a>을 보세요.
              </Empty>
            ) : data.total > 0 ? (
              <Empty title="이 페이지에는 글이 없습니다.">
                <a href={href("/")}>첫 페이지로 가기</a>
              </Empty>
            ) : (
              <Empty title="아직 소개된 서비스가 없습니다.">첫 번째로 만든 서비스를 소개해 보세요.</Empty>
            )
          ) : (
            <ul className="post-list">
              {data.items.map((p) => (
                <li key={p.id} className="post-item">
                  <a className="post-link" href={href(`/posts/${p.id}`)}>
                    <span className="post-title">{p.title}</span>
                    <span className="post-meta">
                      <span className="post-author">{p.author}</span>
                      <span aria-hidden="true">·</span>
                      <time dateTime={p.created_at}>{formatDate(p.created_at)}</time>
                    </span>
                  </a>
                  <span className="comment-count" title={`댓글 ${p.comment_count}개`}>
                    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
                      <path
                        fill="currentColor"
                        d="M1 2.75C1 1.78 1.78 1 2.75 1h10.5c.97 0 1.75.78 1.75 1.75v7.5A1.75 1.75 0 0 1 13.25 12H9.06l-2.57 2.57A1.46 1.46 0 0 1 4 13.54V12H2.75A1.75 1.75 0 0 1 1 10.25Zm1.75-.25a.25.25 0 0 0-.25.25v7.5c0 .14.11.25.25.25h2a.75.75 0 0 1 .75.75v2.19l2.72-2.72a.75.75 0 0 1 .53-.22h4.5a.25.25 0 0 0 .25-.25v-7.5a.25.25 0 0 0-.25-.25Z"
                      />
                    </svg>
                    <span className="sr-only">댓글</span>
                    {p.comment_count}
                  </span>
                </li>
              ))}
            </ul>
          )}

          {totalPages > 1 && (
            <nav className="pager" aria-label="페이지">
              {page > 1 ? (
                <a className="btn" href={href(listPath(q, page - 1))}>
                  이전
                </a>
              ) : (
                <span className="btn" aria-disabled="true">
                  이전
                </span>
              )}
              <span className="pager-info">
                {page} / {totalPages}
              </span>
              {page < totalPages ? (
                <a className="btn" href={href(listPath(q, page + 1))}>
                  다음
                </a>
              ) : (
                <span className="btn" aria-disabled="true">
                  다음
                </span>
              )}
            </nav>
          )}
        </>
      )}
    </section>
  );
}
