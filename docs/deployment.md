# Deployment Guide

Phase 8 deliverable (PROJECT_PLAN.md §14). The owner chose a **local demonstration** (decision 8). Part A covers running the app the way it would run in production: `DEBUG = False`, PostgreSQL, collected static files. Part B lists the extra steps for a public host.

---

## Environment variables

All deployment values come from environment variables (`auction_project/settings.py`). **Never put secrets in the code or in Git.**

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_DEBUG` | `true` | Set to `false` for the demo and for deployment |
| `DJANGO_SECRET_KEY` | development key | **Required** when `DJANGO_DEBUG=false`; the app refuses to start without it |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host names the site answers to |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | For HTTPS deployments, e.g. `https://auction.example.com` |
| `DJANGO_DB_NAME` | not set (SQLite) | Setting it switches to PostgreSQL |
| `DJANGO_DB_USER` / `DJANGO_DB_PASSWORD` | empty | PostgreSQL login. The password can also come from PostgreSQL's `pgpass.conf` |
| `DJANGO_DB_HOST` / `DJANGO_DB_PORT` | `localhost` / `5432` | PostgreSQL server |
| `DJANGO_SERVE_MEDIA` | same as `DEBUG` | `true` lets Django serve uploaded photos (local demo only) |
| `DJANGO_MEDIA_ROOT` | `<project>/media` | Where uploaded photos are stored |
| `DJANGO_HTTPS` | `false` | `true` behind HTTPS: secure cookies, HTTP→HTTPS redirect, HSTS |
| `DJANGO_HSTS_SECONDS` | `3600` | HSTS lifetime when `DJANGO_HTTPS=true` (raise to `31536000` once stable) |
| `DJANGO_HSTS_INCLUDE_SUBDOMAINS` / `DJANGO_HSTS_PRELOAD` | `false` | Domain-wide HSTS choices for the domain owner |
| `DJANGO_LOG_LEVEL` | `WARNING` | Level for Django's own log messages |
| `DJANGO_EMAIL_BACKEND` | console | Real SMTP backend for password-reset emails in deployment |

Generate a secret key:

```bash
venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

---

## Part A: Local demo with `DEBUG = False` and PostgreSQL (Windows)

**1. PostgreSQL.** Create a database and a user for the app. The user needs `CREATEDB` only if you also run the tests against it.

```bash
"C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost -c "CREATE ROLE mazad LOGIN CREATEDB PASSWORD 'your-password'" -c "CREATE DATABASE mazad OWNER mazad"
```

**2. Settings for this PowerShell window.** Use your own secret key and password.

```powershell
$env:DJANGO_DEBUG = 'false'
$env:DJANGO_SECRET_KEY = '<generated key>'
$env:DJANGO_DB_NAME = 'mazad'
$env:DJANGO_DB_USER = 'mazad'
$env:DJANGO_DB_PASSWORD = '<your-password>'
$env:DJANGO_SERVE_MEDIA = 'true'
```

**3. Database tables, static files, administrator account:**

```bash
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe manage.py collectstatic --noinput
venv\Scripts\python.exe manage.py createsuperuser
```

**4. Run.** Use `127.0.0.1` rather than `localhost`. On Windows, `localhost` tries IPv6 first, which adds about 2 seconds to every request (`docs/test_report.md` §10).

```bash
venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --insecure
```

`--insecure` lets the development server deliver CSS and JavaScript while `DEBUG` is off. It is acceptable for a demo on your own computer, never for a public server.

**5. Scheduled closing.** Create the Windows Task Scheduler task from `docs/scheduling.md`. The task must see the same environment variables, so either set them for your Windows user account (System Properties → Environment Variables) or point the task at a small `.bat` file that sets them and then runs `close_auctions`.

**What was verified on 2026-10-31.** The app ran with `DEBUG=False` on PostgreSQL 18, using a temporary test server on port 5433:
- `migrate` applied all migrations.
- `collectstatic` copied 132 files.
- Home, item, dashboard and results pages worked; CSS, JS and photos loaded with status 200.
- A bid was placed and saved; the closed auction showed its winner.
- The custom 404 and 403 pages appeared.
- The admin statistics came from PostgreSQL.
- `check --deploy` showed only the 4 HTTPS warnings (W004, W008, W012, W016). They are expected over plain HTTP and disappear with `DJANGO_HTTPS=true`, which is covered by an automated test.

---

## Part B: Public deployment (Linux server)

These are the Section 14 steps for a public host. For example, Ubuntu with nginx, Gunicorn and PostgreSQL.

1. **Configure PostgreSQL.** Create the database and user as in A.1, using a strong password.
2. **Environment variables.** Set `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS=auction.example.com`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://auction.example.com`, the `DJANGO_DB_*` values and `DJANGO_HTTPS=true`. Put them in a systemd `EnvironmentFile` that only root can read, not in Git.
3. **Static and media files.**
   - Run `python manage.py collectstatic --noinput`.
   - nginx serves `/static/` from `staticfiles/` and `/media/` from the media folder, or from managed storage such as S3-compatible storage.
   - Keep `DJANGO_SERVE_MEDIA=false`.
