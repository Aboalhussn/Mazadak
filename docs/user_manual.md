# User Manual — Mazadak (مزادك) Online Auctions

This manual explains how to use the site as a **visitor**, **buyer**, **seller** or **administrator**. Screen names are given in English with the Arabic label in brackets.

---

## 1. Finding your way around

The site has two layouts, chosen automatically by screen width.

### Phones and tablets (under 1024px)

- **Top bar:** the page title, a **back** button on inner pages, and the **bell** (الإشعارات) with the number of unread notifications.
- **Tab bar:** a floating bar at the bottom with icon buttons. The open tab is highlighted in white.

  | Role | Tabs |
  | --- | --- |
  | Buyer | Auctions · Watchlist · My bids · Results · Profile |
  | Seller | Dashboard · Auctions · **+** Create listing (centre) · Results · Profile |
  | Administrator | Dashboard · Users · Listings · Reports · Profile |

- **Sheets:** filters, bidding, reports and confirmations slide up from the bottom. Close them with **×**, by tapping outside, or with the Esc key.

### Desktop (1024px and wider)

- **Sidebar:** on the right in Arabic, on the left in English. It shows your name and role, then the same sections as the tab bar, then **Profile** (الملف الشخصي) and **Settings** (الإعدادات) at the bottom.
- **Collapse the sidebar** to icons with the button next to the logo. The site remembers your choice.
- **Top bar:** the page title and breadcrumbs, a search box on auction pages, a language button and the bell.
- Sheets open as centred windows instead.

### Messages

Every action (bid, watch, report, save) confirms itself with a short message at the top of the screen. It disappears after about 3 seconds: green for success, red for a problem.

### Visitors

Visitors see the landing page at the site's address. The header (or the **⋮** menu on phones) has **Auctions**, **Log in**, **Sign up** and the language button.

---

## 2. Account

### Creating an account (3 steps)

1. Click **Sign up** (إنشاء حساب), or the **New account** (حساب جديد) tab on the login screen.
2. **Account type:** choose **Buyer** (مشتري) or **Seller** (بائع). Administrator accounts cannot be created here.
3. **Your details:** username, email and **phone number** (رقم الهاتف). Only administrators see your number; if you win an auction, its seller sees it too, so they can arrange the sale with you.
4. **Password**, typed twice.
   - The bar under the field shows how strong the password is.
   - The eye button shows or hides what you typed.
5. Click **Create account** (إنشاء حساب). You are logged in straight away.

Each step is checked before **Next** (التالي) works, and **Previous** (السابق) keeps what you typed. If something is wrong, the field turns red with a short explanation.

### Logging in

Use your username and password. After logging in:
- buyers go to the **auctions list**;
- sellers and administrators go to their **dashboard**.

### Forgotten password

1. On the login screen, click **Forgot your password?** (نسيت كلمة المرور؟).
2. Enter your email address.
3. Open the link in the email and choose a new password. During development, the email appears in the server terminal instead of being sent.

### Profile

Open **Profile**: the last tab on phones, or the bottom of the sidebar on desktop.
- The top card shows your initials, username, role and the date you joined.
- You can change your first and last name, email, phone number and preferred currency. Buyers and sellers must keep a phone number.
- On phones, Profile also has the **Settings** and **Change password** rows.

### Settings (الإعدادات)

| Group | Row | What it does |
| --- | --- | --- |
| Account (الحساب) | Edit profile | Opens Profile |
| | Change password | Current password, then the new one twice |
| Preferences (التفضيلات) | Language | العربية or English. The whole site switches immediately |
| | Preferred currency | US dollar or Iraqi dinar. Every price you see and type uses it |
| Notifications (الإشعارات) | Notifications | Opens your notifications |
| | Mark all as read | Clears the unread badge |
| — | **Log out** (تسجيل الخروج) | Asks "Are you sure you want to log out?" (هل أنت متأكد أنك تريد تسجيل الخروج؟), then returns you to the login screen |

**Log out** is only in Settings.

**About currencies:** the administrator sets the dinar rate. Amounts are stored in dollars, so a rate change only changes how prices are shown, not their value.

---

## 3. Browsing auctions (everyone)

**Auctions** (المزادات) lists live auctions first, the ones ending soonest at the top, followed by upcoming ones.

- **Search** by words in the title or description.
- **Filters** (التصفية):
  - On phones, tap the filter button beside the search bar to open the filter sheet.
  - On desktop, the filter panel sits beside the auctions.
  - Choose a **category** (each has an icon) and a **minimum and maximum price** in your currency.
  - The price filter uses the current highest bid, or the starting price if there are no bids.
