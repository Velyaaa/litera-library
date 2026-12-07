import React, { useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { Heart, Star } from "lucide-react";
import { PublicHeader } from "./header";
import { ReaderLogin } from "./reader-auth";
import { StarRating } from "./star-rating";
import {
  Button,
  Cover,
  Empty,
  ErrorState,
  Loading,
  Pager,
  useAuth,
  useData,
} from "./shared";

export function PersonalNav() {
  return (
    <nav className="personal-nav" aria-label="Моя бібліотека">
      <NavLink to="/account">Профіль</NavLink>
      <NavLink to="/my-reading">Моє читання</NavLink>
      <NavLink to="/favorites">Обране</NavLink>
      <NavLink to="/my-reviews">Мої відгуки</NavLink>
    </nav>
  );
}

export function BookFavorite({ bookId }) {
  const { user } = useAuth();
  const [login, setLogin] = useState(false);
  return (
    <div className="book-favorite">
      {user ? (
        <FavoriteButton key={user.id} bookId={bookId} />
      ) : (
        <Button variant="secondary" onClick={() => setLogin(true)}>
          <Heart size={17} /> Додати в обране
        </Button>
      )}
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
    </div>
  );
}

function FavoriteButton({ bookId }) {
  const { api, notify } = useAuth();
  const favorite = useData(`/users/me/favorites/${bookId}`);
  const [favoriteBusy, setFavoriteBusy] = useState(false);
  async function toggleFavorite() {
    setFavoriteBusy(true);
    try {
      await api(`/users/me/favorites/${bookId}`, {
        method: favorite.data.is_favorite ? "DELETE" : "PUT",
      });
      favorite.retry();
      notify(
        favorite.data.is_favorite
          ? "Книгу прибрано з обраного."
          : "Книгу додано в обране.",
      );
    } catch (e) {
      notify(e.message, true);
    } finally {
      setFavoriteBusy(false);
    }
  }
  return (
    <>
      {favorite.error ? (
        <ErrorState message={favorite.error} retry={favorite.retry} />
      ) : (
        <Button
          variant="secondary"
          busy={favoriteBusy}
          disabled={favorite.loading}
          onClick={toggleFavorite}
        >
          <Heart
            size={17}
            fill={favorite.data?.is_favorite ? "currentColor" : "none"}
          />
          {favorite.data?.is_favorite
            ? "Прибрати з обраного"
            : "Додати в обране"}
        </Button>
      )}
    </>
  );
}

export function BookPersonal({ bookId }) {
  const { user } = useAuth();
  const [login, setLogin] = useState(false);
  return (
    <div className="book-personal">
      {user ? (
        <PersonalEditor key={user.id} bookId={bookId} />
      ) : (
        <div className="personal-invite">
          <p>Збережіть книгу в обране або поділіться враженнями після входу.</p>
          <Button variant="secondary" onClick={() => setLogin(true)}>
            Увійти
          </Button>
        </div>
      )}
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
    </div>
  );
}

function PersonalEditor({ bookId }) {
  const { api, notify, changed } = useAuth();
  const own = useData(`/books/${bookId}/my-review`);
  const [rating, setRating] = useState(5),
    [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!own.loading && !own.error) {
      setRating(own.data?.rating_value ?? 5);
      setComment(own.data?.comment_text ?? "");
    }
  }, [own.data, own.loading, own.error]);
  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api(`/books/${bookId}/my-review`, {
        method: "PUT",
        body: { rating_value: Number(rating), comment_text: comment },
      });
      changed();
      notify("Відгук збережено та передано на перевірку адміністратору.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!window.confirm("Видалити ваш відгук до цієї книги?")) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/books/${bookId}/my-review`, { method: "DELETE" });
      changed();
      notify("Відгук видалено.");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h2>Ваш відгук</h2>
      {own.loading ? (
        <Loading />
      ) : own.error ? (
        <ErrorState message={own.error} retry={own.retry} />
      ) : (
        <form className="personal-form" onSubmit={save}>
          {own.data && (
            <p className="review-status">
              {own.data.is_approved
                ? "Опубліковано"
                : "Очікує перевірки адміністратора"}
            </p>
          )}
          <StarRating value={rating} onChange={setRating} disabled={busy} />
          <label>
            Враження від книги
            <textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={1000}
              rows={4}
              disabled={busy}
              placeholder="Що вам сподобалося?"
            />
          </label>
          <small>
            {comment.length} / 1000. Текст необов’язковий. Нові та змінені
            відгуки публікуються після перевірки.
          </small>
          {error && <ErrorState message={error} />}
          <div className="personal-actions">
            <Button busy={busy} type="submit">
              {own.data ? "Зберегти зміни" : "Надіслати відгук"}
            </Button>
            {own.data && (
              <Button
                variant="secondary"
                type="button"
                disabled={busy}
                onClick={remove}
              >
                Видалити відгук
              </Button>
            )}
          </div>
        </form>
      )}
    </>
  );
}

