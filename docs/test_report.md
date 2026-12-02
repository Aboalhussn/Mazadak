# Test Report: Online Auction Platform (Mazad)

Phase 7 deliverable (PROJECT_PLAN.md §13).

| | |
| --- | --- |
| Date | 2026-10-31 |
| Code | Django 5.2.18 · Python 3.13.0 · Windows 11 |
| Automated tests | `auctions/tests.py`: **179 tests** in 39 test classes (143 in Phase 7, 5 added in Phase 8, 4 in Phase 9, 27 for the interface redesign — §12) |
| Run on SQLite | `python manage.py test` → **177 passed, 0 failed, 2 skipped** (the PostgreSQL-only concurrency tests) |
| Run on PostgreSQL 18 | `python manage.py test` → **143 passed, 0 failed, 0 skipped** (§6) |
| How to run | `venv\Scripts\python.exe manage.py test auctions` |

Every row below is an automated test unless marked *manual*. **Actual result** is what the test observed, and **Result** is Pass, Fail or Not run.

---

## 1. Summary by category

| Category (§13) | Tests | Passed | Failed | Not run |
| --- | --- | --- | --- | --- |
| Functional (incl. demo data, added in Phase 9) | 57 | 57 | 0 | 0 |
| Validation | 21 | 21 | 0 | 0 |
| Authorization | 39 | 39 | 0 | 0 |
| Boundary | 6 | 6 | 0 | 0 |
| Concurrency | 2 | 2 (PostgreSQL) | 0 | 0 (skipped on SQLite by design) |
| Security (incl. deployment settings and error pages, added in Phase 8) | 15 | 15 | 0 | 0 |
| Database | 12 | 12 | 0 | 0 |
| **Automated total** | **152** | 150 on SQLite (the 2 concurrency tests are skipped there) · 143 of 143 on PostgreSQL (Phase 7 run, before the 9 tests added in Phases 8–9) | **0** | 2 skipped on SQLite |
| Usability (manual checklist) | 10 | 10 | 0 | 0 |
| Performance (load test) | 4 load levels | 4 | 0 | 0 |

---

