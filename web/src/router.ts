// 아주 작은 해시 라우터: #/, #/posts/12, #/posts/new, #/posts/12/edit, #/login, #/register
import { useEffect, useState } from "react";

export type Route =
  | { name: "list"; q: string; page: number }
  | { name: "detail"; id: number }
  | { name: "new" }
  | { name: "edit"; id: number }
  | { name: "login"; next: string }
  | { name: "register"; next: string }
  | { name: "notFound" };

/** next 값은 앱 안의 해시 경로(/로 시작)만 받는다. 다른 사이트로 보내는 열린 리다이렉트를 막는다. */
function safeNext(value: string | null): string {
  if (value && value.startsWith("/") && !value.startsWith("//")) return value;
  return "/";
}

export function parseHash(hash: string): Route {
  const raw = hash.replace(/^#/, "") || "/";
  const [path, query = ""] = raw.split("?", 2);
  const params = new URLSearchParams(query);
  const parts = path.split("/").filter(Boolean);

  if (parts.length === 0) {
    const page = Number.parseInt(params.get("page") ?? "1", 10);
    return { name: "list", q: params.get("q") ?? "", page: Number.isFinite(page) && page > 0 ? page : 1 };
  }
  if (parts[0] === "login" && parts.length === 1) return { name: "login", next: safeNext(params.get("next")) };
  if (parts[0] === "register" && parts.length === 1) return { name: "register", next: safeNext(params.get("next")) };
  if (parts[0] === "posts") {
    if (parts.length === 2 && parts[1] === "new") return { name: "new" };
    const id = /^\d+$/.test(parts[1] ?? "") ? Number(parts[1]) : NaN;
    if (Number.isSafeInteger(id) && id > 0) {
      if (parts.length === 2) return { name: "detail", id };
      if (parts.length === 3 && parts[2] === "edit") return { name: "edit", id };
    }
  }
  return { name: "notFound" };
}

/** 현재 해시 경로(#을 뺀 것). 로그인 뒤 돌아올 곳으로 쓴다. */
export function currentPath(): string {
  return window.location.hash.replace(/^#/, "") || "/";
}

export function href(path: string): string {
  return `#${path}`;
}

export function navigate(path: string, opts: { replace?: boolean } = {}): void {
  const target = href(path);
  if (opts.replace) {
    window.history.replaceState(null, "", target);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } else {
    window.location.hash = path;
  }
}

export function loginPath(next = currentPath()): string {
  return `/login?next=${encodeURIComponent(next)}`;
}

export function listPath(q: string, page: number): string {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (page > 1) params.set("page", String(page));
  const qs = params.toString();
  return qs ? `/?${qs}` : "/";
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
