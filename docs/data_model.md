# Data Model — Online Auction Platform

Phase 1 (Design) deliverable. Based on PROJECT_PLAN.md §7. Rows marked **(decision N)** come from the owner's answers recorded in `architecture.md` §1.

Conventions: money is always `DecimalField(12, 2)` **in USD** and never `FloatField`. All datetimes are timezone-aware (`USE_TZ = True`, stored in UTC; displayed as `TIME_ZONE = "Asia/Baghdad"`).

---

## 1. Entity–relationship diagram

```mermaid
erDiagram
    USER ||--o{ AUCTION_ITEM : "sells"
    USER |o--o{ AUCTION_ITEM : "wins"
    CATEGORY ||--o{ AUCTION_ITEM : "contains"
    AUCTION_ITEM ||--o{ ITEM_IMAGE : "has"
    AUCTION_ITEM ||--o{ BID : "receives"
    USER ||--o{ BID : "places"
    USER ||--o{ WATCHLIST : "follows"
    AUCTION_ITEM ||--o{ WATCHLIST : "is followed in"
    USER ||--o{ NOTIFICATION : "receives"
    AUCTION_ITEM |o--o{ NOTIFICATION : "is about"
    USER |o--o{ EXCHANGE_RATE : "last updated"

    USER {
        int id PK
        string username UK
        string email UK
        string password "hashed by Django"
        string first_name
        string last_name
        string role "buyer, seller, admin"
        string preferred_currency "USD, IQD"
        string phone "contact number"
        bool is_active
        bool is_staff
        datetime date_joined
    }
    CATEGORY {
        int id PK
        string name UK "English"
        string name_ar UK "Arabic"
        text description
    }
    AUCTION_ITEM {
        int id PK
        int seller_id FK
        int category_id FK
        string title
        text description
        decimal starting_price "USD, above 0"
        decimal min_increment "USD, above 0"
        datetime start_time
        datetime end_time "after start_time"
        string status
        int winner_id FK "nullable"
        decimal final_price "USD, nullable"
        datetime created_at
    }
    ITEM_IMAGE {
        int id PK
        int item_id FK
        string image "auction_items/"
        datetime uploaded_at
    }
    BID {
        int id PK
        int item_id FK
        int bidder_id FK
        decimal amount "USD"
        datetime timestamp
    }
    WATCHLIST {
        int id PK
        int user_id FK
        int item_id FK
        datetime date_added
    }
    NOTIFICATION {
        int id PK
        int user_id FK
        int item_id FK "nullable"
        string kind
        text message
        datetime timestamp
        bool is_read
    }
    EXCHANGE_RATE {
        int id PK
        string currency UK "IQD"
        decimal rate "IQD per 1 USD"
        datetime updated_at
        int updated_by_id FK "nullable"
    }
```

## 2. Relationships

| Relationship | Cardinality | Django field | `on_delete` |
| --- | --- | --- | --- |
| A seller creates many auction items | User 1 — N AuctionItem | `AuctionItem.seller`, `related_name="listings"` | `PROTECT` |
| An item may have one winner; a user may win many | User 0..1 — N AuctionItem | `AuctionItem.winner`, `related_name="won_items"` | `PROTECT` |
| A category contains many items | Category 1 — N AuctionItem | `AuctionItem.category`, `related_name="items"` | `PROTECT` |
| An item has many photographs | AuctionItem 1 — N ItemImage | `ItemImage.item`, `related_name="images"` | `CASCADE` |
| An item receives many bids | AuctionItem 1 — N Bid | `Bid.item`, `related_name="bids"` | `PROTECT` |
| A user places many bids | User 1 — N Bid | `Bid.bidder`, `related_name="bids"` | `PROTECT` |
| A user follows many auctions (watchlist) | User N — N AuctionItem through Watchlist | `Watchlist.user`, `Watchlist.item` | `CASCADE` |
| A user receives many notifications | User 1 — N Notification | `Notification.user`, `related_name="notifications"` | `CASCADE` |
| A notification may concern one item | AuctionItem 0..1 — N Notification | `Notification.item` | `CASCADE` |
| An admin last updated the exchange rate | User 0..1 — N ExchangeRate | `ExchangeRate.updated_by` | `SET_NULL` |

`PROTECT` keeps the auction history intact. Users are **deactivated** (`is_active = False`) by an admin, never deleted. Listings are **removed** by status, never deleted.

## 3. Entities

### 3.1 User (`auctions.User`, extends `AbstractUser`)

| Field | Type | Notes |
| --- | --- | --- |
| id | auto | User ID |
| username | inherited | unique |
| email | `EmailField(unique=True)` | required; needed for password reset |
| password | inherited | Django hashers only |
| first_name, last_name | inherited | editable on the profile page |
| role | `CharField(choices)` | `buyer` (default), `seller`, `admin` |
| preferred_currency | `CharField(choices)` | `USD` (default), `IQD`; editable on the profile page **(decision 9)** |
| phone | `CharField(max_length=20, blank=True)` | Contact number, stored as digits with an optional leading `+`. Required (in the forms) for buyers and sellers, optional for admins. Visible only to admins, and to the seller of an auction once it has closed, next to the winner (migration `0004_user_phone`) |
| is_active | inherited | the admin dashboard toggles it |
| is_staff | inherited | set to `True` automatically when `role = admin` |