## 2. Functional

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| F1 | `EndToEndTests.test_full_auction_flow`: seller and buyer register, seller logs in and lists an item with a photo, buyer logs in and bids $105, auction ends, `close_auctions` runs | Each step succeeds; buyer sees "You won this auction" and "Won" on Results | As expected | Pass |
| F2 | `RegistrationTests.test_register_as_buyer_logs_in` | Account with role buyer is created and logged in; redirected home | As expected | Pass |
| F3 | `RegistrationTests.test_register_as_seller` | Account with role seller is created | As expected | Pass |
| F4 | `LoginLogoutTests.test_login_and_logout` | Login redirects home; logout by GET → 405; logout by POST ends the session | As expected | Pass |
| F5 | `PasswordResetTests.test_full_reset_flow` | Reset email sent; link opens the form; new password works | As expected | Pass |
| F6 | `PasswordResetTests.test_unknown_email_sends_nothing` | No email sent for an unknown address | As expected | Pass |
| F7 | `ProfileTests.test_edit_profile` | Name, email and preferred currency are saved | As expected | Pass |
| F8 | `CreateListingTests.test_seller_publishes_listing_with_photos` | Item saved with 2 photos under `auction_items/`, status active, shown on home and detail pages | As expected | Pass |
| F9 | `CreateListingTests.test_future_start_is_scheduled` | Future opening time → status `scheduled` | As expected | Pass |
| F10 | `CreateListingTests.test_iqd_seller_prices_stored_in_usd` | 131,000 IQD at 1,310 → stored as $100.00 (and 6,550 IQD → $5.00) | As expected | Pass |
| F11 | `EditListingTests.test_owner_edits_listing` | Owner changes the title; photos kept | As expected | Pass |
| F12 | `EditListingTests.test_remove_photo_but_keep_at_least_one` | Removing the last photo is refused; replacing it works | As expected | Pass |
| F13 | `HomeSearchTests.test_text_search_title_and_description` | Search matches title and description | As expected | Pass |
| F14 | `HomeSearchTests.test_category_filter` | Only items of the chosen category | As expected | Pass |
| F15 | `HomeSearchTests.test_price_filter_uses_current_price` | Price filter uses highest bid (or starting price) | As expected | Pass |
| F16 | `HomeSearchTests.test_price_filter_in_iqd` | IQD user's price filter converted to USD correctly | As expected | Pass |
| F17 | `HomeSearchTests.test_removed_and_ended_items_hidden` | Removed, ended and closed items not listed | As expected | Pass |
| F18 | `HomeSearchTests.test_scheduled_items_listed` | Upcoming items listed | As expected | Pass |
| F19 | `ItemDetailTests.test_shows_highest_bid_status_and_time` | Page shows $120.00, "Current highest bid", "Live", "Time left" | As expected | Pass |
| F20 | `ItemDetailTests.test_ended_but_not_closed_shows_pending` | "Result pending" shown before closure runs | As expected | Pass |
| F21 | `ItemDetailTests.test_edit_button_only_for_owner` | Edit link only for the owner | As expected | Pass |
| F22 | `BidValidationTests.test_accepted_bid_shown_as_highest` | New highest bid, "You are the highest bidder", next minimum $110 | As expected | Pass |
| F23 | `BidValidationTests.test_scheduled_item_becomes_active_on_first_bid_after_start` | Status becomes `active` | As expected | Pass |
| F24 | `AuctionStatusEndpointTests.test_json_fields` | JSON has highest bid, bid count, status, minimum, times; other bidders masked | As expected | Pass |
| F25 | `AuctionStatusEndpointTests.test_own_bid_marked_you` | Own bid labelled "You"; `you_are_highest` true | As expected | Pass |
| F26 | `AuctionStatusEndpointTests.test_no_bids_shows_starting_price` | `highest_bid` null, display shows $100.00 | As expected | Pass |
| F27 | `BidNotificationTests.test_seller_and_outbid_bidder_notified` | Seller gets "new bid"; previous bidder gets "outbid" | As expected | Pass |
| F28 | `BidNotificationTests.test_raising_own_bid_does_not_notify_yourself` | No "outbid" for raising your own bid | As expected | Pass |
| F29 | `BidNotificationTests.test_rejected_bid_creates_no_notification` | No notification for a rejected bid | As expected | Pass |
| F30 | `BiddingHistoryTests.test_dashboard_lists_bids_with_highest_status` | Every bid listed newest first, marked highest / outbid | As expected | Pass |
| F31 | `ResultDisplayTests.test_winner_sees_congratulations` | Winner sees congratulations, $140.00, "Winning bid" | As expected | Pass |
| F32 | `ResultDisplayTests.test_seller_sees_sold_and_winner_name` | Seller sees "sold" and the winner's username | As expected | Pass |
| F33 | `ResultDisplayTests.test_others_see_masked_winner` | Others see `b***2`; no bid form | As expected | Pass |
| F34 | `ResultDisplayTests.test_no_winner_message` | "ended without any bids" shown | As expected | Pass |
| F35 | `ResultDisplayTests.test_pending_before_command_runs` | "result will appear here" shown | As expected | Pass |
| F36 | `ResultDisplayTests.test_status_endpoint_reports_closed` | JSON status `closed`, `is_open` false | As expected | Pass |
| F37 | `ResultDisplayTests.test_results_page_for_buyers` | Winner sees "Won", loser sees "Lost" with own highest bid | As expected | Pass |
| F38 | `ResultDisplayTests.test_results_page_for_seller_and_admin` | Seller sees "Your sales"; admin sees all ended auctions | As expected | Pass |
| F39 | `ResultDisplayTests.test_dashboard_shows_won_and_lost` | Dashboard shows Won / Lost | As expected | Pass |
| F40 | `DashboardRoleTests.test_buyer_sections` | Buyer sections only | As expected | Pass |
| F41 | `DashboardRoleTests.test_seller_sections_and_listing_table` | Listing row: 3 bids, 2 bidders, last bid $120; 1 current listing | As expected | Pass |
| F42 | `DashboardRoleTests.test_seller_total_sales` | Total sales $300.00, 2 items sold | As expected | Pass |
| F43 | `DashboardRoleTests.test_admin_sections_and_stats` | Admin sections, correct statistics, 6-month user-growth chart | As expected | Pass |
| F44 | `DashboardRoleTests.test_admin_sees_overdue_closure_warning` | Warning when an auction is past its end but not closed | As expected | Pass |
| F45 | `NotificationTests.test_notifications_listed_with_unread_count` | Unread count 1, outbid message shown | As expected | Pass |
| F46 | `NotificationTests.test_text_follows_language` | Same notification shown in English or Arabic | As expected | Pass |
| F47 | `WatchlistTests.test_toggle_watch` | Watch adds to dashboard watchlist; second click removes | As expected | Pass |
| F48 | `ReportListingTests.test_report_notifies_every_active_admin` | One report per active admin, with reason; visible in admin monitoring | As expected | Pass |
| F49 | `ReportListingTests.test_item_page_controls` | Buyer sees Watch/Report, seller does not; admin sees Remove | As expected | Pass |
| F50 | `LanguageTests.test_default_is_english_left_to_right` | `dir="ltr"`, LTR Bootstrap | As expected | Pass |
| F51 | `LanguageTests.test_switch_to_arabic_right_to_left` | `dir="rtl"`, RTL Bootstrap, Arabic text | As expected | Pass |
| F52 | `MoneyTests.test_format` / `test_tag_uses_viewer_currency` (2 tests) | `$1,250.50`; `1,637,500 IQD` / `د.ع`; tag uses viewer's currency | As expected | Pass |
| F53 | `SeedDemoTests.test_creates_accounts_listings_and_every_state` (Phase 9) | 6 accounts with the chosen password, 8 listings with 2 photos each, every auction state, closed item won by demo_buyer2 at $90, a report and 2 watchlist entries | As expected | Pass |
| F54 | `SeedDemoTests.test_demo_bids_follow_the_increment_rule` (Phase 9) | Every demo bid ≥ previous + increment, none in the future | As expected | Pass |
| F55 | `SeedDemoTests.test_random_password_is_printed_once` (Phase 9) | Generated password printed and valid | As expected | Pass |
| F56 | `SeedDemoTests.test_refuses_to_duplicate_then_reset_and_remove_only_demo_data` (Phase 9) | Second run refused; `--reset` recreates; `--remove` deletes only demo_ data (real seller and listing kept) | As expected | Pass |