- **Active filters** appear as small pills above the results. Tap a pill's **×** to remove it.
- **Cards** show the photo, **Live** (مباشر) or **Upcoming** (قريباً), the current price, a countdown (orange in the last hour) and the number of bids.
- **Heart:** logged-in users can tap the heart on a card to add it to their watchlist.

### The auction page

- **Photos:** swipe the photo (or use the dots); on desktop, click a thumbnail.
- **Price card:** the current highest bid (or the starting price), the number of bids, and a countdown to the closing time.
  - On desktop the card stays in view while you scroll.
  - An upcoming auction shows **Starts in …** (يبدأ بعد) instead, and no bid button.
- **Details:** minimum increment, opening and closing times in Baghdad time, and the category. The starting price is listed here once bids exist.
- **Bid history:** the newest highest bid comes first. Other bidders appear as `a***e`, and your own bids as **You** (أنت).
- **Live updates:** the price, history and countdown refresh every 5 seconds without reloading.

---

## 4. Buyers

### Placing a bid

1. Open a **live** auction and log in if asked.
2. **Open the bid form:**
   - On phones, tap **Place bid** (قدّم مزايدة) in the bar at the bottom of the screen; a sheet opens.
   - On desktop, use the bid card.
3. The amount starts at the lowest bid allowed: the current highest bid (or the starting price) **plus the minimum increment**. Use **+** and **−** to change it by one increment, or type an amount.
4. Click **Place bid**. The page updates in place: the new price, your bid at the top of the history, and **You are the highest bidder** (أنت صاحب أعلى مزايدة).

**Bid rules**

| Situation | Result |
| --- | --- |
| Bid ≥ current highest bid + increment | Accepted: "You are now the highest bidder" |
| Bid lower than that | Refused, with the exact minimum shown |
| Auction not started, already ended, closed or removed | No bid button; refused if attempted |
| Your own listing (sellers) | No bid button; refused if attempted |

Example: starting price $100, increment $5. A bid of $100 or $103 is refused and $105 is accepted. After someone bids $110, a bid of $108 is refused.

If someone outbids you, you get a notification, and your bid shows **You were outbid** (تم تجاوزك) with a **Bid again** (زايد مرة أخرى) button.

### Watchlist

- Tap the **heart** on a card, or **Watch** (متابعة) on the auction page. A message confirms it.
- Watched auctions appear in the **Watchlist** tab with their current price and countdown.
- Tap the heart again to stop following one.

### Reporting a listing

1. On the auction page, tap **Report** (إبلاغ) in the seller card.
2. Describe the problem and tap **Send report** (إرسال البلاغ). The administrators are notified.

### Your dashboard

The dashboard starts with a greeting and a blue summary card (auctions you are bidding on, wins, watched items). The **Overview** below it lists the other sections; tap one to open it, and **← Overview** to come back:

- **Overview** (نظرة عامة): four statistics and a row of auctions **ending soon**.
- **My bids** (مزايداتي): every bid you placed. Each one is marked **Highest bid** (green), **You were outbid** (red, with **Bid again**), **Ended**, **Won** or **Lost**.
- **Won** (فوز): auctions you won, with the final price.
- **Watchlist** (قائمة المتابعة).
- **Notifications** (الإشعارات):
  - Unread ones have a blue dot, and times read **Just now** (الآن), "5 minutes ago" and so on.
  - Use **Mark all as read** (تعليم الكل كمقروء) to clear them.

The open section is kept in the page address, so links such as the tab bar's **My bids** or the sidebar open it directly.

### Results

**Results** (النتائج) lists the ended auctions you bid on: your highest bid, the winner, the final price, the date, and **Won** or **Lost**.

---

## 5. Sellers

Sellers can also bid on **other** sellers' items, exactly like buyers.

### Creating a listing (4 steps)

Tap **+** in the tab bar, or **Create listing** (إنشاء إعلان) in the sidebar.

1. **Item details:** title, description and category.
2. **Photos:**
   - Drag photos onto the box, or tap **Add photos** (إضافة صور).
   - Up to 8 images, 5 MB each, images only, at least one.
   - The first photo carries the **Cover** (الغلاف) label. Drag a photo to change the order; tap **×** to remove one.
3. **Price and schedule:**
   - **Starting price** and **minimum bid increment**, in your currency.
   - **Opening** and **closing** date and time, in Baghdad time. Pick the date, then the hour, minute and ص/م (AM/PM).
   - The closing time must be after the opening time and in the future.
4. **Review:** a summary of everything. **Edit** (تعديل) beside any line takes you back to that step.

Then tap **Publish listing** (نشر الإعلان).
- If the opening time has already passed, the auction is **Live** immediately.
- Otherwise it is **Upcoming** until the opening time.

Each step is checked before you can continue, and pressing Enter moves to the next step.

### Editing a listing

