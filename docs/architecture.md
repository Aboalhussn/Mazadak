# Architecture — Online Auction Platform

Phase 1 (Design) deliverable. Source of truth: `PROJECT_PLAN.md`.

---

## 1. Owner decisions (PROJECT_PLAN.md Section 17)

Answers given by the project owner on 2026-10-31.

| # | Question | Owner's answer | How it is applied |
| --- | --- | --- | --- |
| 1 | UI language | **Both** (English and Arabic) | Django i18n for all interface text. Arabic pages render right-to-left with Bootstrap's RTL stylesheet. See §6. |
| 2 | Branding and colours | **Follow the design reference** | Layouts follow the brief's references A–D (PROJECT_PLAN.md §12). The owner also asked for a **clean UI**. Proposed name and palette are in §7 and wait for approval. |
| 3 | Sellers bid on other sellers' items | **Yes** | Any active, logged-in buyer or seller may bid. Bids on one's own item are always rejected. Admins cannot bid. |
| 4 | Photos | **Multiple per item**, as in the plan | `ItemImage` model, several images per item. |
| 5 | Reported problems | **(b)** "Report listing" form stored as a Notification to admins | No new entity. Each admin receives a `report` notification linked to the item. |
| 6 | Closure scheduling | **Default**: periodic management command | `python manage.py close_auctions`, run every minute by Windows Task Scheduler. No Celery. |
| 7 | Optional extensions | **Owner left the choice to Claude Code** | **Watchlist UI only.** See §1.1. |
| 8 | Deployment target | **Local demo** | Runs on the owner's machine. SQLite for day-to-day work; the local PostgreSQL 18 install is used for the concurrency test and the Phase 8 `DEBUG = False` run. |
| 9 | Currency | **USD and IQD.** Each user picks one in their profile; the admin sets the exchange rate. | Prices are stored in USD and shown in each user's chosen currency at the admin's rate. See §5. |
| 10 | Project location | Owner left the choice to Claude Code | `C:\Users\asus\online_auction`, kept outside OneDrive so the virtual environment and database are not synced. |

### 1.1 Optional extensions chosen

| Extension | Chosen | Reason |
| --- | --- | --- |
| Watchlist UI | **Yes** | The model exists anyway (Phase 2), and the brief's data design lists it. It costs one toggle button and one dashboard list. |
| Real-time bidding (Channels) | No | The Core JavaScript polling already covers live bid information for a local demo. Channels adds a new server type (ASGI + channel layer). |
| Email notifications | No | The demo runs locally with the console email backend, so emails would only print in the terminal. In-app notifications cover the same events. |
| Test-mode payments | No | Needs a third-party gateway account and internet access during the demo. Nothing in the Core scope depends on it. |

---

## 2. Three-layer architecture (Step 2)

```mermaid
flowchart TB
    subgraph P["Presentation layer"]
        direction LR
        T["Django templates<br/>HTML + Bootstrap 5 (LTR / RTL)"]
        JS["static/js/auction.js<br/>polling + countdown"]
        CSS["static/css/style.css"]
    end
    subgraph A["Application layer (Django)"]
        direction LR
        AUTH["Authentication<br/>and role checks"]
        LIST["Listings<br/>and images"]
        BID["Bidding engine<br/>(atomic, row lock)"]
        CLOSE["close_auctions<br/>command"]
        ADM["Admin dashboard<br/>and Django admin"]
        I18N["i18n + currency<br/>display"]
    end
    subgraph D["Data layer"]
        direction LR
        DB[("SQLite (dev)<br/>PostgreSQL (tests / demo)")]
        MEDIA[["media/auction_items/"]]
    end
    P -->|HTTP request| A
    A -->|rendered page / JSON| P
    A -->|ORM| DB
    LIST -->|image files| MEDIA
    SCHED["Windows Task Scheduler<br/>(every minute)"] --> CLOSE
```

| Layer | Contents |
| --- | --- |
| **Presentation** | Django templates extending `templates/base.html`; Bootstrap 5 (LTR and RTL builds); `style.css`; `auction.js` for polling and the countdown. Separate dashboard sections for buyers, sellers and administrators. |
| **Application** | One Django app, `auctions`: authentication and role checks, listings and images, the bidding engine, auction closure, notifications, admin moderation, i18n and currency display. |
| **Data** | SQLite in development, PostgreSQL for the concurrency test and the demo run. Image files under `media/auction_items/`. Users, auction items, bids, and transaction records (winner and final price stored on each item). |

## 3. Request flow

```mermaid
sequenceDiagram
    actor U as User (browser)
    participant MW as Django middleware<br/>(session, CSRF, locale, auth)
    participant V as View
    participant F as Form
    participant DB as Database
    U->>MW: HTTP request
    MW->>V: request with user, language
    V->>V: permission check (login, role, ownership)
    alt not allowed
        V-->>U: redirect to login or 403
    end
    V->>F: validate input (server side)
    alt invalid
        F-->>U: page with error messages
    end
    V->>DB: read / write (atomic for bids and closure)
    DB-->>V: result
    V-->>U: rendered page (or JSON for polling)
```

