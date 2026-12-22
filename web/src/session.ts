// 로그인 상태(아이디)를 React에서 읽는 훅
import { useSyncExternalStore } from "react";
import { getStoredUsername, getToken, onAuthChange } from "./api";

function subscribe(fn: () => void): () => void {
  const off = onAuthChange(fn);
  // 다른 탭에서 로그인·로그아웃하면 따라간다.
  window.addEventListener("storage", fn);
  return () => {
    off();
    window.removeEventListener("storage", fn);
  };
}

function snapshot(): string | null {
  return getToken() ? getStoredUsername() : null;
}

/** 로그인한 사용자의 아이디, 없으면 null */
export function useUsername(): string | null {
  return useSyncExternalStore(subscribe, snapshot);
}
