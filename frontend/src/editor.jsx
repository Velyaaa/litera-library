import React, { useState, useEffect } from "react";
import { flushSync } from "react-dom";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Check,
  FileText,
  Image as ImageIcon,
  Upload,
  Eye,
  EyeOff,
  Trash2,
} from "lucide-react";
import {
  useAuth,
  Button,
  ErrorState,
  Loading,
  Cover,
  Badge,
  Modal,
  PageHeading,
} from "./shared";
const blank = {
  title: "",
  author: "",
  category: "",
  publication_year: "",
  description: "",
};
function bookForm(b) {
  return {
    title: b.title || "",
    author: b.author || "",
    category: b.category || "",
    publication_year: b.publication_year ?? "",
    description: b.description || "",
  };
}
export function BookEditor({ id, setDirty }) {
  const isNew = id === "new";
  const navigate = useNavigate();
  const { api, notify, changed, revision } = useAuth();
  const [book, setBook] = useState(null),
    [form, setForm] = useState(blank),
    [initial, setInitial] = useState(JSON.stringify(blank)),
    [loading, setLoading] = useState(!isNew),
    [error, setError] = useState(null),
    [busy, setBusy] = useState(false),
    [confirmation, setConfirmation] = useState(null);
  const dirty = JSON.stringify(form) !== initial;
  useEffect(() => {
    setDirty(dirty);
    return () => setDirty(false);
  }, [dirty]);
  useEffect(() => {
    if (isNew) return;
    let active = true;
    api("/admin/books/" + id)
      .then((b) => {
        if (active) {
          setBook(b);
          setForm(bookForm(b));
          setInitial(JSON.stringify(bookForm(b)));
          setLoading(false);
        }
      })
      .catch((e) => {
        if (active) {
          setError(e.message);
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [id]);
  function update(e) {
    setForm((f) => ({ ...f, [e.target.name]: e.target.value }));
  }
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const data = {
        ...form,
        publication_year:
          form.publication_year === "" ? null : Number(form.publication_year),
      };
      const b = await api("/admin/books" + (isNew ? "" : "/" + id), {
        method: isNew ? "POST" : "PATCH",
        headers: book ? { "If-Match": book.version } : {},
        body: data,
      });
      setBook(b);
      flushSync(() => {
        setInitial(JSON.stringify(form));
        setDirty(false);
      });
      changed();
      notify(
        isNew
          ? "Чернетку створено. Тепер додайте файл і обкладинку."
          : "Зміни збережено.",
      );
      if (isNew) navigate("/admin/catalog/" + b.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  async function confirmAction() {
    setBusy(true);
    try {
      if (confirmation === "delete") {
        await api("/admin/books/" + id, {
          method: "DELETE",
          headers: { "If-Match": book.version },
        });
        flushSync(() => setDirty(false));
        changed();
        navigate("/admin/catalog");
        notify("Книгу видалено.");
      } else {
        const b = await api("/admin/books/" + id, {
          method: "PATCH",
          headers: { "If-Match": book.version },
          body: { is_public: !book.is_public },
        });
        setBook(b);
        changed();
        notify(
          b.is_public ? "Книгу опубліковано." : "Книгу переміщено до чернеток.",
        );
      }
      setConfirmation(null);
    } catch (e) {
      notify(e.message, true);
      setConfirmation(null);
    } finally {
      setBusy(false);
    }
  }
  if (loading) return <Loading />;
  if (error && !isNew && !book)
    return (
      <ErrorState message={error} retry={() => navigate("/admin/catalog")} />
    );
  return (
    <>
      <Link className="back-link" to="/admin/catalog">
        <ArrowLeft size={16} /> Каталог книг
      </Link>
      <PageHeading
        title={isNew ? "Нова книга" : book?.title || "Редагування книги"}
        text={
          isNew
            ? "Почніть з основної інформації. Нова книга зберігається як чернетка."
            : "Редагуйте інформацію, матеріали та доступність книги."
        }
      >
        {book && <Badge active={book.is_public} />}
      </PageHeading>
      {error && <ErrorState message={error} />}
      <div className="editor-grid">
        <form className="panel editor-form" onSubmit={save} id="book-form">
          <div className="panel-heading">
            <h2>Інформація про книгу</h2>
            <span className="muted">* Обов’язкові поля</span>
          </div>
          <div className="form-body">
            <label>
              Назва книги *
              <input
                name="title"
                value={form.title}
                onChange={update}
                required
                maxLength={255}
                placeholder="Введіть назву твору"
              />
            </label>
            <label>
              Автор *
              <input
                name="author"
                value={form.author}
                onChange={update}
                required
                maxLength={100}
                placeholder="Ім’я та прізвище автора"
              />
            </label>
            <div className="form-row">
              <label>
                Жанр *
                <input
                  name="category"
                  value={form.category}
                  onChange={update}
                  required
                  maxLength={50}
                  placeholder="Наприклад, історична проза"
                />
              </label>
              <label>
                Рік видання
                <input
                  name="publication_year"
                  value={form.publication_year}
                  onChange={update}
                  type="number"
                  min="1"
                  max="2100"
                  placeholder="Не вказано"
                />
              </label>
            </div>
            <label>
              Анотація
              <textarea
                name="description"
                value={form.description}
                onChange={update}
                maxLength={10000}
                rows="9"
                placeholder="Коротко розкажіть читачам про книгу"
              />
            </label>
            <div className="character-count">
              {form.description.length.toLocaleString("uk-UA")} / 10 000
            </div>
          </div>
          <div className="form-footer">
            <span className="muted">
              {dirty
                ? "Є незбережені зміни"
                : isNew
                  ? "Заповніть інформацію про книгу"
                  : "Усі зміни збережено"}
            </span>
            <Button type="submit" busy={busy} disabled={!dirty}>
              <Check size={17} />
              {isNew ? "Створити чернетку" : "Зберегти зміни"}
            </Button>
          </div>
        </form>
        <aside className="editor-aside">
          <section className="panel">
            <div className="panel-heading">
              <h2>Обкладинка</h2>
            </div>
            <div className="asset-body">
              {book ? (
                <>
                  <Cover
                    url={book.cover_url}
                    title={book.title}
                    version={revision}
                  />
                  <AssetUpload kind="cover" book={book} onUpdated={setBook} />
                </>
              ) : (
                <div className="asset-placeholder">
                  <ImageIcon size={30} />
                  <p>Спочатку збережіть чернетку книги.</p>
                </div>
              )}
              <small>
                JPEG або PNG, до 5 МБ. Вертикальне зображення краще підходить
                для каталогу.
              </small>
            </div>
          </section>
          <section className="panel">
            <div className="panel-heading">
              <h2>Електронна книга</h2>
              {book?.file_format && (
                <span className="format">{book.file_format}</span>
              )}
            </div>
            <div className="asset-body">
              {book ? (
                <AssetUpload kind="file" book={book} onUpdated={setBook} />
              ) : (
                <div className="asset-placeholder">
                  <FileText size={28} />
                  <p>Файл можна додати після збереження чернетки.</p>
                </div>
              )}
              <small>
                PDF або EPUB, до 50 МБ. Файл має відкриватися без пароля.
              </small>
            </div>
          </section>
          {book && (
            <section className="panel">
              <div className="panel-heading">
                <h2>Публікація</h2>
              </div>
              <div className="asset-body">
                <p>
                  {book.is_public
                    ? "Книга доступна всім читачам у каталозі."
                    : "Чернетку бачать лише адміністратори."}
                </p>
                <Button
                  variant="secondary"
                  disabled={
                    busy || dirty || (!book.file_url && !book.is_public)
                  }
                  onClick={() => setConfirmation("visibility")}
                >
                  {book.is_public ? <EyeOff size={17} /> : <Eye size={17} />}{" "}
                  {book.is_public ? "Приховати книгу" : "Опублікувати"}
                </Button>
                {!book.file_url && (
                  <small>Для публікації потрібно завантажити файл книги.</small>
                )}
                {dirty && (
                  <small>
                    Спочатку збережіть зміни в інформації про книгу.
                  </small>
                )}
                <button
                  className="delete-link"
                  onClick={() => setConfirmation("delete")}
                  disabled={busy}
                >
                  <Trash2 size={15} /> Видалити книгу
                </button>
              </div>
            </section>
          )}
        </aside>
      </div>
      {confirmation && (
        <Modal
          title={
            confirmation === "delete"
              ? "Видалити книгу назавжди?"
              : book.is_public
                ? "Приховати книгу?"
                : "Опублікувати книгу?"
          }
          danger={confirmation === "delete"}
          confirm={
            confirmation === "delete"
              ? "Видалити книгу"
              : book.is_public
                ? "Приховати"
                : "Опублікувати"
          }
          busy={busy}
          onCancel={() => setConfirmation(null)}
          onConfirm={confirmAction}
        >
          <p>
            {confirmation === "delete"
              ? `«${book.title}», файли, відгуки та збереження читачів буде видалено. Цю дію не можна скасувати.`
              : book.is_public
                ? "Книга зникне з публічного каталогу. Її файл також стане недоступним читачам."
                : "Книга з’явиться в загальному каталозі та стане доступною читачам."}
          </p>
        </Modal>
      )}
    </>
  );
}

function AssetUpload({ kind, book, onUpdated }) {
  const { api, notify, changed } = useAuth();
  const [busy, setBusy] = useState(false),
    [confirmRemove, setConfirmRemove] = useState(false);
  async function upload(e) {
    const input = e.target;
    const file = input.files?.[0];
    if (!file) return;
    if (file.size > (kind === "file" ? 50 : 5) * 1024 * 1024) {
      notify("Файл перевищує допустимий розмір.", true);
      input.value = "";
      return;
    }
    setBusy(true);
    try {
      const data = new FormData();
      data.append("file", file);
      const b = await api("/admin/books/" + book.id + "/" + kind, {
        method: "POST",
        headers: { "If-Match": book.version },
        body: data,
      });
      onUpdated(b);
      changed();
      notify(
        kind === "file" ? "Файл книги збережено." : "Обкладинку збережено.",
      );
    } catch (e) {
      notify(e.message, true);
    } finally {
      input.value = "";
      setBusy(false);
    }
  }
  async function remove() {
    setBusy(true);
    try {
      const b = await api("/admin/books/" + book.id + "/" + kind, {
        method: "DELETE",
        headers: { "If-Match": book.version },
      });
      onUpdated(b);
      changed();
      setConfirmRemove(false);
      notify(
        kind === "file"
          ? "Файл видалено. Книгу переміщено до чернеток."
          : "Обкладинку видалено.",
      );
    } catch (e) {
      notify(e.message, true);
    } finally {
      setBusy(false);
    }
  }
  const exists = kind === "file" ? book.file_url : book.cover_url;
  return (
    <div className="upload-control">
      {kind === "file" && (
        <div className="file-state">
          <FileText size={22} />
          <div>
            <strong>
              {exists
                ? book.file_format + " • файл додано"
                : "Файл ще не додано"}
            </strong>
            <small>
              {exists
                ? "Нове завантаження замінить поточний файл."
                : "Додайте електронну версію книги."}
            </small>
          </div>
        </div>
      )}
      <label className={"upload-button " + (busy ? "disabled" : "")}>
        <Upload size={16} />
        {busy
          ? "Завантаження…"
          : exists
            ? "Замінити " + (kind === "file" ? "файл" : "обкладинку")
            : "Завантажити " + (kind === "file" ? "файл" : "обкладинку")}
        <input
          type="file"
          aria-label={
            kind === "file"
              ? "Завантажити файл книги"
              : "Завантажити обкладинку"
          }
          accept={kind === "file" ? ".pdf,.epub" : ".jpg,.jpeg,.png"}
          disabled={busy}
          onChange={upload}
        />
      </label>
      {exists && (
        <button
          className="delete-link"
          disabled={busy}
          onClick={() => setConfirmRemove(true)}
        >
          <Trash2 size={13} /> Прибрати{" "}
          {kind === "file" ? "файл" : "обкладинку"}
        </button>
      )}
      {confirmRemove && (
        <Modal
          title={
            kind === "file" ? "Видалити файл книги?" : "Прибрати обкладинку?"
          }
          danger
          busy={busy}
          confirm="Видалити"
          onCancel={() => setConfirmRemove(false)}
          onConfirm={remove}
        >
          <p>
            {kind === "file"
              ? "Файл буде видалено зі сховища. Книгу автоматично буде переміщено до чернеток, доки ви не додасте новий файл."
              : "Зображення буде видалено зі сховища. Натомість у каталозі відображатиметься стандартна обкладинка."}
          </p>
        </Modal>
      )}
    </div>
  );
}
