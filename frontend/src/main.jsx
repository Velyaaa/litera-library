import React, { useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  createBrowserRouter,
  RouterProvider,
  useLocation,
} from "react-router-dom";
import { Provider } from "./shared";
import { Catalog, BookDetails, NotFound } from "./public";
import { Admin } from "./admin";
import { Reader } from "./reader";
import { ReadingHistory } from "./reading-history";
import { Account } from "./account";
import { PersonalList } from "./personal";
import "./personal.css";
import "./style.css";
import "./public-theme.css";
import "./password-input.css";
function App() {
  const path = useLocation().pathname;
  useEffect(() => {
    window.scrollTo(0, 0);
    const titles = {
      "/": "Каталог книг",
      "/account": "Мій кабінет",
      "/favorites": "Обране",
      "/my-reviews": "Мої відгуки",
      "/my-reading": "Моє читання",
    };
    document.title =
      (path.startsWith("/admin")
        ? "Адміністрування"
        : titles[path] ||
          (/^\/book\/\d+$/.test(path)
            ? "Книга"
            : /^\/read\/\d+$/.test(path)
              ? "Читання"
              : "Сторінку не знайдено")) + " — Літера";
    const main = document.querySelector("main");
    if (main) {
      main.id = "main-content";
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }
  }, [path]);
  const page = /^\/read\/\d+$/.test(path) ? (
    <Reader />
  ) : path === "/my-reading" ? (
    <ReadingHistory />
  ) : path === "/account" ? (
    <Account />
  ) : path === "/favorites" || path === "/my-reviews" ? (
    <PersonalList reviews={path === "/my-reviews"} key={path} />
  ) : /^\/admin(?:\/(?:catalog(?:\/(?:\d+|new))?|readers|moderation|log|logout))?$/.test(
      path,
    ) ? (
    <Admin />
  ) : /^\/book\/\d+$/.test(path) ? (
    <BookDetails />
  ) : path === "/" ? (
    <Catalog />
  ) : (
    <NotFound />
  );
  return path.startsWith("/admin") || /^\/read\/\d+$/.test(path) ? (
    page
  ) : (
    <div className="public-site">
      <a className="skip-link" href="#main-content">
        Перейти до основного вмісту
      </a>
      {page}
    </div>
  );
}
const router = createBrowserRouter([{ path: "/*", element: <App /> }]);
createRoot(document.getElementById("root")).render(
  <Provider>
    <RouterProvider router={router} />
  </Provider>,
);