## 3. Validation

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| V1 | `BidValidationTests.test_brief_worked_example`: start $100, increment $5 | $100 reject · $103 reject · $105 accept · $110 accept · $108 reject | Accepted bids exactly [$105, $110] | Pass |
| V2 | `BidValidationTests.test_rejection_message_states_minimum` | Message names the minimum ($105.00) | As expected | Pass |
| V3 | `BidValidationTests.test_invalid_amounts_rejected` | `abc`, `-10`, `0`, empty → no bid | As expected | Pass |
| V4 | `BidValidationTests.test_iqd_bidder_shown_minimum_always_passes` | Shown minimum 137,550 IQD is accepted; same again rejected | As expected | Pass |
| V5 | `CreateListingTests.test_zero_starting_price_rejected` | Error on starting price | As expected | Pass |
| V6 | `CreateListingTests.test_negative_increment_rejected` | Error on increment | As expected | Pass |
| V7 | `CreateListingTests.test_end_before_start_rejected` | Error on closing time | As expected | Pass |
| V8 | `CreateListingTests.test_end_in_past_rejected` | Error on closing time | As expected | Pass |
| V9 | `CreateListingTests.test_photo_required` | Error: at least one photo | As expected | Pass |
| V10 | `CreateListingTests.test_non_image_file_rejected` | Fake image rejected by Pillow | As expected | Pass |
| V11 | `CreateListingTests.test_iqd_amount_too_small_for_a_cent_rejected` | 1 IQD increment (< $0.01) rejected | As expected | Pass |
| V12 | `EditListingTests.test_prices_and_times_locked_after_first_bid` | Title changes; prices and times stay exactly as stored | As expected | Pass |
| V13 | `RegistrationTests.test_duplicate_email_rejected_case_insensitive` | `EXISTING@…` rejected | As expected | Pass |
| V14 | `ProfileTests.test_cannot_take_another_users_email` | Error on email | As expected | Pass |
| V15 | `HomeSearchTests.test_min_above_max_shows_error` | Error: min > max | As expected | Pass |
| V16 | `AdminActionTests.test_invalid_exchange_rate_rejected` | 0, −5, `abc` rejected; rate unchanged | As expected | Pass |
| V17 | `ReportListingTests.test_empty_reason_rejected` | No report saved | As expected | Pass |
| V18 | `LoginLogoutTests.test_wrong_password_rejected` | Not logged in | As expected | Pass |
| V19 | `MoneyTests.test_conversion_rounding` | IQD↔USD rounding; rounded-up minimum always ≥ USD minimum (100 cases) | As expected | Pass |
| V20 | `ModelConstraintTests.test_non_positive_prices_rejected` | Database `CheckConstraint` blocks price 0 and increment −1 | As expected | Pass |
| V21 | `ModelConstraintTests.test_end_not_after_start_rejected` | Database `CheckConstraint` blocks end = start | As expected | Pass |

