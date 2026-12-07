import React, { useState, useEffect } from "react";
import { Link, useLocation, useNavigate, useBlocker } from "react-router-dom";
import {
  BookOpen,
  LayoutDashboard,
  Library,
  Users,
  MessageSquare,
  History,
  Plus,
  ArrowLeft,
  ArrowRight,
  LogOut,
  ExternalLink,
  ShieldCheck,
  Eye,
  FileText,
} from "lucide-react";
import {
  useAuth,
  useData,
  Button,
  ErrorState,
  Loading,
  Empty,
  Badge,
  Modal,
  PageHeading,
  actionName,
  date,
  RememberLogin,
  PasswordInput,
} from "./shared";
import { AdminBooks, AdminUsers, Moderation, Activity } from "./admin-lists";
import { BookEditor } from "./editor";
function AdminLogin() {
  const { signIn, user, signOut } = useAuth();
  const [error, setError] = useState(null),
    [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const form = new FormData(e.currentTarget);
    try {
      await signIn(
        form.get("email"),
        form.get("password"),
        form.has("remember"),
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="admin-login">
      <Link to="/" className="brand">
        <BookOpen size={25} /> Літера
      </Link>
      <section className="login-card">
        <div className="shield">
          <ShieldCheck size={26} />
        </div>
        <div className="eyebrow">ПАНЕЛЬ АДМІНІСТРАТОРА</div>
        <h1>{user ? "Доступ обмежено" : "Керуйте бібліотекою"}</h1>
        <p>
          {user
            ? "Цей обліковий запис не має прав адміністратора. Увійдіть під відповідним акаунтом."
            : "Увійдіть з обліковим записом адміністратора, щоб працювати з каталогом та матеріалами."}
        </p>
        {user ? (
          <Button onClick={signOut}>Увійти під іншим акаунтом</Button>
        ) : (
          <form onSubmit={submit}>
            <label>
              Електронна пошта
              <input
                type="email"
                name="email"
                autoComplete="username"
                required
                maxLength={100}
              />
            </label>
            <PasswordInput
              name="password"
              autoComplete="current-password"
              required
              maxLength={128}
            />
            <RememberLogin />
            {error && <ErrorState message={error} />}
            <Button busy={busy} type="submit">
              Увійти до панелі <ArrowRight size={17} />
            </Button>
          </form>
        )}
        <Link className="back-link" to="/">
          <ArrowLeft size={15} /> Повернутися до бібліотеки
        </Link>
      </section>
    </div>
  );
}
const menu = [
  ["overview", "Огляд", LayoutDashboard],
  ["books", "Каталог книг", Library],
  ["users", "Користувачі", Users],
  ["reviews", "Модерація відгуків", MessageSquare],
  ["activity", "Журнал дій", History],
];
export function Admin() {
  const { user, signOut } = useAuth();
  const location = useLocation(),
    navigate = useNavigate();
  const [dirty, setDirty] = useState(false);
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    function warn(e) {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  if (!user || user.role !== "Admin") return <AdminLogin />;
  const route = location.pathname.split("/")[2] || "overview";
  const section =
    {
      catalog: "books",
      readers: "users",
      moderation: "reviews",
      log: "activity",
    }[route] || route;
  const editor = section === "books" && location.pathname.split("/")[3];
  return (
    <div className="admin-shell">
      <aside className="sidebar">
        <Link to="/" className="brand">
          <BookOpen size={25} /> Літера
        </Link>
        <span className="sidebar-caption">КЕРУВАННЯ БІБЛІОТЕКОЮ</span>
        <nav>
          {menu.map(([id, label, Icon]) => (
            <Link
              to={
                id === "overview"
                  ? "/admin"
                  : "/admin/" +
                    {
                      books: "catalog",
                      users: "readers",
                      reviews: "moderation",
                      activity: "log",
                    }[id]
              }
              key={id}
              className={section === id ? "active" : ""}
            >
              <Icon size={19} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <Link to="/">
            <ExternalLink size={17} /> Відкрити бібліотеку
          </Link>
          <div className="admin-identity">
            <span className="avatar">{user.full_name[0]}</span>
            <div>
              <strong>{user.full_name}</strong>
              <small>Адміністратор</small>
            </div>
            <button
              className="icon"
              aria-label="Вийти"
              onClick={async () => {
                if (dirty) {
                  navigate("/admin/logout");
                  return;
                }
                await signOut();
              }}
            >
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>
      <div className="admin-content">
        <header className="admin-top">
          <div>
            <ShieldCheck size={17} />
            <span>Панель адміністратора</span>
            <span className="slash">/</span>
            <strong>
              {menu.find((m) => m[0] === section)?.[1] || "Огляд"}
            </strong>
          </div>
          <span className="workspace-badge">Робочий простір</span>
        </header>
        <main className="admin-main">
          {section === "overview" ? (
            <Overview />
          ) : section === "books" ? (
            editor ? (
              <BookEditor key={editor} id={editor} setDirty={setDirty} />
            ) : (
              <AdminBooks />
            )
          ) : section === "users" ? (
            <AdminUsers />
          ) : section === "reviews" ? (
            <Moderation />
          ) : section === "activity" ? (
            <Activity />
          ) : section === "logout" ? (
            <LogoutPage />
          ) : (
            <Overview />
          )}
        </main>
      </div>
      {blocker.state === "blocked" && (
        <Modal
          title="Залишити незбережені зміни?"
          confirm="Залишити сторінку"
          onCancel={() => blocker.reset()}
          onConfirm={() => {
            setDirty(false);
            blocker.proceed();
          }}
        >
          <p>
            Зміни в даних книги ще не збережено. Якщо перейти далі, вони будуть
            втрачені.
          </p>
        </Modal>
      )}
    </div>
  );
}
function LogoutPage() {
  const { signOut } = useAuth();
  const [failed, setFailed] = useState(false);
  async function logout() {
    setFailed(false);
    if (!(await signOut())) setFailed(true);
  }
  useEffect(() => {
    logout();
  }, []);
  return failed ? (
    <ErrorState message="Не вдалося завершити сесію." retry={logout} />
  ) : (
    <Loading />
  );
}
function Overview() {
  const stats = useData("/admin/overview");
  const activity = useData("/admin/activity?page_size=5");
  const navigate = useNavigate();
  return (
    <>
      <PageHeading
        eyebrow="РОБОЧИЙ ПРОСТІР"
        title="Огляд бібліотеки"
        text="Каталог, читачі та матеріали — під вашим контролем."
      >
        <Button onClick={() => navigate("/admin/catalog/new")}>
          <Plus size={18} /> Додати книгу
        </Button>
      </PageHeading>
      {stats.error ? (
        <ErrorState message={stats.error} retry={stats.retry} />
      ) : (
        <div className="stats-grid">
          {[
            [Library, "Книг у каталозі", stats.data?.books, "Усі матеріали"],
            [Eye, "Опубліковано", stats.data?.public, "Доступні читачам"],
            [
              FileText,
              "Чернетки",
              stats.data?.drafts,
              "Очікують на публікацію",
            ],
            [
              MessageSquare,
              "На модерації",
              stats.data?.pending_reviews,
              "Відгуки читачів",
            ],
          ].map(([Icon, label, count, note]) => (
            <div className="stat-card" key={label}>
              <div className="stat-label">
                {label}
                <Icon size={18} />
              </div>
              <strong>{stats.loading ? "—" : count}</strong>
              <small>{note}</small>
            </div>
          ))}
        </div>
      )}
      <div className="overview-grid">
        <section className="panel">
          <div className="panel-heading">
            <h2>Швидкі дії</h2>
          </div>
          <button
            className="quick-action"
            onClick={() => navigate("/admin/catalog/new")}
          >
            <span className="action-icon">
              <Plus size={21} />
            </span>
            <span>
              <strong>Додати нову книгу</strong>
              <small>Створити чернетку та завантажити матеріали</small>
            </span>
            <ArrowRight size={18} />
          </button>
          <button
            className="quick-action"
            onClick={() => navigate("/admin/moderation")}
          >
            <span className="action-icon">
              <MessageSquare size={21} />
            </span>
            <span>
              <strong>Перевірити відгуки</strong>
              <small>Опублікувати або видалити коментарі</small>
            </span>
            <ArrowRight size={18} />
          </button>
          <button
            className="quick-action"
            onClick={() => navigate("/admin/readers")}
          >
            <span className="action-icon">
              <Users size={21} />
            </span>
            <span>
              <strong>Переглянути читачів</strong>
              <small>
                {stats.data?.users ?? "—"} облікових записів у бібліотеці
              </small>
            </span>
            <ArrowRight size={18} />
          </button>
        </section>
        <section className="panel">
          <div className="panel-heading">
            <h2>Останні зміни</h2>
            <Link to="/admin/log">
              Усі дії <ArrowRight size={14} />
            </Link>
          </div>
          {activity.loading ? (
            <Loading />
          ) : activity.error ? (
            <ErrorState message={activity.error} retry={activity.retry} />
          ) : !activity.data.items.length ? (
            <Empty
              title="Історія починається тут"
              text="Зміни в бібліотеці автоматично з’являтимуться в журналі."
            />
          ) : (
            <div className="activity-list">
              {activity.data.items.map((r) => (
                <div key={r.id}>
                  <span className="activity-dot" />
                  <div>
                    <strong>{actionName(r.action)}</strong>
                    <p>{r.summary}</p>
                    <small>{date(r.created_at)}</small>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
