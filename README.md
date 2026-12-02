# Mazadak (مزادك) — Online Auction Platform

A web-based online auction platform built with Python and Django. Users can register, publish items for auction, place bids, and have the winning bidder picked automatically when an auction ends. The interface is available in **English and Arabic** (right-to-left), and shows prices in **US dollars or Iraqi dinars**.

On **phones and tablets** the site works like a mobile app: a floating tab bar, bottom sheets and step-by-step forms. On **desktop** it is a website with a collapsible sidebar.

Graduation project: *Design and Development of an Online Auction Platform Using Python*.

---

## Features

| Area | What it does |
| --- | --- |
| Interface | Phones and tablets (under 1024px): top app bar, floating tab bar per role, bottom sheets. Desktop: collapsible sidebar (remembered), top bar with breadcrumbs, modals. Toast messages for every action |
| Accounts | Register in 3 steps (account type, username and email, password), log in, reset a forgotten password, edit your profile, change your password |
| Settings | Language, preferred currency, notifications, and logout (with a confirmation). Logout appears only here |
| Listings | Sellers create and edit listings in 4 steps: details, photos (drag and drop, up to 8, the first is the cover), price and schedule, review |
| Browsing | Search by text, filter by category (with icons) and price, removable filter pills; live countdowns on every card |
| Bidding | A bid card on desktop and a bid sheet with a +/- stepper on phones. Bids update the page in place. Every bid must be at least the current highest bid plus the increment, checked inside one locked database transaction |
| Live updates | The auction page refreshes the highest bid, bid history and countdown every 5 seconds without reloading |
| Closing | A scheduled command closes ended auctions, records the winner and final price, and notifies the winner and seller |
| Dashboards | One page with tabs per role. Buyers: overview, my bids, won, watchlist, notifications. Sellers: also sales statistics and my listings. Administrators: statistics, live user search, listing moderation, reports, exchange rate |
| Languages and currency | English and Arabic (right to left); USD and IQD at an exchange rate the administrator sets |

## Technology

Python 3.13 · Django 5.2 LTS · HTML, CSS, JavaScript, Bootstrap 5.3 (stored in the project) · SQLite for development, PostgreSQL for deployment · Pillow for image validation · psycopg for PostgreSQL.

## Project structure

```text
online_auction/
├── manage.py
├── requirements.txt
├── auction_project/        settings, URLs, WSGI/ASGI
├── auctions/               the application: models, views, forms, admin, tests
│   ├── management/commands/
│   │   ├── close_auctions.py   automatic closure and winner selection
│   │   └── seed_demo.py        demo data for the presentation
│   ├── templatetags/money.py   amounts in the viewer's currency, dates, countdowns
│   └── templates/auctions/     landing, home (auctions list), item, create/edit listing, dashboard, results
├── templates/              base layout (phone and desktop shells), settings, error pages
│   ├── partials/           sidebar, tab bar, sheets, cards, uploader, toasts and other shared pieces
│   └── registration/       login, register, profile, password change and reset
├── static/
│   ├── css/                style.css (site), landing.css (landing page), Bootstrap
│   ├── js/                 app, select, wizard, upload, datetime, countdown, sidebar, admin-users, auction
│   └── images/             logos and icons.svg (the site's icon set)
├── media/auction_items/    uploaded photos
├── locale/ar/              Arabic translations
└── docs/                   design, test report, deployment, scheduling, user manual
```

---

## Quick setup (Windows)

Double-click **`setup.bat`** in the project folder. It:

1. Finds Python 3.12 or newer, and offers to install Python 3.13 with `winget` if it is missing.
2. Creates the `venv` virtual environment and installs the packages from `requirements.txt`.
3. Creates the database tables (`migrate`).
4. Asks whether to create an administrator account, add the demo data, schedule automatic closing, and start the site at http://127.0.0.1:8000.

It is safe to run again: steps that are already done are skipped. The manual steps below do the same thing one by one.

After that, double-click **`run.bat`** whenever you want to use the site. It applies any new database changes, starts the server and opens http://127.0.0.1:8000 in the browser. Keep its window open while you use the site. If the site is already running, it just opens the browser.

Forgot the administrator password? Run `venv\Scripts\python.exe manage.py changepassword <username>` in the project folder and type a new one.

## Installation (Windows)

You need **Python 3.12 or newer**. Open PowerShell in the project folder.

**1. Create and activate a virtual environment**

```powershell
python -m venv venv
venv\Scripts\activate
```

**2. Install the packages**

