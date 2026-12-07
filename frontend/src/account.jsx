import React, { useEffect, useId, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { PublicHeader } from "./header";
import { PersonalNav } from "./personal";
import {
  Button,
  ErrorState,
  PasswordInput,
  RememberLogin,
  useAuth,
} from "./shared";

export function Account() {
  const { user } = useAuth();
  return (
    <>
      <PublicHeader />
      <main className="public-main account-main">
        <div className="eyebrow">ВАШ ЧИТАЦЬКИЙ ПРОСТІР</div>
        <h1>Мій кабінет</h1>
        <PersonalNav />
        <AccountForm key={user?.id ?? "guest"} />
      </main>
    </>
  );
}

function PasswordFields() {
  const hint = useId();
  return (
    <>
      <PasswordInput
        aria-describedby={hint}
        label="Новий пароль"
        name="password"
        autoComplete="new-password"
        minLength={8}
        maxLength={128}
        required
      />
      <small id={hint}>
        Від 8 до 128 символів, щонайменше одна літера та цифра.
      </small>
      <PasswordInput
        label="Повторіть пароль"
        name="confirm"
        autoComplete="new-password"
        minLength={8}
        maxLength={128}
        required
      />
    </>
  );
}

function AccountForm() {
  const { user, api, signIn, signUp, signOut, updateUser, forgetSession, notify } =
    useAuth();
  const location = useLocation(),
    navigate = useNavigate();
  const [mode, setMode] = useState("login"),
    [resetToken, setResetToken] = useState(null);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(null);
  useEffect(() => {
    if (location.hash.startsWith("#reset=")) {
      setResetToken(location.hash.slice(7));
      setMode("reset");
      navigate("/account", { replace: true });
    }
  }, [location.hash, navigate]);
  function switchMode(next) {
    setMode(next);
    setError(null);
  }
  async function submit(event) {
    event.preventDefault();
    setError(null);
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    if (mode === "login" && !user) data.remember = data.remember === "on";
    if ("confirm" in data) {
      if (data.password !== data.confirm) {
        setError("Паролі не збігаються.");
        return;
      }
      delete data.confirm;
    }
    setBusy(true);
    try {
      if (mode === "reset") {
        const result = await api("/auth/reset-password", {
          method: "POST",
          body: { password: data.password, token: resetToken },
        });
        forgetSession();
        setResetToken(null);
        setMode("login");
        notify(result.detail);
      } else if (user && mode === "change") {
        const result = await api("/users/me/change-password", {
          method: "POST",
          body: data,
        });
        forgetSession();
        notify(result.detail);
      } else if (user) {
        updateUser(await api("/users/me", { method: "PATCH", body: data }));
        notify("Профіль збережено.");
      } else if (mode === "register") {
        await signUp(data);
        notify("Акаунт створено. Ви увійшли у свій кабінет.");
      } else if (mode === "forgot") {
        const result = await api("/auth/forgot-password", {
          method: "POST",
          body: data,
        });
        notify(result.detail);
        form.reset();
      } else {
        await signIn(data.email, data.password, data.remember);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function logout() {
    setBusy(true);
    try {
      if (await signOut()) notify("Ви вийшли з акаунта.");
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(false);
    }
  }
  async function logoutAll() {
    if (!window.confirm("Завершити вхід на всіх пристроях, включно з цим?"))
      return;
    setBusy(true);
    try {
      await api("/auth/logout-all", { method: "POST" });
      forgetSession();
      notify("Усі сесії завершено.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const reset = mode === "reset",
    change = user && mode === "change";
  return (
    <section className="account-panel">
      <h2>
        {reset
          ? "Встановити новий пароль"
          : user
            ? change
              ? "Зміна пароля"
              : user.full_name
            : mode === "register"
              ? "Створити акаунт"
              : mode === "forgot"
                ? "Відновити доступ"
                : "Увійти в бібліотеку"}
      </h2>
      {user && !reset && <p className="muted">{user.email}</p>}
      {!user && !reset && (
        <div className="account-tabs">
          <button
            type="button"
            disabled={busy}
            aria-pressed={mode === "login"}
            onClick={() => switchMode("login")}
          >
            Вхід
          </button>
          <button
            type="button"
            disabled={busy}
            aria-pressed={mode === "register"}
            onClick={() => switchMode("register")}
          >
            Реєстрація
          </button>
          <button
            type="button"
            disabled={busy}
            aria-pressed={mode === "forgot"}
            onClick={() => switchMode("forgot")}
          >
            Забули пароль?
          </button>
        </div>
      )}
      <form className="personal-form" onSubmit={submit} key={mode}>
        <fieldset disabled={busy}>
          {((!user && mode === "register") || (user && !change && !reset)) && (
            <label>
              Ваше ім’я
              <input
                name="full_name"
                defaultValue={user?.full_name ?? ""}
                autoComplete="name"
                minLength={3}
                maxLength={50}
                required
              />
            </label>
          )}
          {!user && !reset && (
            <label>
              Електронна пошта
              <input
                name="email"
                type="email"
                autoComplete="username"
                maxLength={100}
                required
              />
            </label>
          )}
          {change && (
            <PasswordInput
              label="Поточний пароль"
              name="current_password"
              autoComplete="current-password"
              maxLength={128}
              required
            />
          )}
          {reset || change || (!user && mode === "register") ? (
            <PasswordFields />
          ) : !user && mode === "login" ? (
            <PasswordInput
              name="password"
              autoComplete="current-password"
              maxLength={128}
              required
            />
          ) : null}
          {!user && mode === "login" && <RememberLogin />}
        </fieldset>
        {error && <ErrorState message={error} />}
        <Button type="submit" busy={busy}>
          {reset || change
            ? "Зберегти пароль"
            : user
              ? "Зберегти профіль"
              : mode === "register"
                ? "Зареєструватися"
                : mode === "forgot"
                  ? "Надіслати посилання"
                  : "Увійти"}
        </Button>
      </form>
      {user && !reset && (
        <div className="personal-actions">
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() => switchMode(change ? "profile" : "change")}
          >
            {change ? "До профілю" : "Змінити пароль"}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={logout}>
            Вийти
          </Button>
          <Button variant="secondary" disabled={busy} onClick={logoutAll}>
            Вийти на всіх пристроях
          </Button>
        </div>
      )}
      {reset && (
        <Button
          variant="secondary"
          disabled={busy}
          onClick={() => {
            setResetToken(null);
            switchMode("login");
          }}
        >
          Скасувати відновлення
        </Button>
      )}
    </section>
  );
}
