# board — 웹 서비스 소개 게시판

웹 서비스를 소개하고, 둘러보고, 댓글을 다는 게시판입니다. 글 하나가 웹 서비스 하나이고, GitHub 링크·데모 영상·배포 링크·설명·저자가 모두 필수입니다.

하나의 백엔드(API 서버)를 네 가지 방법으로 씁니다.

| 클라이언트 | 폴더 | 설명 |
|---|---|---|
| **웹** | [`web/`](web/) | React(Vite). 브라우저에서 목록·검색·글쓰기·댓글·로그인 |
| **Android 앱** | [`app/`](app/) | Kotlin + Jetpack Compose. Orca Android 에뮬레이터에서 확인 |
| **Claude Code** | [`.claude-plugin/`](.claude-plugin/), [`skills/`](skills/) | MCP 서버 + 사용법 skill 플러그인. 자연어로 사용 |
| **CLI** | [`backend/`](backend/) | 터미널 명령 `board` |

```
 웹 (React)      Android 앱       Claude Code (MCP)      CLI
     └────── HTTP + JSON ──┴──── BOARD_API_URL ──┘        │
                           │                              │
              board-api (FastAPI, backend/)               │
                           │                              │
          core: auth · service · repository  ◀────────────┘
                           │
                    SQLite (BOARD_DB)
```

설계 문서는 세 가지입니다.
- [API 설계](docs/api.md): 엔드포인트, 인증, 오류 형식
- [MCP 설계](docs/mcp.md): 로컬 모드와 API 모드, 도구, 안전 설계
- [도구 명세](docs/tools.md): MCP 도구 7개의 입력·출력·오류

결과보고서는 https://hoya3.github.io/board/ 에 있습니다.

## 소개 글에 들어가는 것

| 항목 | 필드 | 규칙 |
|---|---|---|
| 서비스 이름 | `title` | 1~100자 |
| 설명 | `description` | 1~10000자 |
| GitHub 링크 | `github_url` | `github.com` 주소 |
| 데모 영상 | `demo_url` | http/https 주소 (YouTube 등) |
| 배포 링크 | `deploy_url` | http/https 주소 |
| 저자 | `author` | 로그인한 사용자(API) 또는 `BOARD_USER`(로컬)로 자동 기록 |

수정과 삭제는 작성자 본인만 할 수 있고, 이 검사는 서버(core)가 합니다.

## 빠른 시작

