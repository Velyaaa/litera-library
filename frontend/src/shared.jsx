import React, {
  createContext,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import {
  BookOpen,
  Library,
  LoaderCircle,
  AlertCircle,
  Check,
  X,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
} from "lucide-react";
const Auth = createContext(null);
async function request(path, options) {
  try {
    return await fetch(path, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error(
      "Немає з’єднання із сервером. Перевірте інтернет і повторіть спробу.",
    );
  }
}
export function Provider({ children }) {
  const [user, setUser] = useState(null),
    [toast, setToast] = useState(null),
    [revision, setRevision] = useState(0);
  const [ready, setReady] = useState(false),
    [sessionError, setSessionError] = useState(null);
  const sessionVersion = useRef(0),
    userRef = useRef(null);
  function updateUser(value) {
    userRef.current = value;
    setUser(value);
  }
  function forgetSession() {
    sessionVersion.current++;
    updateUser(null);
  }
  async function restoreSession() {
    const version = sessionVersion.current;
    try {
      const response = await request("/auth/session", {
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok)
        throw new Error(
          "Не вдалося перевірити вхід. Перевірте з’єднання й повторіть спробу.",
        );
      const result = await response.json();
      if (version !== sessionVersion.current) return;
      if (userRef.current && !result.user)
        setToast({
          text: "Сесію завершено. Увійдіть повторно, щоб продовжити.",
          error: true,
        });
      updateUser(result.user);
      setSessionError(null);
      setReady(true);
    } catch (error) {
      if (version === sessionVersion.current) setSessionError(error.message);
    }
  }
  useEffect(() => {
    restoreSession();
    const focus = () => {
      if (document.visibilityState === "visible") restoreSession();
    };
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", focus);
    return () => {
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", focus);
    };
  }, []);
  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), 6500);
    return () => clearTimeout(id);
  }, [toast]);
  async function api(path, options = {}) {
    const version = sessionVersion.current;
    const headers = { ...options.headers, "X-Library-Client": "web" };
    if (options.body && !(options.body instanceof FormData))
      headers["Content-Type"] = "application/json";
    const response = await request(path, {
      ...options,
      credentials: "same-origin",
      headers,
      body:
        options.body instanceof FormData
          ? options.body
          : options.body
            ? JSON.stringify(options.body)
            : undefined,
    });
    if (!response.ok) {
      let result;
      try {
        result = await response.json();
      } catch {}
      if (
        response.status === 401 &&
        userRef.current &&
        version === sessionVersion.current
      ) {
        forgetSession();
        setToast({
          text: "Сесію завершено. Увійдіть повторно, щоб продовжити.",
          error: true,
        });
      }
      const error = new Error(
        Array.isArray(result?.detail)
          ? result.detail.map((x) => x.msg).join(" ")
          : result?.detail || "Не вдалося виконати запит. Спробуйте ще раз.",
      );
      error.status = response.status;
      throw error;
    }
    return options.blob
      ? response.blob()
      : response.status === 204
        ? null
        : response.json();
  }
  async function signIn(email, password, remember = false) {
    const r = await request("/auth/browser-login", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-Library-Client": "web",
      },
      body: JSON.stringify({ email, password, remember }),
    });
    const result = await r.json();
    if (!r.ok)
      throw new Error(
        typeof result.detail === "string"
          ? result.detail
          : "Перевірте пошту та пароль.",
      );
    sessionVersion.current++;
    updateUser(result);
  }
  async function signUp(data) {
    const result = await api("/auth/browser-register", { method: "POST", body: data });
    sessionVersion.current++;
    updateUser(result);
  }
  async function signOut() {
    try {
      await api("/auth/browser-logout", { method: "POST" });
      forgetSession();
      return true;
    } catch (error) {
      setToast({
        text: "Не вдалося вийти з акаунта. Перевірте з’єднання та повторіть спробу.",
        error: true,
      });
      return false;
    }
  }
  if (!ready)
    return (
      <main className="session-check">
        {sessionError ? (
          <>
            <ErrorState message={sessionError} retry={restoreSession} />
            <Button variant="secondary" onClick={() => setReady(true)}>
              Відкрити без входу
            </Button>
          </>
        ) : (
          <Loading />
        )}
      </main>
    );
  return (
    <Auth.Provider
      value={{
        api,
        user,
        signIn,
        signUp,
        signOut,
        updateUser,
        forgetSession,
        notify: (text, error = false) => setToast({ text, error }),
        revision,
        changed: () => setRevision((r) => r + 1),
      }}
    >
      {children}
      {toast && (
        <div className={"toast " + (toast.error ? "error" : "")} role="status">
          {toast.error ? <AlertCircle size={19} /> : <Check size={19} />}
          <span>{toast.text}</span>
          <button
            className="icon"
            onClick={() => setToast(null)}
            aria-label="Закрити повідомлення"
          >
            <X size={16} />
          </button>
        </div>
      )}
    </Auth.Provider>
  );
}
export function useAuth() {
  return useContext(Auth);
}
export function PasswordInput({ label = "Пароль", id: suppliedId, ...props }) {
  const generatedId = useId();
  const id = suppliedId || generatedId;
  const [visible, setVisible] = useState(false);
  return (
    <div className="password-field">
      <label htmlFor={id}>{label}</label>
      <div className="password-control">
        <input {...props} id={id} type={visible ? "text" : "password"} />
        <button
          type="button"
          className="password-toggle"
          disabled={props.disabled}
          aria-label={`${visible ? "Приховати" : "Показати"} пароль: ${label.toLowerCase()}`}
          aria-controls={id}
          aria-pressed={visible}
          title={visible ? "Приховати пароль" : "Показати пароль"}
          onClick={() => setVisible((value) => !value)}
        >
          {visible ? (
            <EyeOff size={19} aria-hidden="true" />
          ) : (
            <Eye size={19} aria-hidden="true" />
          )}
        </button>
      </div>
    </div>
  );
}
export function RememberLogin() {
  return (
    <label className="remember-login">
      <input type="checkbox" name="remember" />
      Запам’ятати мене на 14 днів
    </label>
  );
}
export function useData(path, deps = []) {
  const { api, revision, user } = useAuth();
  const owner = user?.id ?? null;
  const [state, setState] = useState({
    data: null,
    loading: true,
    error: null,
    owner,
  });
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setState((s) => ({
      ...s,
      data: s.owner === owner ? s.data : null,
      owner,
      loading: true,
      error: null,
    }));
    api(path, { signal: controller.signal })
      .then((data) => {
        if (active) setState({ data, loading: false, error: null, owner });
      })
      .catch((e) => {
        if (active && e.name !== "AbortError")
          setState({ data: null, loading: false, error: e.message, owner });
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [path, revision, retry, owner, ...deps]);
  return {
    ...(state.owner === owner
      ? state
      : { data: null, loading: true, error: null }),
    retry: () => setRetry((x) => x + 1),
  };
}
export function useDebounce(value) {
  const [result, setResult] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setResult(value), 300);
    return () => clearTimeout(id);
  }, [value]);
  return result;
}
export function Button({ children, busy = false, variant = "", ...props }) {
  return (
    <button
      className={"btn " + variant}
      {...props}
      aria-busy={busy}
      disabled={props.disabled || busy}
    >
      {busy ? <LoaderCircle className="spin" size={17} /> : null}
      {children}
    </button>
  );
}
export function ErrorState({ message, retry }) {
  return (
    <div className="error-panel" role="alert">
      <AlertCircle size={20} />
      <span>{message}</span>
      {retry && (
        <button className="text-button" onClick={retry}>
          Повторити
        </button>
      )}
    </div>
  );
}
export function Empty({
  title = "Поки нічого немає",
  text = "Тут з’являться ваші записи.",
  children,
}) {
  return (
    <div className="empty">
      <Library size={32} strokeWidth={1.3} />
      <h3>{title}</h3>
      <p>{text}</p>
      {children}
    </div>
  );
}
export function Loading() {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={22} /> Завантажуємо…
    </div>
  );
}
export function Badge({ active, children }) {
  return (
    <span className={"badge " + (active ? "green" : "gray")}>
      {children || (active ? "Опубліковано" : "Чернетка")}
    </span>
  );
}
export function Pager({ data, onPage }) {
  if (!data || data.total <= data.page_size) return null;
  const pages = Math.ceil(data.total / data.page_size);
  return (
    <nav className="pager" aria-label="Сторінки списку">
      <span>
        {(data.page - 1) * data.page_size + 1}–
        {Math.min(data.page * data.page_size, data.total)} з {data.total}
      </span>
      <div>
        <button
          className="icon"
          disabled={data.page === 1}
          onClick={() => onPage(data.page - 1)}
          aria-label="Попередня сторінка"
        >
          <ChevronLeft size={19} />
        </button>
        <span>
          Сторінка {data.page} / {pages}
        </span>
        <button
          className="icon"
          disabled={data.page >= pages}
          onClick={() => onPage(data.page + 1)}
          aria-label="Наступна сторінка"
        >
          <ChevronRight size={19} />
        </button>
      </div>
    </nav>
  );
}
export function Modal({
  title,
  children,
  onCancel,
  onConfirm,
  confirm = "Підтвердити",
  danger = false,
  busy = false,
}) {
  const dialog = React.useRef(null);
  useEffect(() => {
    const trigger = document.activeElement;
    const element = dialog.current;
    element.showModal();
    return () => {
      element.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
      aria-labelledby="dialog-title"
    >
      <h2 id="dialog-title">{title}</h2>
      <div className="dialog-content">{children}</div>
      <div className="dialog-actions">
        <Button variant="secondary" disabled={busy} onClick={onCancel}>
          Скасувати
        </Button>
        <Button
          variant={danger ? "danger" : ""}
          busy={busy}
          onClick={onConfirm}
        >
          {confirm}
        </Button>
      </div>
    </dialog>
  );
}
export function Cover({ url, title, version = "", small = false }) {
  const { api, user } = useAuth();
  const [src, setSrc] = useState(null);
  useEffect(() => {
    setSrc(null);
    if (!url) return;
    let active = true,
      objectUrl;
    api(url + (url.includes("?") ? "&" : "?") + "v=" + version, { blob: true })
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (active) setSrc(objectUrl);
      })
      .catch(() => {});
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url, version, user?.id]);
  return (
    <div className={"cover " + (small ? "small" : "")}>
      {src ? (
        <img src={src} alt={"Обкладинка: " + title} />
      ) : (
        <BookOpen size={small ? 20 : 42} strokeWidth={1.1} />
      )}
    </div>
  );
}
export async function download(api, url, format, title = "book") {
  const blob = await api(url, { blob: true });
  const src = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = src;
  let name =
    title
      .normalize("NFC")
      .replace(/[\x00-\x1f\x7f<>:"/\\|?*]/g, "-")
      .replace(/^[ .]+|[ .]+$/g, "") || "book";
  const characters = Array.from(name);
  while (new TextEncoder().encode(characters.join("")).length > 200)
    characters.pop();
  name = characters.join("").replace(/[ .]+$/g, "") || "book";
  if (/^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)/i.test(name))
    name = "_" + name;
  link.download = name + "." + format.toLowerCase();
  link.click();
  setTimeout(() => URL.revokeObjectURL(src), 10000);
}
export function PageHeading({ eyebrow, title, text, children }) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {text && <p>{text}</p>}
      </div>
      <div>{children}</div>
    </div>
  );
}
export const actions = {
  create: "Створено книгу",
  update: "Оновлено дані книги",
  delete: "Видалено запис",
  "upload-file": "Завантажено файл",
  "upload-cover": "Оновлено обкладинку",
  "remove-cover": "Видалено обкладинку",
  "remove-file": "Видалено файл книги",
  block: "Заблоковано користувача",
  unblock: "Відновлено доступ",
  approve: "Опубліковано відгук",
  unapprove: "Приховано відгук",
};
export function actionName(action) {
  return actions[action] || action;
}
export function date(value) {
  return value
    ? new Date(value + (value.endsWith("Z") ? "" : "Z")).toLocaleString(
        "uk-UA",
        {
          day: "2-digit",
          month: "short",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        },
      )
    : "—";
}