- `AUTH_USER_MODEL = "auctions.User"` is set before the first `migrate`.
- Registration offers only `buyer` and `seller`. Admins are created with `createsuperuser` or by an admin.

### 3.2 Category

| Field | Type | Notes |
| --- | --- | --- |
| id | auto | |
| name | `CharField(max_length=100, unique=True)` | English name |
| name_ar | `CharField(max_length=100, unique=True)` | Arabic name **(decision 1)** |
| description | `TextField(blank=True)` | |

Shown with the name in the active language. Seed categories come from a data migration in Phase 3.

### 3.3 AuctionItem

| Field | Type | Notes |
| --- | --- | --- |
| id | auto | Item ID |
| seller | FK → User | |
| category | FK → Category | |
| title | `CharField(max_length=200)` | |
| description | `TextField` | |
| starting_price | `DecimalField(12, 2)` | USD, > 0 |
| min_increment | `DecimalField(12, 2)` | USD, > 0 (ΔB) |
| start_time | `DateTimeField` | |
| end_time | `DateTimeField` | > start_time |
| status | `CharField(choices)` | see §4 |
| winner | FK → User, `null=True` | set at closure |
| final_price | `DecimalField(12, 2)`, `null=True` | USD, set at closure |
| created_at | `DateTimeField(auto_now_add=True)` | |

Database constraints (`CheckConstraint`): `starting_price > 0`, `min_increment > 0`, `end_time > start_time`.
Index: `(status, end_time)`, used by the home page and `close_auctions`.

### 3.4 ItemImage

| Field | Type |
| --- | --- |
| item | FK → AuctionItem, cascade |
| image | `ImageField(upload_to="auction_items/")`, validated by Pillow |
| uploaded_at | `DateTimeField(auto_now_add=True)` |

The first image (earliest `uploaded_at`) is the cover image on cards.

### 3.5 Bid

| Field | Type | Notes |
| --- | --- | --- |
| id | auto | Bid ID |
| item | FK → AuctionItem | |
| bidder | FK → User | |
| amount | `DecimalField(12, 2)` | USD |
| timestamp | `DateTimeField(auto_now_add=True)` | |

- Index on `(item, -amount)` for the highest-bid lookup.
- Default ordering: `-amount, timestamp`.

### 3.6 Watchlist

| Field | Type |
| --- | --- |
| user | FK → User |
| item | FK → AuctionItem |
| date_added | `DateTimeField(auto_now_add=True)` |

`unique_together = (user, item)`. The UI is enabled **(decision 7)**.

### 3.7 Notification

| Field | Type | Notes |
| --- | --- | --- |
| user | FK → User | recipient |
| item | FK → AuctionItem, `null=True` | the auction concerned; lets admins open a reported listing **(decisions 1, 5)** |
| kind | `CharField(choices)` | `outbid`, `new_bid`, `won`, `sold`, `no_winner`, `report` **(decision 1)** |
| message | `TextField(blank=True)` | free text: the reporter's reason for `report` |
| timestamp | `DateTimeField(auto_now_add=True)` | |
| is_read | `BooleanField(default=False)` | |

The visible sentence ("You were outbid on *Camera*…") is built from `kind` and `item` when the notification is shown, so it appears in the reader's current language.

| Event | `kind` | Recipients |
| --- | --- | --- |
| Bid accepted | `outbid` / `new_bid` | previous highest bidder / seller |
| Closed with a winner | `won` / `sold` | winner / seller |
| Closed with no bids | `no_winner` | seller |
| Listing reported | `report` | every active admin |

### 3.8 ExchangeRate **(decision 9)**

| Field | Type | Notes |
| --- | --- | --- |
| currency | `CharField(choices, unique=True)` | `IQD` (USD is the base and is never stored) |
| rate | `DecimalField(12, 4)` | IQD per 1 USD; `CheckConstraint rate > 0` |
| updated_at | `DateTimeField(auto_now=True)` | |
| updated_by | FK → User, `null=True` | admin who last changed it |

One row per currency. A data migration creates the `IQD` row with a starting rate that the admin then adjusts. Changing the rate changes display only (see `architecture.md` §5).

## 4. Auction status lifecycle

```mermaid
stateDiagram-v2
    [*] --> scheduled: published, start_time in the future
    [*] --> active: published, start_time reached
    scheduled --> active: close_auctions (start_time passed)
    active --> closed: close_auctions (end_time passed, has bids)
    active --> no_winner: close_auctions (end_time passed, no bids)
    scheduled --> removed: admin removes
    active --> removed: admin removes
    closed --> [*]
    no_winner --> [*]
    removed --> [*]
```

- A bid is accepted only if `status in (scheduled, active)` **and** `start_time ≤ now < end_time`, checked under a row lock. Status alone is never trusted.
- `removed` items keep their bids for the record but never get a winner and are hidden from browsing.
- Once an item has a bid, the seller can no longer change `starting_price`, `min_increment`, `start_time` or `end_time`.

## 5. Bid rule with currency

```
B_current = highest bid amount, or starting_price if no bids     (USD)
minimum   = B_current + min_increment                             (USD)
accept if B_new_usd ≥ minimum
```

- `B_new_usd` is the amount the user typed, converted to USD at the current rate and rounded to the nearest cent.
- IQD users see `ceil(minimum × rate)` dinars as the minimum. Typing that value always converts back to at least `minimum`.
- The brief's example (starting price $100, increment $5): $100 rejected, $103 rejected, $105 accepted, $110 accepted, $108 rejected after $110.
