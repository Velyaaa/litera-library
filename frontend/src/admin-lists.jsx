import React, { useState, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Search,
  Plus,
  Pencil,
  Trash2,
  EyeOff,
  Check,
  Star,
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
  Badge,
  Pager,
  Modal,
  PageHeading,
  actionName,
  date,
} from "./shared";
export function AdminBooks() {
  const navigate = useNavigate();
  const [q, setQ] = useState(""),
    [visibility, setVisibility] = useState("all"),
    [page, setPage] = useState(1);
  const delayed = useDebounce(q);
  useEffect(() => setPage(1), [delayed, visibility]);
  const state = useData(
    "/admin/books?" + new URLSearchParams({ q: delayed, visibility, page }),
  );
  return (
    <>
      <PageHeading
        title="Каталог книг"
        text="Додавайте матеріали, редагуйте описи та керуйте публікаціями."
      >
        <Button onClick={() => navigate("/admin/catalog/new")}>
          <Plus size={18} /> Додати книгу
        </Button>
      </PageHeading>
      <section className="panel">
        <div className="table-toolbar">
          <div className="tabs">
            {[
              ["all", "Усі книги"],
              ["public", "Опубліковані"],
              ["draft", "Чернетки"],
            ].map(([id, label]) => (
              <button
                key={id}
                className={visibility === id ? "selected" : ""}
                onClick={() => setVisibility(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="search">
            <Search size={17} />
            <input
              aria-label="Пошук у каталозі адміністратора"
              placeholder="Знайти книгу або автора"
              value={q}
              maxLength={200}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
        </div>
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : !state.data.items.length ? (
          <Empty
            title={q ? "Нічого не знайдено" : "Тут поки немає книг"}
            text={
              q
                ? "Змініть пошуковий запит."
                : "Додайте першу книгу, щоб почати наповнювати бібліотеку."
            }
          >
            <Button onClick={() => navigate("/admin/catalog/new")}>
              <Plus size={16} /> Додати книгу
            </Button>
          </Empty>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Книга</th>
                  <th>Жанр</th>
                  <th>Рік</th>
                  <th>Формат</th>
                  <th>Статус</th>
                  <th>
                    <span className="sr-only">Дії</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {state.data.items.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <Link className="book-cell" to={"/admin/catalog/" + b.id}>
                        <Cover small url={b.cover_url} title={b.title} />
                        <div>
                          <strong>{b.title}</strong>
                          <small>{b.author || "Автор не вказаний"}</small>
                        </div>
                      </Link>
                    </td>
                    <td>{b.category || "—"}</td>
                    <td>{b.publication_year || "—"}</td>
                    <td>
                      <span className="format">
                        {b.file_format || "Не додано"}
                      </span>
                    </td>
                    <td>
                      <Badge active={b.is_public} />
                    </td>
                    <td>
                      <Link
                        className="icon"
                        to={"/admin/catalog/" + b.id}
                        aria-label={"Редагувати " + b.title}
                      >
                        <Pencil size={17} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager data={state.data} onPage={setPage} />
      </section>
    </>
  );
}
export function AdminUsers() {
  const [q, setQ] = useState(""),
    [status, setStatus] = useState("all"),
    [page, setPage] = useState(1),
    [selected, setSelected] = useState(null),
    [busy, setBusy] = useState(false);
  const delayed = useDebounce(q);
  useEffect(() => setPage(1), [delayed, status]);
  const state = useData(
    "/admin/accounts?" + new URLSearchParams({ q: delayed, status, page }),
  );
  const { api, notify, changed } = useAuth();
  async function block() {
    setBusy(true);
    try {
      await api("/admin/users/" + selected.id + "/block", {
        method: "PATCH",
        body: { is_blocked: !selected.is_blocked },
      });
      notify(
        selected.is_blocked
          ? "Доступ користувача відновлено."
          : "Користувача заблоковано. Активні сесії завершено.",
      );
      changed();
      setSelected(null);
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Користувачі"
        text="Переглядайте облікові записи читачів і керуйте доступом до бібліотеки."
      />
      <section className="panel">
        <div className="table-toolbar">
          <div className="search">
            <Search size={17} />
            <input
              aria-label="Пошук користувачів"
              placeholder="Ім’я або електронна пошта"
              value={q}
              maxLength={100}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <select
            aria-label="Статус користувача"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="all">Усі користувачі</option>
            <option value="active">Активні</option>
            <option value="blocked">Заблоковані</option>
          </select>
        </div>
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : !state.data.items.length ? (
          <Empty
            title="Користувачів не знайдено"
            text="Спробуйте змінити запит або фільтр."
          />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Користувач</th>
                  <th>Роль</th>
                  <th>Статус</th>
                  <th>Доступ</th>
                </tr>
              </thead>
              <tbody>
                {state.data.items.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <strong>{u.full_name}</strong>
                      <small>{u.email}</small>
                    </td>
                    <td>{u.role === "Admin" ? "Адміністратор" : "Читач"}</td>
                    <td>
                      <Badge active={!u.is_blocked}>
                        {u.is_blocked ? "Заблоковано" : "Активний"}
                      </Badge>
                    </td>
                    <td>
                      {u.role === "Admin" ? (
                        <span className="muted">Захищений акаунт</span>
                      ) : (
                        <button
                          className={
                            "text-button " + (!u.is_blocked ? "red" : "")
                          }
                          onClick={() => setSelected(u)}
                        >
                          {u.is_blocked ? "Відновити доступ" : "Заблокувати"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager data={state.data} onPage={setPage} />
      </section>
      {selected && (
        <Modal
          title={
            selected.is_blocked
              ? "Відновити доступ?"
              : "Заблокувати користувача?"
          }
          confirm={selected.is_blocked ? "Відновити" : "Заблокувати"}
          danger={!selected.is_blocked}
          busy={busy}
          onCancel={() => setSelected(null)}
          onConfirm={block}
        >
          <p>
            {selected.full_name} ({selected.email})
          </p>
          <p>
            {selected.is_blocked
              ? "Користувач зможе знову входити до бібліотеки."
              : "Активні сесії буде завершено. Користувач не зможе увійти, доки ви не відновите доступ."}
          </p>
        </Modal>
      )}
    </>
  );
}
export function Moderation() {
  const [status, setStatus] = useState("pending"),
    [page, setPage] = useState(1),
    [selected, setSelected] = useState(null),
    [busy, setBusy] = useState(false);
  useEffect(() => setPage(1), [status]);
  const state = useData(
    "/admin/reviews?" + new URLSearchParams({ status, page }),
  );
  const { api, notify, changed } = useAuth();
  async function action(review, remove = false) {
    setBusy(true);
    try {
      await api("/admin/reviews/" + review.id, {
        method: remove ? "DELETE" : "PATCH",
        ...(!remove ? { body: { is_approved: !review.is_approved } } : {}),
      });
      notify(
        remove
          ? "Відгук видалено."
          : review.is_approved
            ? "Відгук приховано."
            : "Відгук опубліковано.",
      );
      changed();
      setSelected(null);
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageHeading
        title="Модерація відгуків"
        text="Перевіряйте коментарі перед публікацією та підтримуйте якість спілкування."
      />
      <section className="panel">
        <div className="table-toolbar">
          <div className="tabs">
            {[
              ["pending", "На перевірці"],
              ["approved", "Опубліковані"],
              ["all", "Усі відгуки"],
            ].map(([id, name]) => (
              <button
                key={id}
                className={status === id ? "selected" : ""}
                onClick={() => setStatus(id)}
              >
                {name}
              </button>
            ))}
          </div>
        </div>
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : !state.data.items.length ? (
          <Empty
            title="Усе переглянуто"
            text="У цьому розділі поки немає відгуків."
          />
        ) : (
          <div className="moderation-list">
            {state.data.items.map((r) => (
              <article key={r.id}>
                <div className="moderation-header">
                  <div>
                    <strong>{r.author}</strong>
                    <small>{date(r.created_at)}</small>
                  </div>
                  <Badge active={r.is_approved}>
                    {r.is_approved ? "Опубліковано" : "На перевірці"}
                  </Badge>
                </div>
                <Link
                  className="review-book"
                  to={"/admin/catalog/" + r.book_id}
                >
                  {r.book_title}
                </Link>
                <span className="rating">
                  <Star size={15} />
                  {r.rating_value} / 5
                </span>
                <p>{r.comment_text || "Без текстового коментаря"}</p>
                <div className="review-actions">
                  <Button
                    variant="secondary"
                    disabled={busy}
                    onClick={() => action(r)}
                  >
                    {r.is_approved ? <EyeOff size={15} /> : <Check size={15} />}{" "}
                    {r.is_approved ? "Приховати" : "Опублікувати"}
                  </Button>
                  <button
                    className="text-button red"
                    disabled={busy}
                    onClick={() => setSelected(r)}
                  >
                    <Trash2 size={15} /> Видалити
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
        <Pager data={state.data} onPage={setPage} />
      </section>
      {selected && (
        <Modal
          title="Видалити відгук?"
          confirm="Видалити"
          danger
          busy={busy}
          onCancel={() => setSelected(null)}
          onConfirm={() => action(selected, true)}
        >
          <p>
            Відгук до книги «{selected.book_title}» буде видалено назавжди.
            Рейтинг книги перерахується автоматично.
          </p>
        </Modal>
      )}
    </>
  );
}
export function Activity() {
  const [page, setPage] = useState(1);
  const state = useData("/admin/activity?page=" + page);
  return (
    <>
      <PageHeading
        title="Журнал дій"
        text="Історія змін у каталозі, модерації та доступі користувачів."
      />
      <section className="panel">
        {state.loading ? (
          <Loading />
        ) : state.error ? (
          <ErrorState message={state.error} retry={state.retry} />
        ) : !state.data.items.length ? (
          <Empty
            title="Змін ще немає"
            text="Дії адміністраторів автоматично фіксуються в цьому журналі."
          />
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Дія</th>
                  <th>Деталі</th>
                  <th>Адміністратор</th>
                  <th>Час</th>
                </tr>
              </thead>
              <tbody>
                {state.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <strong>{actionName(r.action)}</strong>
                      <small>
                        {r.entity === "book"
                          ? "Книга"
                          : r.entity === "user"
                            ? "Користувач"
                            : "Відгук"}{" "}
                        #{r.entity_id}
                      </small>
                    </td>
                    <td className="audit-summary">{r.summary}</td>
                    <td>{r.actor}</td>
                    <td className="nowrap">{date(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pager data={state.data} onPage={setPage} />
      </section>
    </>
  );
}
