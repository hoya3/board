import { useEffect, useState } from "react";
import { api, getToken, setUnauthorizedHandler } from "./api";
import { href, loginPath, navigate, useRoute } from "./router";
import { useUsername } from "./session";
import { Empty } from "./components";
import ListPage from "./pages/ListPage";
import DetailPage from "./pages/DetailPage";
import PostFormPage from "./pages/PostFormPage";
import AuthPage from "./pages/AuthPage";

export default function App() {
  const route = useRoute();
  const username = useUsername();
  const [loggingOut, setLoggingOut] = useState(false);

  useEffect(() => {
    // 쓰기 요청이 401이면 api.ts가 토큰을 지우고 이 함수를 부른다.
    setUnauthorizedHandler(() => navigate(loginPath(), { replace: true }));
    // 저장된 토큰이 아직 유효한지 한 번 확인한다(무효면 api.ts가 조용히 지운다).
    if (getToken()) api.me().catch(() => undefined);
    return () => setUnauthorizedHandler(null);
  }, []);

  async function logout() {
    setLoggingOut(true);
    try {
      await api.logout();
    } finally {
      setLoggingOut(false);
    }
  }

  let page;
  switch (route.name) {
    case "list":
      page = <ListPage key={`${route.q}|${route.page}`} q={route.q} page={route.page} />;
      break;
    case "detail":
      page = <DetailPage key={route.id} id={route.id} username={username} />;
      break;
    case "new":
      page = <PostFormPage key="new" username={username} />;
      break;
    case "edit":
      page = <PostFormPage key={`edit-${route.id}`} id={route.id} username={username} />;
      break;
    case "login":
    case "register":
      page = <AuthPage key={route.name} mode={route.name} next={route.next} />;
      break;
    default:
      page = (
        <Empty title="페이지를 찾을 수 없습니다.">
          <a href={href("/")}>목록으로 가기</a>
        </Empty>
      );
  }

  const onAuthScreen = route.name === "login" || route.name === "register";

  return (
    <>
      <header className="site-header">
        <div className="container header-inner">
          <a className="brand" href={href("/")}>
            <span className="brand-mark" aria-hidden="true" />
            <span className="brand-name">board</span>
            <span className="brand-sub">웹 서비스 소개</span>
          </a>
          <nav className="header-nav" aria-label="계정">
            {username ? (
              <>
                <span className="header-user" title={username}>
                  {username}
                </span>
                <span className="header-sep" aria-hidden="true">
                  ·
                </span>
                <button type="button" className="link-button" onClick={logout} disabled={loggingOut}>
                  로그아웃
                </button>
              </>
            ) : (
              !onAuthScreen && (
                <a className="header-login" href={href(loginPath())}>
                  로그인
                </a>
              )
            )}
          </nav>
        </div>
      </header>
      <main className="container main">{page}</main>
      <footer className="site-footer">
        <div className="container">글과 댓글은 작성자가 올린 내용입니다. 링크는 새 탭에서 열립니다.</div>
      </footer>
    </>
  );
}