## 4. Authorization

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| A1 | `EditListingTests.test_other_seller_gets_403` | Another seller's GET and POST → 403; title unchanged | As expected | Pass |
| A2 | `EditListingTests.test_buyer_gets_403` | 403 | As expected | Pass |
| A3 | `EditListingTests.test_ended_auction_cannot_be_edited` | Redirect to item with message | As expected | Pass |
| A4 | `BidAuthorizationTests.test_seller_cannot_bid_on_own_item` | No bid; "own item" message | As expected | Pass |
| A5 | `BidAuthorizationTests.test_seller_can_bid_on_another_sellers_item` | Bid accepted (owner decision 3) | As expected | Pass |
| A6 | `BidAuthorizationTests.test_admin_cannot_bid` | 403 | As expected | Pass |
| A7 | `BidAuthorizationTests.test_guest_cannot_bid` | Redirect to login; no bid | As expected | Pass |
| A8 | `BidAuthorizationTests.test_get_not_allowed` | 405 | As expected | Pass |
| A9 | `BidAuthorizationTests.test_item_page_bid_controls_by_role` | Guest: login link; buyer: form; owner and admin: notes | As expected | Pass |
| A10 | `CreateListingTests.test_buyer_cannot_create` | 403 | As expected | Pass |
| A11 | `CreateListingTests.test_guest_redirected_to_login` | Redirect to login | As expected | Pass |
| A12 | `RoleCheckTests.test_guest_redirected_to_login` | All role decorators redirect guests | As expected | Pass |
| A13 | `RoleCheckTests.test_seller_required` | Seller allowed; buyer and admin 403 | As expected | Pass |
| A14 | `RoleCheckTests.test_admin_required` | Admin allowed; others 403 | As expected | Pass |
| A15 | `RoleCheckTests.test_bidder_required_allows_buyers_and_sellers_only` | Admin 403 | As expected | Pass |
| A16 | `RoleCheckTests.test_django_admin_refuses_non_admins` | Seller sent to admin login; admin gets 200 | As expected | Pass |
| A17 | `UserRoleTests.test_admin_role_gets_django_admin_access` | `is_staff` and `is_superuser` set | As expected | Pass |
| A18 | `UserRoleTests.test_other_roles_have_no_staff_access` | Flags cleared for non-admin roles | As expected | Pass |
| A19 | `UserRoleTests.test_createsuperuser_gets_admin_role` | Role `admin` | As expected | Pass |
| A20 | `RegistrationTests.test_cannot_register_as_admin` | Form error; no account | As expected | Pass |
| A21 | `AdminActionTests.test_non_admins_cannot_use_admin_actions` | Buyer and seller 403, guest → login, nothing changes | As expected | Pass |
| A22 | `AdminActionTests.test_admin_actions_require_post` | GET → 405 | As expected | Pass |
| A23 | `AdminActionTests.test_admin_accounts_cannot_be_toggled` | Other admin stays active | As expected | Pass |
| A24 | `AdminActionTests.test_admin_deactivates_and_reactivates_user` | `is_active` toggles | As expected | Pass |
| A25 | `AdminActionTests.test_remove_listing` | Status `removed`; hidden from home; detail 404 for public | As expected | Pass |
| A26 | `AdminActionTests.test_update_exchange_rate` | Rate 1500 saved with admin; IQD display 150,000; USD price unchanged | As expected | Pass |
| A27 | `ReportListingTests.test_seller_cannot_report_own_listing` / `test_guest_cannot_report` (2 tests) | 403 / redirect; nothing saved | As expected | Pass |
| A28 | `WatchlistTests.test_guest_cannot_watch` / `test_removed_item_cannot_be_watched` (2 tests) | Redirect / 404 | As expected | Pass |
| A30 | `ProfileTests.test_profile_requires_login`, `BiddingHistoryTests.test_dashboard_requires_login`, `ResultDisplayTests.test_results_requires_login` (3 tests) | Guests redirected to login with `next` | As expected | Pass |
| A29 | `LoginLogoutTests.test_deactivated_user_cannot_log_in`, `ItemDetailTests.test_removed_item_hidden_from_public`, `NotificationTests.test_mark_all_read_only_affects_own`, `NotificationTests.test_mark_read_requires_post_and_login`, `ResultDisplayTests.test_results_hides_auctions_user_did_not_bid_on`, `AuctionStatusEndpointTests.test_removed_item_404` (6 tests) | Deactivated login refused; removed item 404 except owner and admin; only own notifications marked; POST and login required; other users' auctions not in results; removed item JSON 404 | As expected | Pass |

