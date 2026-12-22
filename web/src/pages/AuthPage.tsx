import { useState, type FormEvent } from "react";
import { ApiError, api } from "../api";
import { Alert, errorMessage } from "../components";
import { href, navigate } from "../router";

type Mode = "login" | "register";

export default function AuthPage({ mode, next }: { mode: Mode; next: string }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<{ field: "username" | "password"; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";
  const nextQuery = next !== "/" ? `?next=${encodeURIComponent(next)}` : "";

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setFieldError(null);
    try {
      if (isLogin) await api.login(username.trim(), password);
      else await api.register(username.trim(), password);
      navigate(next, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && (err.field === "username" || err.field === "password")) {
        setFieldError({ field: err.field, message: err.message });
      } else {
        setError(errorMessage(err));
      }
      setBusy(false);
    }
  }

  const userErr = fieldError?.field === "username" ? fieldError.message : null;
  const passErr = fieldError?.field === "password" ? fieldError.message : null;

  return (
    <section className="auth">
      <h1 className="page-title">{isLogin ? "로그인" : "회원가입"}</h1>
      <p className="page-desc">
        {isLogin ? "글과 댓글을 쓰려면 로그인하세요." : "가입하면 바로 로그인됩니다."}
      </p>

      {error && <Alert>{error}</Alert>}

      <form className="card form" onSubmit={onSubmit}>
        <div className="field">
          <label htmlFor="username" className="field-label">
            아이디
          </label>
          <input
            id="username"
            className={`input${userErr ? " input-error" : ""}`}
            autoComplete="username"
            required
            minLength={1}
            maxLength={20}
            pattern={isLogin ? undefined : "[0-9A-Za-z가-힣_\\-]+"}
            title={isLogin ? undefined : "한글, 영문, 숫자, _, -만 쓸 수 있습니다."}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            aria-invalid={userErr ? true : undefined}
            aria-describedby={userErr ? "username-error" : isLogin ? undefined : "username-help"}
            autoFocus
          />
          {userErr ? (
            <p id="username-error" className="field-error">
              {userErr}
            </p>
          ) : (
            !isLogin && (
              <p id="username-help" className="field-help">
                1~20자, 한글·영문·숫자·_·-
              </p>
            )
          )}
        </div>
        <div className="field">
          <label htmlFor="password" className="field-label">
            비밀번호
          </label>
          <input
            id="password"
            type="password"
            className={`input${passErr ? " input-error" : ""}`}
            autoComplete={isLogin ? "current-password" : "new-password"}
            required
            minLength={isLogin ? undefined : 8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={passErr ? true : undefined}
            aria-describedby={passErr ? "password-error" : isLogin ? undefined : "password-help"}
          />
          {passErr ? (
            <p id="password-error" className="field-error">
              {passErr}
            </p>
          ) : (
            !isLogin && (
              <p id="password-help" className="field-help">
                8~128자
              </p>
            )
          )}
        </div>
        <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "잠시만요…" : isLogin ? "로그인" : "가입하기"}
        </button>
      </form>

      <p className="auth-switch">
        {isLogin ? (
          <>
            아직 계정이 없나요? <a href={href(`/register${nextQuery}`)}>회원가입</a>
          </>
        ) : (
          <>
            이미 계정이 있나요? <a href={href(`/login${nextQuery}`)}>로그인</a>
          </>
        )}
      </p>
    </section>
  );
}