1. A user sends a request through the website.
2. Middleware sets the session, checks the CSRF token on POST, picks the language and loads the user.
3. The view checks permissions **on the server** (login, role, ownership).
4. A Django form validates the input.
5. The database stores or retrieves the data. Bids and closure run inside `transaction.atomic()` with `select_for_update()`.
6. Django returns the updated page, or JSON for the polling endpoint.

## 4. Pages and URL map (for owner approval)

Section 9 of the plan, plus the rows marked **new**, which follow from the owner's decisions. Every POST uses a Django form with a CSRF token.

| URL | View | Template | Access | Content |
| --- | --- | --- | --- | --- |
| `/` | `home` | `auctions/home.html` | everyone | live auction cards, search, category and price filters |
| `/auction/<id>/` | `item_detail` | `auctions/item_detail.html` | everyone (bidding needs login) | gallery, description, highest bid, countdown, bid form, bid history, status, result after closure |
| `/auction/<id>/bid/` (POST) | `place_bid` | — | buyer or seller (not own item) | bidding engine |
| `/auction/<id>/status/` | `auction_status` | JSON | everyone | polling endpoint |
| `/auction/create/` | `create_auction` | `auctions/create_auction.html` | seller | listing form |
| `/auction/<id>/edit/` | `edit_auction` | `auctions/create_auction.html` | owner seller | same form, pre-filled |
| `/auction/<id>/watch/` (POST) | `toggle_watchlist` | — | logged in | **new** (decision 7): add or remove from watchlist |
| `/auction/<id>/report/` | `report_listing` | `auctions/item_detail.html` (form section) | logged in | **new** (decision 5): report a listing to admins |
| `/dashboard/` | `dashboard` | `auctions/dashboard.html` | logged in | role-based sections |
| `/results/` | `results` | `auctions/results.html` | logged in | ended auctions, winner, final amount, own winning status |
| `/admin-panel/users/<id>/toggle/` (POST) | `toggle_user` | — | admin | activate or deactivate a user |
| `/admin-panel/auction/<id>/remove/` (POST) | `remove_listing` | — | admin | set status `removed` |
| `/admin-panel/exchange-rate/` (POST) | `update_exchange_rate` | — (form on dashboard) | admin | **new** (decision 9): set the USD → IQD rate |
| `/notifications/read/` (POST) | `mark_notifications_read` | — | logged in | mark notifications as read |
| `/i18n/setlang/` (POST) | Django `set_language` | — | everyone | **new** (decision 1): switch English / Arabic |
| `/accounts/register/` | `register` | `registration/register.html` | guest | registration |
| `/accounts/login/` | Django `LoginView` | `registration/login.html` | guest | login |
| `/accounts/logout/` (POST) | Django `LogoutView` | — | logged in | logout |
| `/accounts/password_reset/…` | Django password-reset views | `registration/password_reset_*.html` | guest | password reset (console email) |
| `/accounts/profile/` | `profile` | `registration/profile.html` | logged in | name, email, **preferred currency** |
| `/admin/` | Django admin | built-in | admin | full model management |

Role checks are decorators in `auctions/views.py` (`seller_required`, `admin_required`, `bidder_required`) applied to every protected view.

## 5. Currency design (decision 9)

- **Base currency is USD.** All money fields stay `DecimalField(12, 2)` in USD, as the plan specifies. One currency in the database keeps the bid rule `B_new ≥ B_current + ΔB` exact.
- **Exchange rate:** a small `ExchangeRate` table holds "IQD per 1 USD". Only admins change it, from the admin dashboard or Django admin. Each change records who made it and when. See `data_model.md`.
- **Display:** a template tag shows every amount in the viewer's currency. USD shows 2 decimals (`$1,250.00`). IQD shows whole dinars (`1,637,500 IQD` in English, `1,637,500 د.ع` in Arabic). Guests see USD.
- **Input:** sellers and bidders type amounts in their own currency. The form converts to USD and rounds to the nearest cent before validation and saving.
- **Minimum bid shown to IQD users** is rounded **up** to the next whole dinar. Typing exactly the shown minimum then always passes the rule after conversion.
- **Rate changes** affect display only. Stored USD amounts, accepted bids and final prices never change. An IQD amount shown for a past auction uses the current rate, and the page says so.
- **Polling endpoint** (`GET /auction/<id>/status/`): the plan's fields stay (`highest_bid` in USD, `bid_count`, `status`, `end_time`, `server_time`). The rest are display values in the viewer's currency and language, so `auction.js` only has to copy text into the page:
  - `highest_bid_display`, `price_label`, `currency`
  - `bid_count_display`, `minimum_bid_display`, `minimum_bid_input`
  - `status_label`, `status_css`, `is_open`, `you_are_highest`
  - `start_time`
  - `bids`: the 20 highest bids, each with bidder, amount and time. Other bidders appear masked as `a***e`; your own bids show as "You".
- **SQLite locking:** in development SQLite runs with `transaction_mode = IMMEDIATE`. Each bid's transaction takes the write lock first, so concurrent bids queue up instead of failing with "database is locked". Real row locking (`select_for_update`) is tested against PostgreSQL in Phase 7.