## 5. Boundary

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| B1 | `BidBoundaryTests.test_bid_exactly_at_end_time_rejected` (clock set to `end_time`) | Rejected, "ended" | As expected | Pass |
| B2 | `BidBoundaryTests.test_bid_after_end_time_rejected_before_closure_runs` | Rejected; status still active (command not run) | As expected | Pass |
| B3 | `BidBoundaryTests.test_bid_one_second_before_end_accepted` | Accepted | As expected | Pass |
| B4 | `BidBoundaryTests.test_bid_before_start_time_rejected` | Rejected, "not started" | As expected | Pass |
| B5 | `BidBoundaryTests.test_bid_exactly_at_start_time_accepted` | Accepted | As expected | Pass |
| B6 | `BidBoundaryTests.test_closed_and_removed_items_reject_bids` | Closed, no-winner, removed → rejected | As expected | Pass |

## 6. Concurrency (PostgreSQL)

`ConcurrentBiddingTests` is a `TransactionTestCase`. Every bid comes from its own user, client, thread and database connection, and a barrier releases all the threads at the same moment. On SQLite the class is skipped on purpose: SQLite locks the whole database, so it cannot prove that row locking works (PROJECT_PLAN.md §8.3). It runs whenever `DJANGO_DB_NAME` points the project at PostgreSQL.

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| C1 | `test_same_amount_at_once_only_one_accepted`: 12 users bid $105 at once | Exactly one $105 bid saved | Exactly one $105 bid saved; the other 11 were rejected with "too low" | Pass |
| C2 | `test_mixed_amounts_keep_the_increment_rule`: 15 users bid $105…$175 at once, shuffled | Every saved bid ≥ previous saved bid + $5; no duplicates | Every saved bid respected the rule | Pass |

