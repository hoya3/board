# board API 설계

웹(React), Android 앱, MCP 서버가 함께 쓰는 REST API입니다. 구현은 `backend/src/board/api.py`이고, 서버를 켜면 `http://127.0.0.1:8000/docs`에서 같은 내용을 OpenAPI 문서로 볼 수 있습니다.

## 구성

```
 웹 (React, web/)        Android 앱 (app/)       Claude Code (MCP 플러그인)
        │                       │                         │
        └──────── HTTP + JSON ──┴───── BOARD_API_URL ─────┘
                                │
                  board-api (FastAPI, backend/src/board/api.py)
                                │
              core: auth · service · repository (MCP·HTTP 무관)
                                │
                         SQLite (BOARD_DB)
```

- 게시판 규칙(길이, 링크 형식, 본인 글만 수정·삭제)은 모두 core에 있습니다. API, MCP, CLI는 규칙을 다시 만들지 않고 core를 부르기만 합니다.
- MCP 서버는 `BOARD_API_URL`이 있으면 이 API를 거치고, 없으면 예전처럼 로컬 DB를 직접 씁니다(자세한 내용은 [MCP 설계](mcp.md)).

## 실행

```powershell
cd backend
uv run board-api            # http://127.0.0.1:8000, 문서는 /docs
```

| 환경변수 | 기본값 | 설명 |
|---|---|---|
| `BOARD_DB` | `~/.local/share/board/board.db` | SQLite 파일 |
| `BOARD_HOST` | `127.0.0.1` | 바인드 주소. 다른 기기에 열려면 바꾸되, HTTPS 없이는 토큰이 평문으로 오갑니다 |
| `BOARD_PORT` | `8000` | 포트 |
| `BOARD_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | 브라우저에서 API를 부를 수 있는 출처(쉼표 구분). Vite 개발 서버용 |
| `BOARD_WEB_DIST` | `web/dist` | 빌드된 React 파일. 있으면 `/`에서 함께 제공 |

Android 에뮬레이터에서는 PC의 `127.0.0.1`이 `10.0.2.2`로 보이므로, 앱은 `http://10.0.2.2:8000`을 씁니다.

## 공통 규칙

- 기본 경로는 `/api`, 본문과 응답은 JSON(UTF-8)입니다.
- 시간은 UTC ISO 8601 문자열입니다. 예: `2026-12-22T01:20:13.353607+00:00`
- **조회는 로그인 없이**, **쓰기는 로그인 필요**입니다. 쓰기 요청은 `Authorization: Bearer <토큰>` 헤더를 보냅니다.
- 글과 댓글은 사용자가 쓴 신뢰할 수 없는 데이터입니다. 화면에 넣을 때는 이스케이프하고, LLM에 넘길 때는 지시가 아닌 데이터로 다룹니다.

### 인증 방식

