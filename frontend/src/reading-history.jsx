import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, BookOpen } from "lucide-react";
import { PublicHeader } from "./header";
import { PersonalNav } from "./personal";
import {
  useAuth,
  useData,
  Loading,
  ErrorState,
  Empty,
  Cover,
  Pager,
  Button,
  date,
} from "./shared";
import { ReaderLogin } from "./reader-auth";

export function ReadingHistory() {
  const { user } = useAuth();
  const [login, setLogin] = useState(false);
  return (
    <>
      <PublicHeader />
      <main className="public-main reading-history">
        <div className="eyebrow">ВАШ ЧИТАЦЬКИЙ ПРОСТІР</div>
        <h1>Моє читання</h1>
        <PersonalNav />
        <p className="lead">
          Книги, до яких хочеться повернутися. Продовжуйте з того місця, де
          зупинилися.
        </p>
        {user ? (
          <HistoryList />
        ) : (
          <Empty
            title="Ваша історія починається з входу"
            text="Читайте без реєстрації або увійдіть, щоб зберігати прогрес у своєму акаунті."
          >
            <Button onClick={() => setLogin(true)}>
              Увійти <ArrowRight size={16} />
            </Button>
          </Empty>
        )}
      </main>
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
    </>
  );
}
function HistoryList() {
  const [page, setPage] = useState(1),
    state = useData("/users/me/reading?page=" + page);
  if (state.loading) return <Loading />;
  if (state.error)
    return <ErrorState message={state.error} retry={state.retry} />;
  return (
    <>
      {!state.data.items.length ? (
        <Empty
          title="Ви ще не почали читати"
          text="Відкрийте будь-яку книгу з каталогу: ваше місце читання збережеться автоматично."
        >
          <Link className="btn" to="/">
            Обрати книгу <BookOpen size={16} />
          </Link>
        </Empty>
      ) : (
        <div className="history-grid">
          {state.data.items.map((item) => (
            <article className="history-card" key={item.book.id}>
              <Cover small url={item.book.cover_url} title={item.book.title} />
              <div className="history-info">
                <span className="category">{item.book.file_format}</span>
                <h2>
                  <Link to={"/book/" + item.book.id}>{item.book.title}</Link>
                </h2>
                <p>{item.book.author}</p>
                <div className="history-progress">
                  <span style={{ width: item.percent + "%" }} />
                </div>
                <small>
                  {item.stale
                    ? "Файл оновлено — почніть нову версію"
                    : Math.round(item.percent) + "% прочитано"}{" "}
                  · {date(item.updated_at)}
                </small>
              </div>
              <Link className="btn secondary" to={"/read/" + item.book.id}>
                {item.stale ? "Відкрити" : "Продовжити"}{" "}
                <ArrowRight size={16} />
              </Link>
            </article>
          ))}
        </div>
      )}
      <Pager data={state.data} onPage={setPage} />
    </>
  );
}
