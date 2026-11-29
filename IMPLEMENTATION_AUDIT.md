# MessMind – Implementation Audit

A complete record of what was changed, why, and how it was verified.
Rounds 1 and 2 are the earlier work; round 3 is the "10/10" upgrade.

---

## Round 1 – Fixes and setup (12 items)

| # | Change |
|---|---|
| 1–2 | Added the missing `POST /customers/add` route (the customers page crashed when an outlet was selected) |
| 3–7 | Customer name, outlet, type, email and phone validation for add and edit |
| 8–10 | `requirements.txt`, `.env.example`, rewritten README |
| 11 | This audit file |
| 12 | Removed obsolete `meal_types.html` and `edit_meal_type.html` (outlet-wise meal types are used) |

## Round 2 – The 20 remaining features

All 25 listed features are implemented (see README §3). In round 3 their calculations were moved into MySQL stored procedures.

## Round 3 – SQL-centred, secure, tested, documented

### 3.1 Database layer (all new logic is SQL)

| File | Contents |
|---|---|
| `1. Database/05_smart_features.sql` | +6 tables: AppUser (CHECK on roles), LoginAttempt, AuditLog (JSON), SentimentKeyword, FeedbackTheme, ThemeKeyword with seed data and a default admin |
| `1. Database/06_security_roles.sql` | DCL: roles `messmind_admin / manager / staff / readonly`, accounts `messmind_app`, `messmind_report` |
| `4. Functions/02_analytics_functions.sql` | 10 functions: `fn_pct`, `fn_clamp`, `fn_grade`, `fn_waste_score`, `fn_attendance_credit`, `fn_text_sentiment` (loop + regex + negation), `fn_feedback_sentiment`, `fn_sentiment_label`, `fn_supplier_score`, `fn_forecast_confidence` |
| `6. Views/02_analytics_views.sql` | 15 views (order facts, item sales, ingredient usage, session summary, latest prices, menu cost, supplier performance, customer visits, feedback analysis and themes, attendance detail, purchase lines, stock status, daily sales, audit log) |
| `3. Procedures/02_analytics_procedures.sql` | 24 procedures: every Smart Insight, builder procedures with temporary tables, forecast back-test and model comparison |
| `3. Procedures/03_demo_data.sql` | `sp_generate_demo_data(days)`: realistic history generated in SQL with cursors and loops, respecting the stock triggers |
| `3. Procedures/04_operations_procedures.sql` | Notifications, checklist auto-tasks and toggle, validated + rate-limited QR feedback, login lockout (`fn_login_locked`), customer portal |
| `5. Triggers/02_audit_triggers.sql` | 45 audit triggers on 15 tables (JSON old/new rows, `@app_user`, `FOLLOWS`, unchanged updates skipped, password hashes excluded) |
| `5. Triggers/03_scheduled_events.sql` | 3 events: notifications every 10 minutes, login-attempt and notification cleanup |
| `7. Tests/02_smart_feature_tests.sql` | `sp_run_messmind_tests`: 47 assertions run inside a rolled-back transaction |
| `3. Procedures/01_stored_procedures.sql` | **Changed:** added `DROP PROCEDURE IF EXISTS` lines so the script can be re-run (needed for upgrades) |

### 3.2 Security
- Login with PBKDF2-SHA256 hashes, forced password change at first login, account lockout after 5 failures.
- Roles: Admin, Manager, Staff, Customer, enforced before every request (`core.security_guard`). The sidebar only shows permitted pages.
- CSRF token on every POST (forms and fetch requests).
- Secret key, debug mode and secure cookies from `.env`. HttpOnly / SameSite cookies, security headers.
- Database errors are never shown to users; trigger and constraint messages appear as friendly popups.
- User management, password reset and sign-in history (Admin). Audit log viewer with filters and pagination.

### 3.3 Code structure
- `app.py` (4,900 lines) split into `core.py` and `routes/` modules. Function bodies were moved unchanged and endpoint names are identical, so no links changed.
- One shared layout `templates/base.html`. All 30 existing pages were converted to it (content unchanged).
- Bootstrap, Chart.js and the QR library bundled in `static/vendor`, so the app works without internet.
- Server-side search and pagination on Orders, Customers and Feedback.
- Removed clutter: `app_backup.py`, `Save.sql`, `7workbench.sql`, `1. Database/Basic.sql`, `1. Database/.vscode`, `*.mwb.bak`.

### 3.4 New features
- Export Center: 15 reports as Excel, CSV and PDF, generated from views and procedures.
- Customer self-service portal (`/portal/login`): orders, meals, feedback, reviews of own orders.
- Forecast model comparison computed in SQL (simple average vs weighted vs weighted × weekday).
- One-command setup `setup_database.py` (fresh, `--upgrade`, `--reset`, `--into-existing`, `--demo`, `--tests`, `--roles`).
- Updated ER diagram generated from the live database (`8. Diagrams/MessMind_ER_Diagram_v2.png`) and 20 screenshots.
- Documentation: `docs/VIVA_GUIDE.md`, `docs/DEPLOYMENT.md`, `docs/DEMO_SCRIPT.md`.

### 3.5 Bugs found in the original code and fixed

| Bug | Effect | Fix |
|---|---|---|
| `add_order` ran SELECT queries and then `start_transaction()` | **Creating an order always failed** with "Transaction already in progress" | Close the implicit read transaction before starting the order transaction |
| `staff.html` contained the page twice (one copy truncated mid-script) | Unpredictable rendering of the Staff page | Kept the complete, newer copy |
| Add/Edit Menu Item had no server validation | Blank name or negative price → error page from the CHECK constraint | Validation added |
| Add/Edit Meal Session had no server validation | Blank outlet → error page; meal type/menu of another outlet accepted | Validation added (ownership, date, time order, status) |
| `StaffAttendance` was used but no SQL script created it | Dashboard failed on a fresh install | Created in `05_smart_features.sql` (only if missing) |
| Raw database errors returned to users in 21 places | Leaked database details | `safe_error()` |

## Verification (round 3)

| Check | Result |
|---|---|
| Real **MySQL 8.0.46** with default strict SQL mode (`ONLY_FULL_GROUP_BY`) | All scripts load |
| Fresh install: `setup_database.py --reset --demo --tests` | 17 scripts, ~9,000 orders generated, 47/47 SQL tests pass, ~50 s |
| Upgrade of a database built from the original ZIP scripts (with user data) | Data kept, re-runnable, 47/47 SQL tests pass, app works |
| `pytest` | **101 passed**, 75% code coverage |
| Every page as Admin (86 URLs incl. filters) | All 200 |
| Role matrix (Admin / Manager / Staff / Customer) | As designed (see tests/test_security.py) |
| CSRF, lockout, forced password change, rate limit, portal ownership checks | Pass |
| Full create → edit → delete cycle for every record type | Pass |
| Headless Chrome on 20 key pages | No JavaScript errors, no failed requests |

## Known limitations
- Managers see all outlets; outlet-level data restriction is not implemented.
- `Purchase` has no delivery date, so supplier timeliness is estimated from orders pending more than 7 days.
- Sentiment is keyword-based (no external AI service).
- MySQL roles in `06_security_roles.sql` are optional; the app account needs DDL rights for `setup_database.py`.
- Deployment and the demo video need your own hosting account and recording (see `docs/`).