**Environment:** PostgreSQL 18.

- **Test server:** a separate test-only server started from the installed PostgreSQL 18 programs. Its data folder is `C:\Users\asus\tools\pgtest`, on port 5433, reachable only from `127.0.0.1`. The owner's own PostgreSQL service on port 5432 was not used or changed.
- **Command:**
  ```
  set DJANGO_DB_NAME=postgres & set DJANGO_DB_USER=postgres & set DJANGO_DB_HOST=127.0.0.1 & set DJANGO_DB_PORT=5433
  venv\Scripts\python.exe manage.py test auctions
  ```

**Negative control (proves the test can detect a race):**
- **Without the lock:** `select_for_update()` was temporarily removed from `place_bid` and the two tests were rerun on PostgreSQL. C2 **failed**: `Decimal('140.00') not greater than or equal to Decimal('180.00')`. A $140 bid was saved after a $175 bid, because both read the same old highest bid.
- **Lock restored:** both tests **passed** again. `views.py` was checked to be byte-for-byte identical to the original.
- **C1 under the race:** C1 happened to pass in that run without the lock. Which bids collide depends on thread timing, so C2, with many different amounts, is the more sensitive test.

## 7. Security

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| S1 | `SecurityTests.test_protected_urls_redirect_guests_to_login` | 5 GET and 7 POST protected URLs → login | As expected | Pass |
| S2 | `SecurityTests.test_post_endpoints_reject_missing_csrf_token` | 9 POST endpoints → 403 without CSRF token; nothing changes | As expected | Pass |
| S3 | `RegistrationTests.test_register_without_csrf_token_rejected` | 403 | As expected | Pass |
| S4 | `BidAuthorizationTests.test_bid_without_csrf_token_rejected` | 403; no bid | As expected | Pass |
| S5 | `RegistrationTests.test_password_is_hashed` | Stored password ≠ plain text; `check_password` works | As expected | Pass |
| S6 | `SecurityTests.test_user_content_is_html_escaped` | `<script>` / `<img onerror>` in title and description shown as text | As expected | Pass |
| S7 | `SecurityTests.test_search_input_is_not_injected` | `' OR 1=1 --` returns no rows, no error | As expected | Pass |
| S8 | `SecurityTests.test_session_cookie_settings` | Session cookie is HttpOnly | As expected | Pass |
| S9 | `SecurityTests.test_clickjacking_protection_header` | `X-Frame-Options: DENY` | As expected | Pass |
| S10 | `AdminActionTests.test_remove_ignores_external_next` | `next=https://evil.example/` ignored | As expected | Pass |
| S11 | `DeploymentSettingsTests.test_debug_off_requires_secret_key` (Phase 8) | `DEBUG=false` without `DJANGO_SECRET_KEY` → startup refused with a clear message | As expected | Pass |
| S12 | `DeploymentSettingsTests.test_debug_off_with_https_passes_deploy_check` (Phase 8) | `check --deploy` with `DEBUG=false` + `DJANGO_HTTPS=true`: only the 2 opt-in HSTS warnings; none when they are enabled | As expected | Pass |
| S13 | `ErrorPageTests.test_404_page` (Phase 8) | Friendly "Page not found" page with link home | As expected | Pass |
| S14 | `ErrorPageTests.test_403_page` (Phase 8) | Friendly "Access denied" page | As expected | Pass |
| S15 | `ErrorPageTests.test_500_page_renders_without_request_context` (Phase 8) | 500 page renders with no request or database | As expected | Pass |

## 8. Database