```powershell
pip install -r requirements.txt
```

**3. Create the database tables.** This also adds the 8 categories and the starting IQD exchange rate.

```powershell
python manage.py migrate
```

**4. Create your administrator account**

```powershell
python manage.py createsuperuser
```

**5. (Optional) Load the demo data for a presentation**

```powershell
python manage.py seed_demo
```

This creates 6 demo accounts (`demo_admin`, `demo_seller1`, `demo_seller2`, `demo_buyer1`–`demo_buyer3`) with one shared password, which is printed once. Use `--password <your choice>` to pick the password.

It also creates 8 listings covering every state: live, ending in about 12 minutes, upcoming, closed with a winner, and closed with no winner. Bids, notifications, a watchlist and a reported listing are included too.

`python manage.py seed_demo --remove` deletes only the `demo_` accounts and their listings. Your own data is never touched.

**6. Run the server**

```powershell
python manage.py runserver 127.0.0.1:8000
```

Open **http://127.0.0.1:8000**. Use `127.0.0.1` rather than `localhost`: on Windows, `localhost` adds about a 2-second delay to every request with Django's development server.

Where each person lands:
- **Visitors** see the landing page at "/". The auctions list is at `/auctions/`.
- **Buyers** go to the auctions list after logging in.
- **Sellers and administrators** go to their dashboard.

**7. Schedule automatic closing.** This has to be done once. `close_auctions` must run every minute so that ended auctions get their winner. Create the Windows task:

```bat
schtasks /Create /TN "Mazad close_auctions" /SC MINUTE /MO 1 /F /TR "\"C:\Users\asus\online_auction\venv\Scripts\python.exe\" \"C:\Users\asus\online_auction\manage.py\" close_auctions"
```

You can also run it by hand at any time with `python manage.py close_auctions`. Bids after the closing time are refused either way. See [docs/scheduling.md](docs/scheduling.md) for checking and removing the task, and for Linux cron.

**Password-reset emails** are printed in the terminal during development, not sent.

---

## Running the tests

```powershell
python manage.py test auctions
```

**179 automated tests** cover the categories in Section 13 of the plan: functional, validation, authorization, boundary, concurrency, security and database. The two concurrency tests only run against PostgreSQL. Tests for the redesigned interface cover the role redirects, Settings, logout, password change, the admin search endpoints, the fetch-based actions and each fixed display bug. Results, the manual usability checklist and load-test figures are in [docs/test_report.md](docs/test_report.md).

## PostgreSQL and deployment

Setting `DJANGO_DB_NAME` (plus `DJANGO_DB_USER`, password and so on) switches the project from SQLite to PostgreSQL.

[docs/deployment.md](docs/deployment.md) explains:
- every environment variable;
- how to run the local demo with `DEBUG = False` on PostgreSQL;
- the steps for a public server: HTTPS, Gunicorn and nginx, backups and logging.

## Editing translations

Arabic translations are in `locale/ar/LC_MESSAGES/django.po`. The compiled `django.mo` is included, so you only need GNU gettext if you change texts. After editing:

```powershell
$env:PATH = "C:\Users\asus\tools\gettext\bin;$env:PATH"
python manage.py makemessages -l ar --ignore "venv/*"
python manage.py compilemessages --ignore "venv/*"
```

## Documentation

| Document | Contents |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | Owner decisions, three-layer architecture, request flow, page list, currency and language design |
| [docs/data_model.md](docs/data_model.md) | Entities, fields, relationships, ER diagram, auction states |
| [docs/user_manual.md](docs/user_manual.md) | How buyers, sellers and administrators use the site |
| [docs/scheduling.md](docs/scheduling.md) | Scheduling `close_auctions` |
| [docs/deployment.md](docs/deployment.md) | `DEBUG=False`, PostgreSQL, HTTPS, backups, logging |
| [docs/test_report.md](docs/test_report.md) | Every test case with expected and actual result; load test |
| `docs/load_test.py` | The load-test script used for the performance results |

## Files and folders outside the project

These were created during development on this computer and are not needed to run the app:

| Path | What it is |
| --- | --- |
| `C:\Users\asus\tools\gettext` | GNU gettext for Windows, used only to rebuild translations |
| `C:\Users\asus\tools\pgtest` | Data folder of a private PostgreSQL test server (port 5433) used for the concurrency tests. It is stopped, and safe to delete |

## If you put the project in Git

Do not commit `venv/`, `db.sqlite3`, `media/` (uploaded photos), `staticfiles/` (built by `collectstatic`) or any file containing secrets.
