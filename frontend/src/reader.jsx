import React, { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ArrowLeft,
  Bookmark,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  List,
  Minus,
  Plus,
  Maximize2,
  X,
  Trash2,
  Check,
  Cloud,
  AlertCircle,
} from "lucide-react";
import { useAuth, useData, Button, ErrorState, Loading, Modal } from "./shared";
import { ReaderLogin } from "./reader-auth";
import { createProgressSaver } from "./reading-sync";
import "./reader.css";
const PdfReader = lazy(() => import("./pdf-reader"));
const EpubReader = lazy(() => import("./epub-reader"));

function preferences() {
  try {
    const value = JSON.parse(
      localStorage.getItem("reading-preferences") || "{}",
    );
    return {
      theme: ["light", "sepia", "dark"].includes(value.theme)
        ? value.theme
        : "light",
      fontSize:
        Number.isFinite(value.fontSize) &&
        value.fontSize >= 80 &&
        value.fontSize <= 180
          ? value.fontSize
          : 110,
    };
  } catch {
    return { theme: "light", fontSize: 110 };
  }
}
function payload(book, position) {
  return {
    file_revision: book.file_revision,
    format: book.file_format,
    percent: Math.round(position.percent * 100) / 100,
    ...(book.file_format === "PDF"
      ? { page: position.page, total_pages: position.total_pages }
      : { cfi: position.cfi }),
  };
}
export function Reader() {
  const location = useLocation();
  const id = location.pathname.split("/").pop(),
    bookState = useData("/books/" + id);
  const { api, user, notify } = useAuth(),
    book = bookState.data;
  const [storedReading, setReading] = useState(null),
    [loadError, setLoadError] = useState(null),
    [attempt, setAttempt] = useState(0);
  const [position, setPosition] = useState(null),
    [target, setTarget] = useState(null),
    [outline, setOutline] = useState([]);
  const [panel, setPanel] = useState(null),
    [viewerBusy, setViewerBusy] = useState(true),
    [login, setLogin] = useState(false);
  const [addMark, setAddMark] = useState(false),
    [markLabel, setMarkLabel] = useState(""),
    [removeMark, setRemoveMark] = useState(null),
    [markBusy, setMarkBusy] = useState(false);
  const [settings, setSettings] = useState(preferences),
    [zoom, setZoom] = useState(1),
    [syncStatus, setSyncStatus] = useState("saved"),
    [pageInput, setPageInput] = useState("");
  const reading =
    storedReading &&
    storedReading.owner === (user?.id || 0) &&
    storedReading.revision === book?.file_revision
      ? storedReading
      : null;
  const controls = useRef(null),
    saver = useRef(null),
    lastPosition = useRef(null);
  useEffect(() => {
    try {
      localStorage.setItem("reading-preferences", JSON.stringify(settings));
    } catch {}
  }, [settings]);
  useEffect(() => {
    const guestPosition =
      user &&
      storedReading?.owner === 0 &&
      storedReading.revision === book?.file_revision
        ? lastPosition.current
        : null;
    setReading(null);
    setLoadError(null);
    setPosition(null);
    setOutline([]);
    setTarget(null);
    lastPosition.current = null;
    if (!book?.file_revision) return;
    let active = true;
    if (!user) {
      setReading({
        progress: null,
        bookmarks: [],
        stale: false,
        owner: 0,
        revision: book.file_revision,
      });
      return;
    }
    api("/reading/" + book.id)
      .then((data) => {
        if (active) {
          const progress =
            data.progress ||
            (guestPosition
              ? {
                  format: book.file_format,
                  percent: guestPosition.percent,
                  position:
                    book.file_format === "PDF"
                      ? {
                          page: guestPosition.page,
                          total_pages: guestPosition.total_pages,
                        }
                      : { cfi: guestPosition.cfi },
                }
              : null);
          setReading({
            ...data,
            progress,
            owner: user.id,
            revision: book.file_revision,
          });
        }
      })
      .catch((error) => {
        if (active) setLoadError(error.message);
      });
    return () => {
      active = false;
    };
  }, [book?.id, book?.file_revision, user?.id, attempt]);
  useEffect(() => {
    if (!book?.file_revision || !user || !reading) return;
    const queue = createProgressSaver(
      (data, keepalive) =>
        api("/reading/" + book.id + "/progress", {
          method: "PUT",
          body: data,
          keepalive,
        }),
      setSyncStatus,
    );
    saver.current = queue;
    const flush = () => queue.flush(true);
    const visibility = () => {
      if (document.visibilityState === "hidden") flush();
    };
    window.addEventListener("pagehide", flush);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("pagehide", flush);
      document.removeEventListener("visibilitychange", visibility);
      queue.close();
      if (saver.current === queue) saver.current = null;
    };
  }, [book?.id, book?.file_revision, user?.id, Boolean(reading)]);
  useEffect(() => {
    setPageInput(position?.page || "");
  }, [position?.page]);
  useEffect(() => {
    function key(event) {
      if (
        event.target.closest("input,textarea,select,button,dialog") ||
        event.altKey ||
        event.ctrlKey ||
        event.metaKey
      )
        return;
      if (event.key === "ArrowRight") {
        event.preventDefault();
        controls.current?.next();
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        controls.current?.previous();
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  function located(value) {
    setPosition(value);
    lastPosition.current = value;
    if (user && book && saver.current)
      saver.current.enqueue(payload(book, value));
  }
  async function saveBookmark() {
    if (!lastPosition.current) return;
    setMarkBusy(true);
    try {
      const item = await api("/reading/" + book.id + "/bookmarks", {
        method: "POST",
        body: {
          ...payload(book, lastPosition.current),
          label: markLabel.trim(),
        },
      });
      setReading((data) => ({
        ...data,
        bookmarks: [item, ...data.bookmarks.filter((b) => b.id !== item.id)],
      }));
      setAddMark(false);
      notify("Закладку збережено.");
      setPanel("bookmarks");
    } catch (error) {
      notify(error.message, true);
    } finally {
      setMarkBusy(false);
    }
  }
  async function deleteBookmark() {
    setMarkBusy(true);
    try {
      await api("/reading/" + book.id + "/bookmarks/" + removeMark.id, {
        method: "DELETE",
      });
      setReading((data) => ({
        ...data,
        bookmarks: data.bookmarks.filter((b) => b.id !== removeMark.id),
      }));
      setRemoveMark(null);
      notify("Закладку видалено.");
    } catch (error) {
      notify(error.message, true);
    } finally {
      setMarkBusy(false);
    }
  }
  function bookmark() {
    if (!user) {
      setLogin(true);
      return;
    }
    setMarkLabel(position?.label || "Закладка");
    setAddMark(true);
  }
  function goToBookmark(item) {
    setTarget({ ...item.position, key: Date.now() });
    if (innerWidth < 800) setPanel(null);
  }
  async function fullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch {
      notify("Повноекранний режим недоступний у цьому браузері.", true);
    }
  }
  if (bookState.loading)
    return (
      <div className="reader-initial">
        <Loading />
      </div>
    );
  if (bookState.error || !book?.file_url)
    return (
      <div className="reader-initial">
        <Link className="back-link" to={"/book/" + id} state={location.state}>
          <ArrowLeft size={17} /> До книги
        </Link>
        <ErrorState
          message={bookState.error || "Електронний файл ще не додано."}
          retry={bookState.retry}
        />
      </div>
    );
  const pdf = book.file_format === "PDF",
    current = position?.percent || 0;
  return (
    <div className={"reader-shell reader-theme-" + settings.theme}>
      <header className="reader-header">
        <Link
          className="reader-back"
          to={"/book/" + book.id}
          state={location.state}
          aria-label="Повернутися до книги"
          onClick={() => saver.current?.flush()}
        >
          <ArrowLeft size={19} />
        </Link>
        <div className="reader-book-title">
          <strong>{book.title}</strong>
          <span>{book.author}</span>
        </div>
        <span className="reader-format">{book.file_format}</span>
        <div className="reader-header-actions">
          <Link to="/my-reading" className="reader-history-link">
            Моє читання
          </Link>
          {!user && (
            <Button variant="secondary" onClick={() => setLogin(true)}>
              Увійти
            </Button>
          )}
        </div>
      </header>
      <div className="reader-progress-line" aria-hidden="true">
        <span style={{ width: current + "%" }} />
      </div>
      <div className="reader-toolbar">
        <div className="reader-tools-group">
          <button
            className={
              "reader-tool " + (panel === "contents" ? "selected" : "")
            }
            onClick={() => setPanel(panel === "contents" ? null : "contents")}
            title="Зміст"
            aria-label="Зміст книги"
            aria-pressed={panel === "contents"}
          >
            <List size={18} />
            <span>Зміст</span>
          </button>
          <button
            className={
              "reader-tool " + (panel === "bookmarks" ? "selected" : "")
            }
            onClick={() => setPanel(panel === "bookmarks" ? null : "bookmarks")}
            aria-label="Мої закладки"
            aria-pressed={panel === "bookmarks"}
          >
            <Bookmark size={17} />
            <span>Закладки</span>
          </button>
        </div>
        <div className="reader-tools-group">
          <button
            className="reader-tool"
            aria-label={pdf ? "Зменшити масштаб" : "Зменшити шрифт"}
            disabled={pdf ? zoom <= 0.75 : settings.fontSize <= 80}
            onClick={() =>
              pdf
                ? setZoom((z) => Math.max(0.75, +(z - 0.1).toFixed(2)))
                : setSettings((s) => ({
                    ...s,
                    fontSize: Math.max(80, s.fontSize - 10),
                  }))
            }
          >
            <Minus size={17} />
          </button>
          <span className="reader-size">
            {Math.round(pdf ? zoom * 100 : settings.fontSize)}%
          </span>
          <button
            className="reader-tool"
            aria-label={pdf ? "Збільшити масштаб" : "Збільшити шрифт"}
            disabled={pdf ? zoom >= 2 : settings.fontSize >= 180}
            onClick={() =>
              pdf
                ? setZoom((z) => Math.min(2, +(z + 0.1).toFixed(2)))
                : setSettings((s) => ({
                    ...s,
                    fontSize: Math.min(180, s.fontSize + 10),
                  }))
            }
          >
            <Plus size={17} />
          </button>
          <select
            aria-label="Тема читання"
            value={settings.theme}
            onChange={(e) =>
              setSettings((s) => ({ ...s, theme: e.target.value }))
            }
          >
            <option value="light">Світла</option>
            <option value="sepia">Сепія</option>
            <option value="dark">Темна</option>
          </select>
          <button
            className="reader-tool fullscreen-tool"
            onClick={fullscreen}
            aria-label="Повноекранний режим"
          >
            <Maximize2 size={17} />
          </button>
        </div>
        <button
          className="reader-tool reader-add-bookmark"
          aria-label="Зберегти місце читання"
          disabled={!position || viewerBusy}
          onClick={bookmark}
        >
          <Bookmark size={17} />
          <span>Зберегти місце</span>
        </button>
      </div>
      {reading?.stale && (
        <div className="reader-notice">
          <AlertCircle size={15} /> Файл книги оновлено. Збережені позиції
          попередньої версії не застосовуються.
        </div>
      )}
      <div className="reader-body">
        {panel && (
          <aside className="reader-sidebar">
            <div className="reader-sidebar-heading">
              <h2>{panel === "contents" ? "Зміст книги" : "Мої закладки"}</h2>
              <button
                className="reader-tool"
                aria-label="Закрити бічну панель"
                onClick={() => setPanel(null)}
              >
                <X size={17} />
              </button>
            </div>
            {panel === "contents" ? (
              outline.length ? (
                <nav className="reader-outline">
                  {outline.map((item, index) => (
                    <button
                      key={index}
                      style={{ paddingLeft: 18 + item.depth * 14 }}
                      onClick={() => {
                        controls.current?.outline(item.target);
                        if (innerWidth < 800) setPanel(null);
                      }}
                    >
                      {item.label}
                    </button>
                  ))}
                </nav>
              ) : (
                <div className="reader-empty">
                  <BookOpen size={25} />
                  <p>
                    {viewerBusy
                      ? "Готуємо зміст книги…"
                      : pdf
                        ? "У цьому PDF немає вбудованого змісту. Використовуйте номер сторінки внизу."
                        : "Готуємо зміст книги…"}
                  </p>
                </div>
              )
            ) : !user ? (
              <div className="reader-empty">
                <Bookmark size={25} />
                <p>Увійдіть, щоб зберігати закладки у своєму акаунті.</p>
                <Button onClick={() => setLogin(true)}>Увійти</Button>
              </div>
            ) : !reading?.bookmarks.length ? (
              <div className="reader-empty">
                <Bookmark size={25} />
                <p>
                  Збережіть поточне місце читання, щоб швидко повернутися до
                  нього.
                </p>
              </div>
            ) : (
              <div className="reader-bookmark-list">
                {reading.bookmarks.map((item) => (
                  <div key={item.id}>
                    <button onClick={() => goToBookmark(item)}>
                      <Bookmark size={14} />
                      <span>{item.label}</span>
                    </button>
                    <button
                      className="reader-tool"
                      aria-label={"Видалити закладку " + item.label}
                      onClick={() => setRemoveMark(item)}
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </aside>
        )}
        <main className="reader-document" aria-label="Читання книги">
          {loadError ? (
            <div className="reader-initial">
              <ErrorState
                message={loadError}
                retry={() => setAttempt((a) => a + 1)}
              />
            </div>
          ) : !reading ? (
            <Loading />
          ) : (
            <Suspense fallback={<Loading />}>
              {pdf ? (
                <PdfReader
                  key={
                    book.id +
                    "-" +
                    book.file_revision +
                    "-" +
                    (user?.id || "guest")
                  }
                  url={book.file_url}
                  initial={reading.progress?.position}
                  target={target}
                  controls={controls}
                  zoom={zoom}
                  onLocation={located}
                  onOutline={setOutline}
                  onLoading={setViewerBusy}
                />
              ) : (
                <EpubReader
                  key={
                    book.id +
                    "-" +
                    book.file_revision +
                    "-" +
                    (user?.id || "guest")
                  }
                  url={"/books/" + book.id + "/reader-file"}
                  initial={reading.progress?.position}
                  target={target}
                  controls={controls}
                  fontSize={settings.fontSize}
                  theme={settings.theme}
                  onLocation={located}
                  onOutline={setOutline}
                  onLoading={setViewerBusy}
                />
              )}
            </Suspense>
          )}
        </main>
      </div>
      <footer className="reader-footer">
        <div className="reader-sync" role="status">
          {!user ? (
            <button onClick={() => setLogin(true)}>
              <Cloud size={15} />
              <span>Увійдіть, щоб зберігати прогрес</span>
            </button>
          ) : !position ? (
            <>
              <Cloud size={15} />
              <span>Відкриваємо книгу…</span>
            </>
          ) : syncStatus === "error" || syncStatus === "changed" ? (
            <button
              className="reader-sync-error"
              onClick={() =>
                syncStatus === "changed"
                  ? location.reload()
                  : saver.current?.retry()
              }
            >
              <AlertCircle size={15} />
              <span>
                {syncStatus === "changed"
                  ? "Файл оновлено. Відкрити знову"
                  : "Не збережено. Повторити"}
              </span>
            </button>
          ) : (
            <>
              <Check size={15} />
              <span>
                {syncStatus === "saved"
                  ? "Прогрес збережено"
                  : syncStatus === "saving"
                    ? "Зберігаємо…"
                    : "Очікуємо збереження…"}
              </span>
            </>
          )}
        </div>
        <div className="reader-navigation">
          <button
            className="reader-tool"
            aria-label="Попередня сторінка"
            disabled={!position?.canPrevious || viewerBusy}
            onClick={() => controls.current?.previous()}
          >
            <ChevronLeft size={21} />
          </button>
          {pdf ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                controls.current?.go(pageInput);
              }}
            >
              <label className="sr-only" htmlFor="reader-page">
                Номер сторінки
              </label>
              <input
                id="reader-page"
                aria-label="Номер сторінки"
                type="number"
                min="1"
                max={position?.total_pages || 1}
                value={pageInput}
                onChange={(e) => setPageInput(e.target.value)}
                disabled={!position}
                required
              />
              <span> / {position?.total_pages || "…"}</span>
            </form>
          ) : (
            <span>
              {position?.label || "Відкриваємо книгу…"}
              {position?.sectionPages
                ? " · " + position.sectionPage + "/" + position.sectionPages
                : ""}
            </span>
          )}
          <button
            className="reader-tool"
            aria-label="Наступна сторінка"
            disabled={!position?.canNext || viewerBusy}
            onClick={() => controls.current?.next()}
          >
            <ChevronRight size={21} />
          </button>
        </div>
        <span className="reader-percent">{Math.round(current)}% прочитано</span>
      </footer>
      {login && <ReaderLogin onClose={() => setLogin(false)} />}
      {addMark && (
        <Modal
          title="Нова закладка"
          confirm="Зберегти закладку"
          busy={markBusy}
          onCancel={() => setAddMark(false)}
          onConfirm={saveBookmark}
        >
          <label>
            Назва закладки
            <input
              value={markLabel}
              onChange={(e) => setMarkLabel(e.target.value)}
              maxLength={100}
              autoFocus
            />
          </label>
          <p>Поточне місце читання буде збережено у вашому акаунті.</p>
        </Modal>
      )}
      {removeMark && (
        <Modal
          title="Видалити закладку?"
          confirm="Видалити"
          danger
          busy={markBusy}
          onCancel={() => setRemoveMark(null)}
          onConfirm={deleteBookmark}
        >
          <p>
            Закладку «{removeMark.label}» буде видалено. Прогрес читання
            залишиться збереженим.
          </p>
        </Modal>
      )}
    </div>
  );
}