## 6. Bilingual design (decision 1)

- `LANGUAGES = [("en", "English"), ("ar", "العربية")]`, `LocaleMiddleware`, and a language switch in the navbar that posts to Django's `set_language`. The choice is kept in a cookie. URLs carry no language prefix.
- First visit: the browser's language is used. If it is neither English nor Arabic, the site uses **English** (`LANGUAGE_CODE = "en"`).
- All template text uses `{% translate %}` / `{% blocktranslate %}`, and all Python messages use `gettext`. Arabic strings live in `locale/ar/LC_MESSAGES/django.po`.
- `base.html` sets `<html lang dir>` from the active language and loads `bootstrap.rtl.min.css` for Arabic. Custom CSS uses logical properties (`margin-inline-start`, and so on) so one stylesheet works in both directions.
- **User content** (titles, descriptions) is shown as the seller wrote it and is not translated.
- **Category names** have an English and an Arabic field, because admins create them and they appear in navigation and filters.
- **Notifications** store a `kind`. The sentence is built when the notification is shown, so it appears in the reader's current language, not the language active when it was created.
- **Prerequisite (Phase 2):** `compilemessages` needs GNU gettext. It is not installed on this machine (`msgfmt` was not found).

## 7. Visual design (decision 2): proposal for approval

The brief's references are layouts, not pixel designs. Each one maps to a page:

| Reference | Page | Layout |
| --- | --- | --- |
| A. Home page | `home.html` | search and filter bar, then a responsive grid of auction cards (image, countdown, title, current price, "Place Bid") |
| B. Auction details | `item_detail.html` | main image with thumbnails; side panel with starting price, current bid, countdown, amount input, "Place Bid"; live bid list below |
| C. Seller dashboard | `dashboard.html` (seller) | sidebar on desktop (top tabs on phones), statistic cards, listings table |
| D. Admin dashboard | `dashboard.html` (admin) | statistic cards, user-growth chart, user table with status and actions |

**Clean UI rules** (owner request):

- Lots of white space, a single accent colour, flat cards with a 1px border and no heavy shadows, one primary button per screen.
- **Proposed name:** **Mazad — مزاد** (the Arabic word for "auction"). It reads well in both languages and can be changed in `base.html`.
- **Proposed palette:**

| Role | Colour |
| --- | --- |
| Background | `#F8FAFC` |
| Surface (cards) | `#FFFFFF` |
| Border | `#E2E8F0` |
| Text | `#0F172A` |
| Muted text | `#64748B` |
| Accent / primary | `#2563EB` |
| Success ("You are the highest bidder", won) | `#16A34A` |
| Warning (ending in under 1 hour) | `#D97706` |
| Danger (errors, removed) | `#DC2626` |

- **Font:** the system font stack (Segoe UI on Windows covers Latin and Arabic). Nothing is loaded from the internet.
- **Bootstrap 5.3** CSS (LTR + RTL) and JS are stored in `static/`, not loaded from a CDN, so the local demo works offline.
- **Admin user-growth chart:** a plain inline SVG bar chart built in the template, so no chart library is added.

## 8. Key mechanisms (summary; details in PROJECT_PLAN.md §8)

- **Bidding:** the 9 steps of §8.3 inside `transaction.atomic()`, with `select_for_update()` on the auction row. The time window is checked inside every bid, so a bid after `end_time` fails even before `close_auctions` runs. Admin accounts cannot bid.
- **Closure:** `close_auctions` activates due `scheduled` items, then closes every item past `end_time` under a row lock. It sets the winner and final price (or `no_winner`) and creates notifications. It is safe to run repeatedly. How to schedule it is in `docs/scheduling.md`.
- **Displayed status:** pages work out "open / not started / ended" from the current time, so the page is correct in the up-to-one-minute gap before the command runs.
- **Reports:** the "Report listing" form (reason text) creates one `report` notification per active admin, linked to the item. Reports show in the admin dashboard's monitoring section.

## 9. Development environment (checked 2026-10-31)

| Tool | Status |
| --- | --- |
| Python | 3.13.0 ✓ |
| PostgreSQL | 18 installed (`C:\Program Files\PostgreSQL\18\bin`) ✓ |
| GNU gettext (`msgfmt`) | **missing**: needed in Phase 2 for Arabic translations |
| Django | to be installed in Phase 2: **5.2 LTS** (supported until April 2028) |

## 10. File additions beyond PROJECT_PLAN.md §6.1 (need approval)

The owner's answers require these files. Everything else follows §6 and §6.1 exactly.

| Addition | Required by |
| --- | --- |
| `locale/ar/LC_MESSAGES/django.po` (+ compiled `.mo`) | Decision 1: Arabic translations |
| `auctions/templatetags/__init__.py`, `auctions/templatetags/money.py` | Decision 9: `{% money %}` tag that converts and formats amounts in the viewer's currency |
| `static/css/bootstrap.min.css`, `static/css/bootstrap.rtl.min.css`, `static/js/bootstrap.bundle.min.js` | Bootstrap (already in the stack) stored locally for the offline demo and RTL |