4. **Enable HTTPS.** Get a certificate, for example with Let's Encrypt and certbot. nginx terminates TLS and sends `X-Forwarded-Proto` to the app.
5. **`DEBUG = False` and `ALLOWED_HOSTS`.** Covered by step 2. Confirm with `python manage.py check --deploy`.
6. **Run database migrations.** `python manage.py migrate`, then `createsuperuser`.
7. **Web and application server.** `pip install gunicorn`, then run `gunicorn auction_project.wsgi:application --workers 3 --bind 127.0.0.1:8000` as a systemd service, with nginx proxying to it.
   - WSGI is enough: the optional Channels/ASGI real-time feature was not chosen.
   - Gunicorn does not run on Windows, so it is not in `requirements.txt`. Install it on the Linux server only.
8. **Scheduled closing.** Add the cron line from `docs/scheduling.md`.
9. **Backups, logging and error handling.** See below.
10. **Final acceptance testing.**
    - Run `python manage.py test auctions` on the server with the production database settings; the test runner creates its own test database.
    - Click through `docs/user_manual.md` for each role.

---

## Backups

**Database.** Use PostgreSQL's own tools.

```bash
pg_dump -h localhost -U mazad -Fc -f mazad-YYYY-MM-DD.dump mazad
```

To restore into an empty database:

```bash
createdb -h localhost -U mazad mazad_restored
pg_restore -h localhost -U mazad -d mazad_restored mazad-YYYY-MM-DD.dump
```

**Photos.** Copy the `media/` folder along with the database dump. The database stores only the file names.

**Tested on 2026-10-31.**
- `pg_dump` produced a 57.7 KB dump.
- `pg_restore` into a new database exited with code 0.
- The restored copy had the same 4 users, 4 items, 5 bids, 8 notifications, 4 images and highest bid ($1,850.00) as the original.
- `migrate --check` reported no missing migrations, and `close_auctions` ran against the copy.

**Windows note.** `pg_dump` cannot write to paths longer than 260 characters, so use a short folder such as `C:\backups`.

## Logging and error handling

- **Logs.** Warnings and errors, including the full traceback of any server error while `DEBUG` is off, go to the console. Gunicorn and systemd, or the PowerShell window locally, collect them. The development server also logs one line per request.
- **Error pages.** Visitors see friendly pages instead of debug pages: `templates/404.html`, `templates/403.html` and `templates/500.html`, in English and Arabic. The 500 page does not depend on the database or the shared layout, so it still renders when those are the cause of the error. Automated tests cover all three.
- **Configuration errors.** A missing `DJANGO_SECRET_KEY` with `DEBUG` off stops the app at startup with a clear message, so it never runs with the development key. A test covers this.
