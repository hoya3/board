# board 웹 (React)

웹 서비스 소개 게시판의 브라우저 화면입니다. Vite + React + TypeScript로 만들었고, 데이터는 모두 `board-api`(REST API)에서 가져옵니다. API 계약은 [docs/api.md](../docs/api.md)에 있습니다.

## 개발 서버

PowerShell 기준입니다(Git Bash·WSL에서는 환경변수 쓰는 법만 다릅니다).

```powershell
# 1) API 서버 (터미널 1)
cd backend
uv run board-api                 # http://127.0.0.1:8000

# 2) 웹 개발 서버 (터미널 2)
cd web
npm install
npm run dev                      # http://localhost:5173
```

개발 서버는 `/api` 요청을 `board-api`로 넘깁니다. 기본 주소는 `http://127.0.0.1:8000`이고, 다른 포트를 쓰면 `BOARD_API`로 바꿉니다.

```powershell
$env:BOARD_API = "http://127.0.0.1:8010"; npm run dev
```

```bash
BOARD_API=http://127.0.0.1:8010 npm run dev   # Git Bash·WSL
```

## 빌드

```powershell
cd web
npm run build                    # tsc 타입 검사 후 web/dist에 빌드
```

`board-api`는 시작할 때 `web/dist/index.html`이 있으면 `web/dist`를 `/`에서 함께 제공합니다. 빌드한 뒤 `board-api`를 (다시) 켜고 `http://127.0.0.1:8000/`을 열면 됩니다. 다른 위치의 빌드를 쓰려면 `BOARD_WEB_DIST`를 지정합니다.

## 구조

| 파일 | 내용 |
|---|---|
| `src/api.ts` | 모든 엔드포인트의 타입 있는 클라이언트, `ApiError`, 토큰(localStorage) |
| `src/router.ts` | 해시 라우터(`#/`, `#/posts/12`, `#/posts/new`, `#/posts/12/edit`, `#/login`, `#/register`) |
| `src/pages/` | 목록, 상세, 글쓰기·수정, 로그인·회원가입 화면 |
| `src/styles.css` | 밝은·어두운 테마(`prefers-color-scheme`), 좁은 화면 대응 |

## 보안 메모

- 글과 댓글은 신뢰할 수 없는 입력이라 항상 일반 텍스트로만 그립니다(`dangerouslySetInnerHTML` 쓰지 않음).
- 링크는 `http://`, `https://`로 시작할 때만 `href`로 넣고 새 탭(`rel="noopener noreferrer"`)에서 엽니다.
- 쓰기 요청이 401이면 저장된 토큰을 지우고 로그인 화면으로 보냅니다.
- 토큰은 `localStorage`에 있어 XSS가 생기면 빼앗길 수 있습니다. 위 규칙을 지키는 이유입니다.
