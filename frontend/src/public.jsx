import React, { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import {
  BookOpen,
  ArrowLeft,
  Search,
  X,
  Star,
  FileText,
  ExternalLink,
} from "lucide-react";
import {
  useAuth,
  useData,
  useDebounce,
  Button,
  ErrorState,
  Empty,
  Loading,
  Cover,
  Pager,
  download,
} from "./shared";
import { PublicHeader } from "./header";
import { BookFavorite, BookPersonal } from "./personal";
export function Catalog() {
  const location = useLocation();
  const [search, setSearch] = useSearchParams();
  const q = (search.get("q") || "").slice(0, 200),
    category = (search.get("category") || "").slice(0, 50);
  const sort = ["title", "newest", "rating", "year"].includes(
    search.get("sort"),
  )
    ? search.get("sort")
    : "title";
  const rawPage = Number(search.get("page") || 1);
  const page =
    Number.isInteger(rawPage) && rawPage > 0 && rawPage <= 1000000
      ? rawPage
      : 1;
  function update(name, value, replace = false) {
    const next = new URLSearchParams(search);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "page") next.delete("page");
    setSearch(next, { replace });
  }
  const setQ = (value) => update("q", value, true),
    setCategory = (value) => update("category", value);
  const setSort = (value) => update("sort", value),
    setPage = (value) => update("page", value);
  const delayed = useDebounce(q);
  const params = new URLSearchParams({ q: delayed, sort, page, category });
  const state = useData("/books?" + params);
  const cats = useData("/books/categories");
  return (
    <>
      <PublicHeader />
      <main className="public-main">
        <section className="catalog-hero" aria-labelledby="catalog-title">
          <div className="eyebrow">ВАША ОНЛАЙН-БІБЛІОТЕКА</div>
          <h1 className="public-title" id="catalog-title">
            Знайдіть свою наступну історію.
          </h1>
          <p className="lead">
            Шукайте за назвою чи автором, відкривайте нові жанри та обирайте
            книги для себе.
          </p>
          <BookOpen
            className="hero-book"
            size={140}
            strokeWidth={0.8}
            aria-hidden="true"
          />
        </section>
        <div className="catalog-tools">
          <div className="search">
            <Search size={19} />
            <input
              aria-label="Пошук книг"
              placeholder="Назва, автор або жанр"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              maxLength={200}
            />
            {q && (
              <button
                className="icon"
                aria-label="Очистити пошук"
                onClick={() => setQ("")}
              >
                <X size={16} />
              </button>
            )}
          </div>
          <select
            aria-label="Жанр"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="">Усі жанри</option>
            {cats.data?.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
          <select
            aria-label="Сортування"
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="title">За назвою</option>
            <option value="newest">Нещодавно додані</option>
            <option value="rating">За рейтингом</option>
            <option value="year">За роком видання</option>
          </select>
        </div>
        <div
          className="section-label"
          role="status"
          aria-live="polite"
          aria-atomic="true"
        >
          <h2>Каталог книг</h2>
          <span>{state.data?.total ?? "…"} у каталозі</span>
        </div>
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : !state.data.items.length ? (
          <Empty
            title="Книг не знайдено"
            text={
              q || category || page > 1
                ? "Спробуйте інший запит або змініть жанр."
                : "Бібліотека готується до відкриття. Незабаром тут з’являться книги."
            }
          >
            {(q || category || page > 1) && (
              <Button variant="secondary" onClick={() => setSearch({})}>
                Показати всі книги
              </Button>
            )}
          </Empty>
        ) : (
          <div className="book-grid">
            {state.data.items.map((book) => (
              <Link
                to={"/book/" + book.id}
                state={{ catalog: location.pathname + location.search }}
                className="book-card"
                key={book.id}
              >
                <Cover url={book.cover_url} title={book.title} />
                <div className="book-card-body">
                  <span className="category">
                    {book.category || "Література"}
                  </span>
                  <h3>{book.title}</h3>
                  <p>{book.author || "Автор не вказаний"}</p>
                  <div className="book-card-meta">
                    <span>{book.publication_year || "—"}</span>
                    {book.average_rating != null ? (
                      <span className="rating">
                        <Star size={13} />
                        {book.average_rating.toFixed(1)}
                      </span>
                    ) : (
                      <span>{book.file_format || "Без файлу"}</span>
                    )}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
        <Pager data={state.data} onPage={setPage} />
      </main>
      <footer className="public-footer">
        <span className="brand">
          <BookOpen size={20} /> Літера
        </span>
        <span>Простір для ваших історій</span>
      </footer>
    </>
  );
}
export function BookDetails() {
  const location = useLocation();
  const id = location.pathname.split("/").pop();
  const back = location.state?.catalog?.startsWith("/?")
    ? location.state.catalog
    : "/";
  const state = useData("/books/" + id);
  const [page, setPage] = useState(1);
  const reviews = useData("/books/" + id + "/reviews?page=" + page);
  const { api, notify } = useAuth();
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (state.data?.title) document.title = state.data.title + " — Літера";
  }, [state.data?.title]);
  async function getFile() {
    setBusy(true);
    try {
      await download(
        api,
        state.data.file_url,
        state.data.file_format,
        state.data.title,
      );
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PublicHeader />
      <main className="public-main">
        <Link className="back-link" to={back}>
          <ArrowLeft size={16} /> До каталогу
        </Link>
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : (
          <>
            <div className="detail-layout">
              <aside className="book-cover-column">
                <Cover url={state.data.cover_url} title={state.data.title} />
                {state.data.file_url ? (
                  <div className="book-reading-actions">
                    <Link
                      className="btn"
                      to={"/read/" + state.data.id}
                      state={location.state}
                    >
                      <BookOpen size={17} /> Читати онлайн
                    </Link>
                    <Button variant="secondary" busy={busy} onClick={getFile}>
                      <FileText size={17} /> Завантажити{" "}
                      {state.data.file_format}
                    </Button>
                  </div>
                ) : (
                  <p className="muted">
                    Електронний файл ще не додано до бібліотеки.
                  </p>
                )}
              </aside>
              <div>
                <span className="category">{state.data.category}</span>
                <h1>{state.data.title}</h1>
                <p className="lead">{state.data.author}</p>
                <div className="detail-meta">
                  <span>{state.data.publication_year || "Рік не вказано"}</span>
                  <span>{state.data.file_format || "Файл ще не додано"}</span>
                  {state.data.average_rating != null && (
                    <span className="rating">
                      <Star size={16} />
                      {state.data.average_rating.toFixed(1)}
                    </span>
                  )}
                </div>
                <h2>Про книгу</h2>
                <BookDescription description={state.data.description} />
                <BookFavorite key={id} bookId={id} />
              </div>
            </div>
            <section className="reviews-section">
              <BookPersonal key={id} bookId={id} />
              <h2>
                Відгуки читачів{" "}
                <span className="muted">{reviews.data?.total || 0}</span>
              </h2>
              {reviews.loading ? (
                <Loading />
              ) : reviews.error ? (
                <ErrorState message={reviews.error} retry={reviews.retry} />
              ) : !reviews.data.items.length ? (
                <p className="muted">
                  До цієї книги ще немає опублікованих відгуків.
                </p>
              ) : (
                reviews.data.items.map((r) => (
                  <article className="review" key={r.id}>
                    <strong>{r.author}</strong>
                    <span className="rating">
                      <Star size={14} />
                      {r.rating_value} / 5
                    </span>
                    <p>{r.comment_text || "Без текстового коментаря"}</p>
                  </article>
                ))
              )}
              <Pager data={reviews.data} onPage={setPage} />
            </section>
          </>
        )}
      </main>
    </>
  );
}

function BookDescription({ description }) {
  let text = description || "Опис цієї книги ще готується.";
  const facts = [];
  const fields = [
    ["Мова тексту", /(?:^|\n)\s*Мова тексту:\s*([^\n.]+)\.?/u],
    ["Оригінальна назва", /(?:^|\n)\s*Оригінальна назва:\s*([^\n]+)/u],
    ["Джерело видання", /(?:^|\n)\s*Джерело EPUB та обкладинки:\s*([^\n]+)/u],
  ];
  for (const [label, pattern] of fields) {
    const match = text.match(pattern);
    if (match) {
      facts.push({ label, value: match[1].trim().replace(/\.$/, "") });
      text = text.replace(match[0], "\n");
    }
  }
  return (
    <div className="book-description">
      {text.trim() && (
        <div className="description">
          {text
            .trim()
            .split(/\n\s*\n/)
            .map((paragraph, index) => (
              <p key={index}>{paragraph}</p>
            ))}
        </div>
      )}
      {facts.length > 0 && (
        <dl className="book-facts">
          {facts.map(({ label, value }) => {
            const url =
              label === "Джерело видання"
                ? value.match(/https?:\/\/[^\s]+/)?.[0]
                : null;
            const name = url
              ? value.slice(0, value.indexOf(url)).replace(/[—–\s]+$/, "") ||
                "Відкрити джерело"
              : value;
            return (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {url ? (
                    <a href={url} target="_blank" rel="noreferrer">
                      {name}
                      <ExternalLink size={13} aria-hidden="true" />
                    </a>
                  ) : (
                    value
                  )}
                </dd>
              </div>
            );
          })}
        </dl>
      )}
    </div>
  );
}

export function NotFound() {
  return (
    <>
      <PublicHeader />
      <main className="public-main">
        <div className="empty">
          <BookOpen size={32} />
          <h1>Сторінку не знайдено</h1>
          <p>Можливо, посилання застаріло або в адресі є помилка.</p>
          <Link className="btn" to="/">
            Повернутися до каталогу
          </Link>
        </div>
      </main>
    </>
  );
}
