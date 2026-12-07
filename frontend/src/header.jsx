import React, { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { ArrowRight, BookOpen } from "lucide-react";
import { useAuth } from "./shared";
import { ReaderLogin } from "./reader-auth";

export function PublicHeader() {
  const { user } = useAuth();
  const [login, setLogin] = useState(false);
  return (
    <>
      <header className="public-header">
        <Link to="/" className="brand">
          <BookOpen size={25} /> Літера
        </Link>
        <nav aria-label="Основна навігація">
          <NavLink to="/" end>
            Каталог
          </NavLink>
          <NavLink to="/my-reading">Моє читання</NavLink>
          <NavLink to="/favorites">Обране</NavLink>
          <NavLink to="/account">Мій кабінет</NavLink>
          {user?.role === "Admin" && (
            <Link to="/admin">
              Адміністрування <ArrowRight size={15} />
            </Link>
          )}
          {!user && (
            <button className="public-login" onClick={() => setLogin(true)}>
              Увійти
            </button>
          )}
        </nav>
      </header>
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
    </>
  );
}