On your listing's page, tap **Edit listing** (تعديل الإعلان). The same four steps open, already filled in.
- **Photos:** tap **×** on an existing photo to remove it (tap again to keep it), or add new ones. At least one must remain.
- **Locked after the first bid:** price, increment and times can no longer change, so that accepted bids stay valid.
- **Ended auctions** cannot be edited.

### Seller dashboard

- **Summary card:** total sales, items sold and active listings.
- **Overview:** four statistics, including the auctions you are bidding on.
- **My listings** (إعلاناتي):
  - On phones, cards; on desktop, a table.
  - Columns: status, name, bidders, bids, start price, last bid, start date and end date.
  - On desktop, an edit button for live listings. On phones, tap a card to open the listing, then **Edit listing**.
- **Notifications:** a message for every new bid, and when an item is sold or ends with no bids.

### When your auction ends

The system picks the highest bid within about a minute of the closing time. You are notified, and your listing shows **Your item has been sold** with the winner's username, the final price and the winner's **phone number** under **Contact the winner** (تواصل مع الفائز). Tap the number to call. **Results → Your sales** also lists the winner's phone. If nobody bid, it ends with **No winner**.

**Results** has two tabs: **Auctions you bid on** and **Your sales** (مبيعاتك).

---

## 6. Administrators

Administrators cannot bid. Everything below is on the **Dashboard**: open each section from the sidebar, the tab bar or the list on the Overview.

- **Overview** (نظرة عامة):
  - **Statistics:** a summary card plus six statistics: total users, buyers, sellers, disabled accounts, live auctions and open reports.
  - **Chart:** new users per month.
  - **Warning:** appears if auctions have passed their closing time without being closed. That means the scheduled `close_auctions` task isn't running (see `docs/scheduling.md`).
- **Users** (المستخدمون):
  - **Search** by name, username or email. Results update as you type.
  - **Filters:** role (all / buyer / seller / administrator), status (all / active / disabled), and sort (newest, oldest, name, most bids, most listings).
  - **Quick switch:** **All / Buyers / Sellers** above the list, each with its count.
  - **Results:** 20 per page. Desktop shows numbered pages; phones have **Load more** (تحميل المزيد).
  - **Each user:** initials, username, email, **phone number**, role, status, join date, and number of bids and listings. The search also finds users by phone number.
  - **⋮** opens the details. The person icon **disables** (تعطيل) or **enables** (تفعيل) the account after a confirmation; a disabled user can't log in.
  - Administrator accounts are managed in Django admin.
  - If nothing matches, **Clear filters** (مسح عوامل التصفية) resets the search.
- **Listings** (الإعلانات):
  - Search by title or seller, and filter by category and status (live, upcoming, ended, removed).
  - **Remove** (the bin icon) hides an inappropriate or fraudulent listing from everyone and stops bidding; it will not get a winner. You're asked to confirm first.
  - **Remove listing** is also on each auction page.
- **Reports** (البلاغات): each report shows the listing, the reason and the time, with **Open listing** and **Remove listing**.
- **Exchange rate** (سعر الصرف): the current rate and who changed it last. Enter how many Iraqi dinars equal 1 US dollar and tap **Update rate**.
- **Results page** (`/results/`): for administrators it lists all ended auctions with seller, winner and final price. There is no menu link to it in the administrator layout; open it by its address.
- **Django admin:** **Django admin** in the sidebar (desktop) or in **Profile** (phones) opens the full built-in admin, with search and filters for every table. Use it to add categories and to manage administrator accounts.

---

## 7. Quick reference: auction states

| State | Meaning |
| --- | --- |
| **Upcoming** (قريباً) | Published; bidding opens at the opening time |
| **Live** (مباشر) | Accepting bids |
| **Ended — result pending** | Closing time passed; the winner is being recorded (within about a minute) |
| **Closed** (مغلق) | Ended with a winner and final price |
| **No winner** (بلا فائز) | Ended without any bids |
| **Removed** (محذوف) | Removed by an administrator; hidden from the site |

## 8. Demo accounts (presentation)

After `python manage.py seed_demo`, these accounts exist. They all share the password the command prints, or the one you chose with `--password`.

| Username | Role | Currency |
| --- | --- | --- |
| `demo_admin` | Administrator | USD |
| `demo_seller1` | Seller | IQD |
| `demo_seller2` | Seller | USD |
| `demo_buyer1` | Buyer | USD |
| `demo_buyer2` | Buyer | IQD |
| `demo_buyer3` | Buyer | USD |

"Vintage Arabic coffee set" ends about 12 minutes after seeding, so you can show the countdown, bidding closing, and the winner appearing during the presentation. Remove the demo data afterwards with `python manage.py seed_demo --remove`.