export function PersonalList({ reviews }) {
  const { user } = useAuth();
  const [login, setLogin] = useState(false);
  return (
    <>
      <PublicHeader />
      <main className="public-main">
        <div className="eyebrow">ВАША БІБЛІОТЕКА</div>
        <h1>{reviews ? "Мої відгуки" : "Обране"}</h1>
        <PersonalNav />
        {user ? (
          <ListContent key={user.id} reviews={reviews} />
        ) : (
          <Empty
            title="Увійдіть до своєї бібліотеки"
            text="Обране та відгуки доступні у вашому акаунті."
          >
            <Button onClick={() => setLogin(true)}>Увійти</Button>
          </Empty>
        )}
      </main>
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
    </>
  );
}

function ListContent({ reviews }) {
  const { api, notify } = useAuth();
  const [page, setPage] = useState(1),
    [busy, setBusy] = useState(null);
  const state = useData(
    `/users/me/${reviews ? "reviews" : "favorites"}?page=${page}`,
  );
  async function remove(id) {
    setBusy(id);
    try {
      await api(`/users/me/favorites/${id}`, { method: "DELETE" });
      if (state.data.items.length === 1 && page > 1) setPage(page - 1);
      else state.retry();
      notify("Книгу прибрано з обраного.");
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(null);
    }
  }
  if (state.loading) return <Loading />;
  if (state.error)
    return <ErrorState message={state.error} retry={state.retry} />;
  return (
    <>
      {!state.data.items.length ? (
        <Empty
          title={
            reviews
              ? "Ви ще не залишили відгуків"
              : "В обраному поки немає книг"
          }
          text="Відкрийте книгу в каталозі, щоб додати її до своєї бібліотеки або оцінити."
        >
          <Link className="btn" to="/">
            Перейти до каталогу
          </Link>
        </Empty>
      ) : (
        <div className="personal-list">
          {state.data.items.map((item) => {
            const book = reviews ? item.book : item;
            return (
              <article
                className="personal-card"
                key={reviews ? item.id : book.id}
              >
                <Cover small url={book.cover_url} title={book.title} />
                <div className="personal-card-info">
                  <h2>
                    <Link to={`/book/${book.id}`}>{book.title}</Link>
                  </h2>
                  <p>{book.author}</p>
                  {reviews && (
                    <>
                      <span className="rating">
                        <Star size={15} />
                        {item.rating_value} / 5
                      </span>
                      <p className="review-comment">
                        {item.comment_text || "Без текстового коментаря"}
                      </p>
                      <small>
                        {item.is_approved
                          ? "Опубліковано"
                          : "Очікує перевірки адміністратора"}
                      </small>
                    </>
                  )}
                  <div className="personal-actions">
                    <Link className="btn secondary" to={`/book/${book.id}`}>
                      {reviews ? "Редагувати відгук" : "До книги"}
                    </Link>
                    {!reviews && (
                      <Button
                        variant="secondary"
                        busy={busy === book.id}
                        disabled={busy !== null}
                        onClick={() => remove(book.id)}
                      >
                        Прибрати з обраного
                      </Button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
      <Pager data={state.data} onPage={setPage} />
    </>
  );
}