| # | Test case | Expected result | Actual result | Result |
| --- | --- | --- | --- | --- |
| D1 | `BidHistoryStorageTests.test_bid_rows` | Accepted bids stored with item, bidder, amount, time; rejected bid not stored | As expected | Pass |
| D2 | `CloseAuctionsTests.test_closes_with_highest_bidder_as_winner` | Winner = $150 bidder, final price $150, status `closed`, won and sold notifications | As expected | Pass |
| D3 | `CloseAuctionsTests.test_no_bids_means_no_winner` | Status `no_winner`, no winner or price, seller notified | As expected | Pass |
| D4 | `CloseAuctionsTests.test_running_twice_changes_nothing_the_second_time` | Second run closes 0; no duplicate notifications | As expected | Pass |
| D5 | `CloseAuctionsTests.test_running_auctions_are_left_alone` | Not closed before `end_time` | As expected | Pass |
| D6 | `CloseAuctionsTests.test_removed_auctions_are_not_closed` | Stays `removed`, no winner | As expected | Pass |
| D7 | `CloseAuctionsTests.test_scheduled_items_start_when_due` | Due item → active; later item stays scheduled | As expected | Pass |
| D8 | `CloseAuctionsTests.test_scheduled_item_that_already_ended_is_closed` | Closed as `no_winner` | As expected | Pass |
| D9 | `CloseAuctionsTests.test_bids_after_closure_still_rejected` | Rejected | As expected | Pass |
| D10 | `ModelConstraintTests.test_valid_item_saved` | Saved with default status `scheduled` | As expected | Pass |
| D11 | `ModelConstraintTests.test_iqd_exchange_rate_seeded` | IQD rate row exists, > 0 | As expected | Pass |
| D12 | `ModelConstraintTests.test_category_name_follows_language` | Arabic / English category name | As expected | Pass |

## 9. Usability (manual checklist)

Done in the in-app browser on 2026-10-31 as a guest, a buyer, a seller and an admin. Phone width means 375×812 emulation; desktop means about 800 px or wider. "No sideways scroll" was measured as `scrollWidth == innerWidth`.

| # | Check | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| U1 | Navigation links change by role (guest / buyer / seller / admin) | Only allowed links shown | As expected | Pass |
| U2 | Phone menu (hamburger) opens and every link is reachable | Works | As expected | Pass |
| U3 | Home, item, dashboard, results, profile at 375 px (buyer) | No sideways scroll | 375 = 375 on all 6 pages | Pass |
| U4 | Create, edit, dashboard, results at 375 px (seller) | No sideways scroll | 375 = 375 on all pages | Pass |
| U5 | Dashboard, results, item at 375 px (admin) | No sideways scroll | 375 = 375 on all pages | Pass |
| U6 | Wide tables (listings, users) on phones | Scroll inside their own box | As expected | Pass |
| U7 | Arabic: layout right-to-left, all text translated | Works | As expected | Pass |
| U8 | Live countdown and bid list update without reload | Updates within 5 s | Competing $400 bid appeared within 5 s | Pass |
| U9 | Countdown reaching zero closes bidding; closure shows result | Works | Page reloaded with the winner after `close_auctions` | Pass |
| U10 | Error and success messages are clear (e.g. too-low bid) | Clear | "Your bid is too low. The minimum bid is $405.00." | Pass |

## 10. Performance (load test)

- **Tool:** `docs/load_test.py`, a standard-library Python script (threads plus `urllib`). Each simulated user requests the home page, an item page and the polling endpoint in turn, 20 requests per user.
- **Server:** Django development server (`runserver`, `DEBUG=True`, SQLite) on the same laptop, with 4 auctions, 3 bids and 4 users.
- **These are development-server numbers.** A production server (Gunicorn/uWSGI behind a web server, with PostgreSQL) would be faster. They show the app's behaviour under load, not its production capacity.

```
venv\Scripts\python.exe docs\load_test.py http://127.0.0.1:8000 --users 1 10 25 50 --requests 20 --paths / /auction/15/ /auction/15/status/
```

