import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, api, type PostInput } from "../api";
import { Alert, Empty, Loading, errorMessage } from "../components";
import { href, loginPath, navigate } from "../router";

type Field = keyof PostInput;

const FIELDS: {
  name: Field;
  label: string;
  max: number;
  type: "text" | "url" | "textarea";
  placeholder: string;
  help?: string;
}[] = [
  { name: "title", label: "서비스 이름", max: 100, type: "text", placeholder: "예: 할 일 관리 앱" },
  {
    name: "description",
    label: "설명",
    max: 10000,
    type: "textarea",
    placeholder: "무엇을 하는 서비스인지, 어떤 기술로 만들었는지 적어 주세요.",
  },
  {
    name: "github_url",
    label: "GitHub 저장소",
    max: 500,
    type: "url",
    placeholder: "https://github.com/소유자/저장소",
    help: "github.com 주소만 받습니다.",
  },
  { name: "demo_url", label: "데모 영상", max: 500, type: "url", placeholder: "https://youtu.be/…" },
  { name: "deploy_url", label: "배포 사이트", max: 500, type: "url", placeholder: "https://…" },
];

const EMPTY: PostInput = { title: "", description: "", github_url: "", demo_url: "", deploy_url: "" };

export default function PostFormPage({ id, username }: { id?: number; username: string | null }) {
  const editing = id !== undefined;
  const [values, setValues] = useState<PostInput>(EMPTY);
  const original = useRef<PostInput | null>(null);
  const [loading, setLoading] = useState(editing);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [owner, setOwner] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<{ field: Field; message: string } | null>(null);
  const [saving, setSaving] = useState(false);

  // 쓰기 화면은 로그인이 필요하다.
  useEffect(() => {
    if (!username) navigate(loginPath(), { replace: true });
  }, [username]);

  useEffect(() => {
    if (!editing) return;
    let alive = true;
    api
      .getPost(id)
      .then((p) => {
        if (!alive) return;
        const v: PostInput = {
          title: p.title,
          description: p.description,
          github_url: p.github_url,
          demo_url: p.demo_url,
          deploy_url: p.deploy_url,
        };
        original.current = v;
        setValues(v);
        setOwner(p.author);
      })
      .catch((e) => alive && setLoadError(errorMessage(e)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [editing, id]);

  if (!username) return null;
  if (loading) return <Loading />;
  if (loadError) {
    return (
      <Empty title={loadError}>
        <a href={href("/")}>목록으로 가기</a>
      </Empty>
    );
  }
  if (editing && owner !== null && owner !== username) {
    return (
      <Empty title={`이 글은 ${owner}님의 글이라 수정할 수 없습니다.`}>
        <a href={href(`/posts/${id}`)}>글로 돌아가기</a>
      </Empty>
    );
  }

  function update(field: Field, value: string) {
    setValues((v) => ({ ...v, [field]: value }));
    if (fieldError?.field === field) setFieldError(null);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    setFieldError(null);
    try {
      if (editing) {
        // 바뀐 항목만 보낸다(PATCH).
        const changes: Partial<PostInput> = {};
        for (const f of FIELDS) {
          if (values[f.name] !== original.current?.[f.name]) changes[f.name] = values[f.name];
        }
        if (Object.keys(changes).length > 0) await api.updatePost(id, changes);
        navigate(`/posts/${id}`, { replace: true });
      } else {
        const post = await api.createPost(values);
        navigate(`/posts/${post.id}`, { replace: true });
      }
    } catch (err) {
      // 입력값은 그대로 두고 오류만 보여 준다.
      const known = err instanceof ApiError && FIELDS.some((f) => f.name === err.field);
      if (known) {
        const field = (err as ApiError).field as Field;
        setFieldError({ field, message: (err as ApiError).message });
        document.getElementById(`f-${field}`)?.focus();
      } else {
        setFormError(errorMessage(err));
      }
      setSaving(false);
    }
  }

  const cancelHref = href(editing ? `/posts/${id}` : "/");

  return (
    <section className="form-page">
      <h1 className="page-title">{editing ? "소개 글 수정" : "새 서비스 소개"}</h1>
      <p className="page-desc">모든 항목이 필수입니다. 링크는 http:// 또는 https://로 시작해야 합니다.</p>

      {formError && <Alert>{formError}</Alert>}

      <form className="card form" onSubmit={onSubmit}>
        {FIELDS.map((f) => {
          const err = fieldError?.field === f.name ? fieldError.message : null;
          const inputId = `f-${f.name}`;
          const describedBy = [err ? `${inputId}-error` : null, f.help && !err ? `${inputId}-help` : null]
            .filter(Boolean)
            .join(" ");
          const common = {
            id: inputId,
            name: f.name,
            required: true,
            maxLength: f.max,
            placeholder: f.placeholder,
            value: values[f.name],
            className: `input${err ? " input-error" : ""}`,
            "aria-invalid": err ? true : undefined,
            "aria-describedby": describedBy || undefined,
          };
          return (
            <div className="field" key={f.name}>
              <div className="field-label-row">
                <label htmlFor={inputId} className="field-label">
                  {f.label}
                </label>
                {f.type !== "url" && (
                  <span className="counter">
                    {values[f.name].length} / {f.max}
                  </span>
                )}
              </div>
              {f.type === "textarea" ? (
                <textarea {...common} rows={10} onChange={(e) => update(f.name, e.target.value)} />
              ) : (
                <input
                  {...common}
                  type={f.type}
                  inputMode={f.type === "url" ? "url" : undefined}
                  autoComplete="off"
                  spellCheck={f.type === "url" ? false : undefined}
                  onChange={(e) => update(f.name, e.target.value)}
                />
              )}
              {f.help && !err && (
                <p id={`${inputId}-help`} className="field-help">
                  {f.help}
                </p>
              )}
              {err && (
                <p id={`${inputId}-error`} className="field-error">
                  {err}
                </p>
              )}
            </div>
          );
        })}

        <div className="form-actions">
          <a className="btn btn-ghost" href={cancelHref}>
            취소
          </a>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "저장 중…" : editing ? "수정 저장" : "올리기"}
          </button>
        </div>
      </form>
    </section>
  );
}
