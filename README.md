# Літера

Онлайн-бібліотека з пошуком книг, читанням EPUB/PDF у браузері, закладками,
збереженням прогресу, відгуками та адміністративною панеллю.

Сервер: Python і FastAPI. Інтерфейс: React. Метадані: MS SQL Server.
Файли книг та обкладинки: MinIO. Запуск: Docker Compose.

## Встановлення та запуск

Потрібні Git, PowerShell і запущений Docker Desktop із Linux-контейнерами
на комп’ютері x86-64. Python, Node.js та ODBC для контейнерного запуску
встановлюються під час збірки образів.

```powershell
git clone https://github.com/Velyaaa/litera-library.git
cd litera-library
.\start.ps1
```

Скрипт створить `.env` із випадковими секретами, збере образи та запустить
застосунок, SQL Server, MinIO і Mailpit. Повторний запуск зберігає наявні дані.

- Каталог: http://127.0.0.1:8000/
- Адміністрування: http://127.0.0.1:8000/admin
- Документація API: http://127.0.0.1:8000/docs
- Листи відновлення пароля в Mailpit: http://127.0.0.1:8025/

Новий екземпляр має порожній каталог. Створіть першого адміністратора:

```powershell
docker compose exec web python -m tools.manage create-admin --email admin@example.com --name "Адміністратор"
```

Команда запросить пароль без відображення в консолі. Після входу можна додавати
книги, обкладинки та файли EPUB/PDF через адміністративну панель.
Облікові записи, файли книг і паролі з інших встановлень не входять до репозиторію.

Зупинення зі збереженням даних:

```powershell
docker compose stop
```

Не видаляйте Docker volumes, якщо потрібно зберегти бібліотеку.

## Розробка

Для запуску Python поза контейнером потрібні Python 3.11+, Microsoft ODBC Driver
17 for SQL Server та доступ до SQL Server і MinIO. Для збірки інтерфейсу
потрібні Node.js 22.12+ і pnpm.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\build_frontend.ps1
.\venv\Scripts\python.exe -m tools.run_server
```

Перед цим запустіть сервіси через `.\start.ps1`. Сервер розробки працює на
http://127.0.0.1:8001/ та використовує налаштування з `.env`.
Для Visual Studio відкрийте `Litera.sln`, для VS Code – папку репозиторію.
В обох випадках виберіть створене середовище `venv`.

Після зміни коду повторіть `.\start.ps1`, щоб оновити контейнер застосунку.
Після зміни React для сервера розробки виконайте `.\build_frontend.ps1`.

## Тести

```powershell
.\venv\Scripts\python.exe -m pytest -q
node --test frontend/src/reading-sync.test.mjs
```

Перевірка на окремій тимчасовій базі MS SQL Server:

```powershell
.\venv\Scripts\python.exe -m tests.run_mssql
```

## Резервне копіювання

```powershell
.\backup.ps1
.\verify-backup.ps1 -BackupFolder '.\backups\назва-копії'
```

Скрипти перевіряють контрольні суми та відновлення SQL і файлів MinIO
в тимчасові сховища. Папка `backups` не входить до Git.

## Пошта та публічний доступ

За замовчуванням листи приймає Mailpit. Для зовнішньої пошти вкажіть SMTP-сервер
замість `mailpit` у параметрі `SMTP_HOST` сервісу `web` в `docker-compose.yml`.
Решту параметрів `SMTP_*` і `PUBLIC_URL` задайте в `.env`, після чого виконайте
`docker compose up -d --force-recreate web`. Для захищеного SMTP використовується STARTTLS.

Docker-порти за замовчуванням доступні лише через `127.0.0.1`.
Для публічного розгортання потрібні HTTPS, відповідний `PUBLIC_URL`, налаштування
мережі та окремі облікові дані інфраструктури. Не додавайте `.env`, паролі або
резервні копії до Git.