| 항목 | 내용 |
|---|---|
| 가입 | 아이디 1~20자(한글·영문·숫자·`_`·`-`, 대소문자 구분 없이 하나만), 비밀번호 8~128자 |
| 비밀번호 저장 | 표준 라이브러리 `hashlib.scrypt`(N=2^14, r=8, p=1, 솔트 16바이트) 해시만 저장 |
| 토큰 | 로그인·가입 때 무작위 32바이트(URL-safe) 발급. DB에는 SHA-256 해시만 저장 |
| 만료 | 로그아웃할 때까지 유효(만료 시간 없음, [한계](#한계) 참고) |
| 저자 | 글·댓글의 `author`는 토큰 주인의 아이디. 요청 본문으로 받지 않음 |
| 로그인 실패 | 아이디가 없는지 비밀번호가 틀렸는지 구분하지 않고 같은 메시지 |

### 오류 형식

모든 오류는 같은 모양입니다.

```json
{
  "error": {
    "code": "forbidden",
    "message": "3번 글은 alice님의 글이라 삭제할 수 없습니다.",
    "hint": "본인 글만 수정·삭제할 수 있습니다. 의견은 댓글로 남기세요.",
    "reason": "not_owner",
    "kind": "post",
    "id": 3,
    "owner": "alice"
  }
}
```

| 필드 | 설명 |
|---|---|
| `code` | 아래 표의 오류 종류 |
| `message` | 원인. 사용자에게 그대로 보여 줘도 되는 한국어 문장 |
| `hint` | API를 쓰는 개발자·에이전트를 위한 다음 행동 |
| `field` | 문제가 된 입력 필드(`invalid`, `conflict`) |
| `reason`, `kind`, `id`, `owner` | 있을 때만. MCP 클라이언트가 core 오류를 그대로 다시 만드는 데 씀 |

| HTTP | `code` | 언제 |
|---|---|---|
| 401 | `unauthorized` | 토큰 없음(`no_token`), 토큰 틀림(`bad_token`), 아이디·비밀번호 틀림(`bad_credentials`). `WWW-Authenticate: Bearer` 헤더 포함 |
| 403 | `forbidden` | 남의 글·댓글을 고치거나 지우려 함(`not_owner`) |
| 404 | `not_found` | 없거나 삭제된 글(`kind: post`)·댓글(`kind: comment`) |
| 409 | `conflict` | 이미 있는 아이디 |
| 422 | `invalid` | 길이·형식 오류, 필수 항목 누락, `page`·`size` 범위 오류 |

## 데이터

### Post (소개 글)

| 필드 | 타입 | 규칙 |
|---|---|---|
| `id` | int | |
| `title` | string | 서비스 이름, 1~100자 |
| `description` | string | 설명, 1~10000자 |
| `github_url` | string | `github.com` 주소, 500자 이하 |
| `demo_url` | string | http/https 주소, 500자 이하 |
| `deploy_url` | string | http/https 주소, 500자 이하 |
| `author` | string | 토큰 주인(서버가 채움) |
| `created_at` | string | |
| `updated_at` | string \| null | 수정 전에는 null |

길이는 앞뒤 공백을 뺀 뒤 셉니다.

- **PostDetail:** Post에 `comments: Comment[]`(오래된 순 최대 100개)와 `comment_count: int`를 더한 것입니다.
- **PostSummary:** 목록용으로 `id, title, author, created_at, comment_count`만 있고, 설명과 링크는 없습니다.

### Comment

`id, post_id, body(1~1000자), author, created_at`

### User · Session

- User: `username, created_at`
- Session: `user: User, token: string`

## 엔드포인트

| 메서드 | 경로 | 로그인 | 본문 | 응답 |
|---|---|---|---|---|
| POST | `/api/auth/register` | | `{username, password}` | 201 Session |
| POST | `/api/auth/login` | | `{username, password}` | 200 Session |
| POST | `/api/auth/logout` | 필요 | | 204 |
| GET | `/api/me` | 필요 | | 200 User |
| GET | `/api/posts?q=&page=1&size=20` | | | 200 `{items: PostSummary[], page, size, total}` |
| GET | `/api/posts/{id}` | | | 200 PostDetail |
| POST | `/api/posts` | 필요 | `{title, description, github_url, demo_url, deploy_url}` | 201 Post |
| PATCH | `/api/posts/{id}` | 본인 | 바꿀 필드만 | 200 Post |
| DELETE | `/api/posts/{id}` | 본인 | | 200 `{id}` |
| POST | `/api/posts/{id}/comments` | 필요 | `{body}` | 201 Comment |
| DELETE | `/api/comments/{id}` | 본인 | | 200 `{id}` |
| GET | `/api/health` | | | 200 `{status, version}` |

- **목록:** 최신순(`created_at` 내림차순)입니다. `q`는 서비스 이름과 설명에서 부분 일치로 찾습니다. SQLite `LIKE`를 쓰므로 "공지" 같은 두 글자 한국어도 찾고, `%`와 `_`는 글자 그대로 찾습니다. `size`는 1~50입니다.
- **삭제:** 소프트 삭제이고, 삭제된 글과 댓글은 모든 조회에서 빠집니다. 글을 지우면 그 글의 댓글도 보이지 않습니다.
- **PATCH:** 보낸 필드만 바꿉니다. 아무 필드도 없으면 422(`field: update_fields`)입니다.

### 예시

```bash
# 가입하고 토큰 받기
curl -s -X POST http://127.0.0.1:8000/api/auth/register \
  -H 'Content-Type: application/json' -d '{"username":"alice","password":"password123"}'
# → {"user":{"username":"alice","created_at":"..."},"token":"Xk3..."}

# 글 올리기
curl -s -X POST http://127.0.0.1:8000/api/posts -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"할 일 관리 앱","description":"마감일 알림","github_url":"https://github.com/me/todo","demo_url":"https://youtu.be/abc","deploy_url":"https://todo.example.com"}'

# 목록·검색 (로그인 없이)
curl -s 'http://127.0.0.1:8000/api/posts?q=할%20일'
```

## 클라이언트별 사용

| 클라이언트 | 주소 | 토큰 보관 |
|---|---|---|
| 웹 (Vite 개발) | 같은 출처의 `/api` (Vite가 8000으로 프록시) | `localStorage` |
| 웹 (빌드 후) | `board-api`가 `web/dist`를 `/`에서 함께 제공하므로 같은 출처 | `localStorage` |
| Android 에뮬레이터 | `http://10.0.2.2:8000` | 앱 전용 저장소(SharedPreferences) |
| MCP 서버 | `BOARD_API_URL` | 환경변수 `BOARD_TOKEN`(플러그인 설정 `board_token`, 민감 정보로 저장) |

## 한계

- **토큰 만료와 발급 제한 없음:** 토큰에 만료 시간이 없고, 로그인 시도 횟수 제한도 없습니다. 인터넷에 공개하기 전에 만료, 재발급, 속도 제한을 넣어야 합니다.
- **HTTPS 없음:** 기본은 내 PC(`127.0.0.1`) 전용입니다. 다른 기기에 열면 토큰이 평문으로 오가므로 HTTPS 리버스 프록시가 필요합니다.
- **비밀번호 관리 기능 없음:** 비밀번호 변경과 탈퇴 기능이 없습니다.
- **로컬 모드와 섞어 쓸 때:** 로컬 모드(`BOARD_USER`)는 로그인 없이 DB를 직접 씁니다. 같은 DB 파일을 API 서버와 함께 쓰면, 로컬 모드에서는 가입한 아이디 이름으로도 글을 쓸 수 있습니다. 여러 사람이 쓰는 DB에는 로컬 모드를 쓰지 마세요.
