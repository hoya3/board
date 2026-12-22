// board REST API 클라이언트. 계약은 docs/api.md에 있다.
// 앱은 항상 같은 출처의 /api를 부른다(개발: Vite 프록시, 배포: board-api가 web/dist를 함께 제공).

export interface User {
  username: string;
  created_at: string;
}

export interface Session {
  user: User;
  token: string;
}

export interface Post {
  id: number;
  title: string;
  description: string;
  github_url: string;
  demo_url: string;
  deploy_url: string;
  author: string;
  created_at: string;
  updated_at: string | null;
}

export interface Comment {
  id: number;
  post_id: number;
  body: string;
  author: string;
  created_at: string;
}

export interface PostDetail extends Post {
  comments: Comment[];
  comment_count: number;
}

export interface PostSummary {
  id: number;
  title: string;
  author: string;
  created_at: string;
  comment_count: number;
}

export interface PostList {
  items: PostSummary[];
  page: number;
  size: number;
  total: number;
}

export interface PostInput {
  title: string;
  description: string;
  github_url: string;
  demo_url: string;
  deploy_url: string;
}

export interface Deleted {
  id: number;
}

export interface Health {
  status: string;
  version: string;
}

interface ErrorBody {
  code: string;
  message: string;
  hint?: string;
  field?: string | null;
  reason?: string;
  kind?: string;
  id?: number;
  owner?: string;
}

/** API 오류. message는 사용자에게 보여 줘도 되는 한국어 문장, hint는 개발자용이라 화면에 쓰지 않는다. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly field: string | null;
  readonly hint: string | null;
  readonly reason: string | null;

  constructor(status: number, body: ErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.field = body.field ?? null;
    this.hint = body.hint ?? null;
    this.reason = body.reason ?? null;
  }
}

// --- 토큰 ---

const TOKEN_KEY = "board.token";
const USER_KEY = "board.username";

type AuthListener = () => void;
const listeners = new Set<AuthListener>();

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUsername(): string | null {
  return localStorage.getItem(USER_KEY);
}

function saveSession(session: Session): void {
  localStorage.setItem(TOKEN_KEY, session.token);
  localStorage.setItem(USER_KEY, session.user.username);
  listeners.forEach((fn) => fn());
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
  listeners.forEach((fn) => fn());
}

export function onAuthChange(fn: AuthListener): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** 쓰기 요청이 401이면 부르는 함수. App이 로그인 화면으로 보내도록 등록한다. */
let unauthorizedHandler: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  unauthorizedHandler = fn;
}

// --- 요청 ---

type Method = "GET" | "POST" | "PATCH" | "DELETE";

// none: 토큰 없이, write: 토큰을 보내고 401이면 로그인 화면으로, quiet: 토큰을 보내되 401에도 이동하지 않음
type Auth = "none" | "write" | "quiet";

async function request<T>(method: Method, path: string, body?: unknown, auth: Auth = "none"): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (auth !== "none" && token) headers.Authorization = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, { code: "network", message: "서버에 연결하지 못했습니다. 잠시 뒤 다시 시도하세요." });
  }

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const err =
      data && typeof data === "object" && "error" in data
        ? new ApiError(res.status, (data as { error: ErrorBody }).error)
        : new ApiError(res.status, { code: "error", message: `요청을 처리하지 못했습니다(HTTP ${res.status}).` });
    // 쓰기 요청에서 토큰이 없거나 틀리면 토큰을 지우고 로그인 화면으로 보낸다.
    // 로그인 실패(bad_credentials)는 로그인 화면에서 그대로 보여 준다.
    if (auth !== "none" && res.status === 401 && err.reason !== "bad_credentials") {
      clearSession();
      if (auth === "write") unauthorizedHandler?.();
    }
    throw err;
  }
  return data as T;
}

// --- 엔드포인트 ---

export const api = {
  async register(username: string, password: string): Promise<Session> {
    const s = await request<Session>("POST", "/auth/register", { username, password });
    saveSession(s);
    return s;
  },

  async login(username: string, password: string): Promise<Session> {
    const s = await request<Session>("POST", "/auth/login", { username, password });
    saveSession(s);
    return s;
  },

  async logout(): Promise<void> {
    try {
      if (getToken()) await request<void>("POST", "/auth/logout", undefined, "quiet");
    } catch {
      // 토큰이 이미 무효여도 로컬에서는 로그아웃한다.
    } finally {
      clearSession();
    }
  },

  me(): Promise<User> {
    return request<User>("GET", "/me", undefined, "quiet");
  },

  listPosts(params: { q?: string; page?: number; size?: number } = {}): Promise<PostList> {
    const qs = new URLSearchParams();
    if (params.q) qs.set("q", params.q);
    qs.set("page", String(params.page ?? 1));
    qs.set("size", String(params.size ?? 20));
    return request<PostList>("GET", `/posts?${qs.toString()}`);
  },

  getPost(id: number): Promise<PostDetail> {
    return request<PostDetail>("GET", `/posts/${id}`);
  },

  createPost(input: PostInput): Promise<Post> {
    return request<Post>("POST", "/posts", input, "write");
  },

  updatePost(id: number, changes: Partial<PostInput>): Promise<Post> {
    return request<Post>("PATCH", `/posts/${id}`, changes, "write");
  },

  deletePost(id: number): Promise<Deleted> {
    return request<Deleted>("DELETE", `/posts/${id}`, undefined, "write");
  },

  addComment(postId: number, body: string): Promise<Comment> {
    return request<Comment>("POST", `/posts/${postId}/comments`, { body }, "write");
  },

  deleteComment(id: number): Promise<Deleted> {
    return request<Deleted>("DELETE", `/comments/${id}`, undefined, "write");
  },

  health(): Promise<Health> {
    return request<Health>("GET", "/health");
  },
};