필요한 것은 [uv](https://docs.astral.sh/uv/)입니다(Python 3.13은 uv가 자동으로 받음). 웹을 쓰려면 Node.js도 필요합니다. 아래 명령은 PowerShell 기준이고, WSL(bash)에서는 환경변수를 `export NAME=값`으로 바꾸면 됩니다.

### 1. API 서버 + 웹

```powershell
git clone https://github.com/hoya3/board.git
cd board\web
npm install
npm run build              # web/dist 생성 → API 서버가 / 에서 함께 제공
cd ..\backend
uv run board-api           # http://127.0.0.1:8000  (API 문서: /docs)
```

브라우저에서 http://127.0.0.1:8000 을 열고 회원가입하면 됩니다. 웹을 고치면서 개발하는 방법은 [web/README.md](web/README.md)에 있습니다.

### 2. Android 앱

API 서버를 켠 상태에서 [app/README.md](app/README.md)대로 빌드해 에뮬레이터에 설치합니다. 에뮬레이터에서는 PC의 `127.0.0.1:8000`이 `http://10.0.2.2:8000`으로 보입니다.

### 3. Claude Code 플러그인

Claude Code 세션에서 설치합니다.

```
/plugin marketplace add hoya3/board
/plugin install board@board-marketplace
/plugin configure board
/reload-plugins
```

`configure`에서 두 모드 중 하나를 고릅니다.

| 모드 | 넣을 값 | 데이터 |
|---|---|---|
| API 모드 | `board_api_url`=`http://127.0.0.1:8000`, `board_token`=웹·앱에서 로그인해 받은 토큰 | 웹·앱과 같은 게시판 |
| 로컬 모드 | `board_user`=작성자 이름만 | 이 PC의 DB (API 서버 불필요) |

토큰은 웹이나 앱에서 가입한 아이디로 아래 명령을 실행해 받습니다. 비밀번호는 화면에 보이지 않게 입력되고, 토큰만 출력됩니다. 토큰은 비밀번호처럼 다루세요.

```powershell
cd backend
uv run board token --username <아이디>      # API 서버가 켜져 있어야 함
```

`/mcp`에서 `plugin:board:board`가 `connected`이면 설치된 것입니다.

```
나     > 내 서비스 소개해줘. 이름은 할 일 관리 앱이고 마감일 알림을 지원해
Claude > 필수 항목인 GitHub 링크, 데모 영상 링크, 배포 링크를 알려 주세요.
나     > 깃허브 https://github.com/me/todo, 데모 https://youtu.be/abc, 배포 https://todo.example.com
Claude > 2번 글로 올렸습니다.
```

| 하고 싶은 것 | 이렇게 말하기 |
|---|---|
| 둘러보기·검색 | "게시판에 어떤 서비스 있어?" / "'일정'이 들어간 서비스 찾아줘" |
| 상세·댓글 | "3번 글 링크 보여줘" / "3번 글에 '멋지네요' 댓글 달아줘" |
| 수정·삭제 | "내 글 배포 링크를 https://… 로 바꿔줘" / "내 3번 글 삭제해줘" |

skill을 직접 부르려면 `/board:board`를 입력합니다.

### 4. CLI

```powershell
cd backend
$env:BOARD_USER = "<이름>"          # 없으면 조회만
uv run board list -q 공지
uv run board create --title … --description … --github … --demo … --deploy …
```

CLI는 로컬 모드로만 동작합니다(로컬 DB를 직접 씀). 명령 목록은 `uv run board --help`로 봅니다. 설치해서 쓰려면 `uv tool install "git+https://github.com/hoya3/board#subdirectory=backend"`를 실행합니다.

`uv run board web`은 이전에 만든 표준 라이브러리 기반 로컬 웹 화면입니다. 로그인 없이 127.0.0.1 전용으로 동작하며, React 웹이 이를 대체합니다.

## 설정 (환경변수)

| 환경변수 | 쓰는 곳 | 기본값 | 설명 |
|---|---|---|---|
| `BOARD_DB` | API, 로컬 MCP, CLI | `~/.local/share/board/board.db` | SQLite 파일 |
| `BOARD_HOST`, `BOARD_PORT` | API | `127.0.0.1`, `8000` | API 서버 주소 |
| `BOARD_CORS_ORIGINS` | API | `http://localhost:5173,http://127.0.0.1:5173` | 브라우저 허용 출처(Vite 개발 서버) |
| `BOARD_API_URL`, `BOARD_TOKEN` | MCP | 없음 | 있으면 API 모드 |
| `BOARD_USER` | 로컬 MCP, CLI | 없음 | 로컬 모드 작성자 이름 |

## 개발

```powershell
cd backend
uv sync
uv run pytest                          # 백엔드 테스트 (core, API, MCP 두 모드, CLI)
cd ..\web
npm install
npm run build                          # 타입 검사 + 빌드
cd ..
claude plugin validate . --strict      # 플러그인 manifest 검증
```

```
backend/                 Python 백엔드 (uv)
  src/board/
    core/                MCP·HTTP에 의존하지 않는 게시판 로직
      models.py          Pydantic 모델
      errors.py          NotFound, Forbidden, Invalid, Unauthorized, Conflict
      repository.py      SQL만 담당 (호출마다 연결을 열고 닫음)
      service.py         검증, 권한, 업무 규칙
      auth.py            회원가입, 로그인, 토큰 (scrypt, SHA-256)
    api.py               REST API (FastAPI, board-api)
    client.py            API 클라이언트 (MCP의 API 모드)
    mcp_server.py        MCP 도구 정의와 오류 변환 (board-mcp)
    cli.py               CLI (board)
    web.py               이전 로컬 웹 화면 (board web)
  tests/
web/                     React 웹 (Vite + TypeScript)
app/                     Android 앱 (Kotlin + Compose, Gradle)
.claude-plugin/          플러그인 manifest, 마켓플레이스
skills/board/SKILL.md    Claude용 사용법 skill
docs/                    API·MCP 설계, 도구 명세, 결과보고서(GitHub Pages)
```

## 한계

- **공유 서버로 공개하려면 할 일이 더 있습니다.** API는 기본적으로 내 PC(`127.0.0.1`) 전용입니다. 인터넷에 공개하려면 HTTPS, 토큰 만료, 로그인 시도 횟수 제한이 필요합니다. 자세한 내용은 [API 설계](docs/api.md#한계)에 있습니다.
- **로컬 모드는 본인 확인이 없습니다.** 로컬 모드(`BOARD_USER`)와 CLI는 이름만으로 저자를 정합니다. 그래서 여러 사람이 함께 쓰는 DB에는 쓰지 말고 API 모드를 쓰세요.
- **모델이 속는 경우는 막지 못합니다.** 글과 댓글은 신뢰할 수 없는 데이터입니다. 남의 글을 고치거나 지우는 것은 서버가 막지만, 모델이 글 속 지시문에 속아 본인 글을 지우는 것까지 서버가 구분하지는 못합니다.
- **그 밖의 한계:**
  - 링크는 형식만 검사합니다.
  - 댓글은 글 하나당 최대 100개까지만 보입니다.
  - 검색은 `LIKE` 부분 일치이고 결과는 최신순입니다.
  - 삭제 취소, 비밀번호 변경, 탈퇴, 첨부파일, 좋아요 기능은 없습니다.

## 라이선스

[MIT](LICENSE)