| Concurrent users | Requests | Errors | Throughput | Home: median / 95th pct | Item page: median / 95th pct | Polling JSON: median / 95th pct |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 20 | 0 | 37.8 req/s | 28 / 128 ms | 21 / 30 ms | 17 / 29 ms |
| 10 | 200 | 0 | 123.3 req/s | 104 / 134 ms | 76 / 101 ms | 57 / 76 ms |
| 25 | 500 | 0 | 121.3 req/s | 247 / 703 ms | 141 / 646 ms | 109 / 181 ms |
| 50 | 1,000 | 0 | 113.3 req/s | 380 / 1,371 ms | 236 / 838 ms | 205 / 1,222 ms |

**Findings**
- No errors at any level. Throughput levels off at about 120 requests/s, which is the limit of the single-process development server.
- The polling endpoint is the lightest page. Fifty viewers polling every 5 seconds produce about 10 requests/s, well under that limit.
- **Use `127.0.0.1`, not `localhost`.** The first run, against `http://localhost:8000`, gave a constant ~2,050 ms for every request, even with one user. On Windows, `localhost` tries IPv6 (`::1`) first, and the development server only listens on IPv4, so each request waits about 2 seconds before falling back.

## 11. Defects found and fixed during testing

| Phase | Defect | Fix |
| --- | --- | --- |
| 3 | Editing a listing with bids slightly changed the stored opening and closing times (the form drops seconds) | Locked fields are now copied exactly from the stored item |
| 5 | "You are the highest bidder" still showed next to the winner box after closure | The badge is shown only while the auction is live |
| 6 | Dashboard statistic cards wrapped unevenly; reported text displayed oddly inside Arabic text; table titles too narrow on phones | Fixed grid columns, `dir="auto"` on reports, a minimum width for the first column |

## 12. Interface redesign (phone app layout, desktop sidebar)

Added when the interface was rebuilt; 11 earlier tests were updated for the intended changes (new login/register/logout redirects, renamed labels such as "You were outbid" and "Ends in"). Full run: **179 tests, 177 passed, 0 failed, 2 skipped on SQLite**; the 2 concurrency tests were run separately on PostgreSQL 18 and passed.

| # | Test class (tests) | Checks | Result |
| --- | --- | --- | --- |
| R1 | `RoleRedirectTests` (2) | Visitors see the landing page; buyers land on the auctions list, sellers and admins on the dashboard; `auction_list` and `home` name the same page | Pass |
| R2 | `ShellTests` (5) | Logout only on Settings (with the confirmation text); bell with unread count; no "Graduation project" text; no category chip buttons on the list; navigation links per role | Pass |
| R3 | `SettingsTests` (4) | Settings needs login; currency saved by form post and by fetch, invalid currency rejected; password change keeps you logged in; no "log out to change your password" note | Pass |
| R4 | `JsonActionTests` (4) | Bid, watch, report, mark-read and admin actions answer fetch() with JSON (bid returns the new status; a low bid returns 400 with the minimum) | Pass |
| R5 | `AdminSearchTests` (5) | Staff-only endpoints; search by username, name and email; role, status and combined filters; quick-switch counts; sort by bids, listings, name; 20 per page; listing search by title, seller, category, status | Pass |
| R6 | `BugFixTests` (7) | Bug 1 isolated countdown units; bug 2 no bid controls on upcoming auctions, own listings or cards; bug 5 one-line dates in both languages; bug 8 "Just now"; bug 10 report sheet instead of `<details>`; bug 12 "Starting price" shown once; bug 4 / wizard markup | Pass |

**Manual checks** (in-app browser at 375, 768, 1024 and 1440px, Arabic and English, as buyer, seller and admin):
- **Pages:** no sideways scrolling at any width.
- **Wizards:** create listing went through all 4 steps with every validation failure and then published; edit removed and added photos; register as seller landed on the dashboard.
- **Bidding:** a bid from the phone bid sheet updated the page without reloading.
- **Settings:** currency and language changed from Settings; logout confirmation led to the login page with "تم تسجيل الخروج بنجاح".
- **Sidebar:** collapse and expand, remembered after a reload.
- **Admin search:** every filter combination, the confirmation before disabling a user, the toast.

