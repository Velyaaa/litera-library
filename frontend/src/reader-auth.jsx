import React, { useEffect, useRef, useState } from "react";
import { ArrowRight, X } from "lucide-react";
import {
  Button,
  ErrorState,
  PasswordInput,
  RememberLogin,
  useAuth,
} from "./shared";
import { Link } from "react-router-dom";

export function ReaderLogin({ onClose }) {
  const dialog = useRef(null),
    { signIn } = useAuth();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(null);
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
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const data = new FormData(event.currentTarget);
    try {
      await signIn(
        data.get("email"),
        data.get("password"),
        data.has("remember"),
      );
      onClose();
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      className="reader-login-dialog"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      aria-labelledby="reader-login-title"
    >
      <button
        className="icon close-dialog"
        onClick={onClose}
        disabled={busy}
        aria-label="Закрити вхід"
      >
        <X size={18} />
      </button>
      <div className="eyebrow">ВАША БІБЛІОТЕКА</div>
      <h2 id="reader-login-title">Продовжуйте з того ж місця</h2>
      <p>
        Увійдіть, щоб зберігати прогрес і закладки та продовжувати читання на
        іншому пристрої.
      </p>
      <form onSubmit={submit}>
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
        <PasswordInput
          name="password"
          autoComplete="current-password"
          maxLength={128}
          required
        />
        <RememberLogin />
        {error && <ErrorState message={error} />}
        <Button busy={busy} type="submit">
          Увійти <ArrowRight size={17} />
        </Button>
      </form>
      <Link className="text-button" to="/account" onClick={onClose}>
        Створити акаунт або відновити пароль
      </Link>
    </dialog>
  );
}
