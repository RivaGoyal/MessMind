# MessMind
### Smart Food Service and Mess Management System

MessMind is a **database-centred** food service management system for hostel messes, hotels, restaurants and cafes. All business rules and analytics live in **MySQL 8**: tables with constraints, triggers, stored functions, views, stored procedures, scheduled events and role-based privileges. A Flask web application provides two interfaces: a **management console** for admins, managers and staff, and a **phone app** for customers.

![Dashboard](9.%20Screenshots/02_dashboard.png)

<p align="center">
  <img src="9.%20Screenshots/21_app_home.png" width="200" alt="Customer app home">
  <img src="9.%20Screenshots/22_app_menu.png" width="200" alt="Menu and ordering">
  <img src="9.%20Screenshots/24_app_payment.png" width="200" alt="Demo payment">
  <img src="9.%20Screenshots/25_app_payment_done.png" width="200" alt="Payment done">
</p>

---

## 1. Highlights

| Area | What MessMind does |
|---|---|
| **Operations** | Organizations, outlets, customers, staff and attendance (filtered by outlet), menus, meal sessions, orders, suppliers, inventory, food waste, feedback |
| **Smart Insights (20 features)** | Demand forecasting, preparation planning, smart reorders, waste score, outlet scorecard, efficiency index, menu engineering, anomaly detection and more, **all computed by stored procedures** |
| **Customer phone app** | Self sign-up, menu with cart, ordering (now or pre-order for a meal), **demo payment** (UPI / Card / Cash), live order tracking, cancel, reorder, star reviews; installable on the home screen |
| **Accounts** | Customers create their own password and get in immediately; staff and managers request an account that the admin approves |
| **Automation** | Stock deducted and restored by triggers, every change audited by triggers, notifications refreshed by a MySQL event, new app orders and sign-ups notify the staff |
| **Security** | Hashed passwords, 4 roles, account lockout, CSRF protection, MySQL roles and privileges; prices, stock and ownership are checked in SQL, never trusted from the browser |
| **Access from anywhere** | Works on phones (slide-out menu, responsive tables); `start_public.py` gives a public https link that works on mobile data |
| **Reports** | 15 reports downloadable as Excel, CSV or PDF |
| **Quality** | 47 SQL tests + 137 automated pytest tests (75% code coverage) |

## 2. Database Objects

| Object type | Count | Where |
|---|---|---|
| Tables | 30 | `1. Database/02_create_table.sql`, `05_smart_features.sql`, `08_customer_app.sql` |
| Constraints | 97 (30 PK, 33 FK, 23 CHECK, 11 UNIQUE) | `1. Database/03_constraints.sql`, `05`, `07`, `08` |
| Stored functions | 21 | `4. Functions/`, `3. Procedures/05`, `06` |
| Views | 24 | `6. Views/`, `3. Procedures/05`, `06` |
| Stored procedures | 52 (+2 for the SQL tests) | `3. Procedures/` |
| Triggers | 48 (3 business + 45 audit) | `5. Triggers/01_Triggers.sql`, `02_audit_triggers.sql` |
| Scheduled events | 3 | `5. Triggers/03_scheduled_events.sql` |
| Roles and users (DCL) | 4 roles, 2 users | `1. Database/06_security_roles.sql` |
| SQL test procedure | 47 checks | `7. Tests/02_smart_feature_tests.sql` |

**SQL concepts demonstrated:**
- **Language groups:** DDL, DML, DCL and TCL.
- **Constraints:** primary, foreign, unique and CHECK constraints.
- **Querying:** joins; subqueries and correlated subqueries; aggregate functions with GROUP BY / HAVING; common table expressions, including recursive CTEs.
- **Window functions:** `ROW_NUMBER`, `RANK`, `FIRST_VALUE`, `LAST_VALUE` and `SUM/AVG/COUNT OVER`.
- **Stored code:** views; stored functions; stored procedures with cursors, loops, handlers and multiple result sets; temporary tables.
- **Triggers:** `BEFORE` and `AFTER` triggers, including `FOLLOWS`; `SIGNAL` for business rules.
- **JSON and text:** JSON functions, including `JSON_TABLE` to read the shopping cart; regular expressions.
- **Administration:** prepared statements for safe schema upgrades; scheduled events; roles and privileges; transactions with rollback.

## 3. Smart Insights

| Feature | Stored procedure | What it calculates |
|---|---|---|
| Meal Demand Predictor | `sp_demand_forecast` | Weighted moving average × weekday factor, range, confidence, back-tested accuracy |
| Forecast Model Comparison | `sp_forecast_model_comparison` | Accuracy of 3 forecasting models on the last 14 sessions |
| Meal Preparation Planner | `sp_preparation_plan` | Plates per item per session, ingredient needs vs stock |
| Smart Reorder Suggestions | `sp_reorder_suggestions` | Daily usage, days of cover, reorder point, order quantity, supplier, cost |
| Ingredient Consumption | `sp_ingredient_consumption` | Usage trend, change vs previous period, waste share, purchases |
| Waste Reduction Score | `sp_waste_reduction_score` | 0–100 score per outlet (efficiency + trend) |
| Outlet Performance Scorecard | `sp_outlet_scorecard` | Weighted ranking on 7 metrics |
| MessMind Efficiency Index | `sp_efficiency_index` | One combined score per outlet |
| Purchase Spending Analytics | `sp_purchase_analytics` | Spend trend, supplier, ingredient and outlet breakdowns |
| Supplier Reliability Score | `sp_supplier_reliability` | Fulfilment, price stability and timeliness |
| Peak Hour Analyzer | `sp_peak_hours` | Orders by hour, weekday × hour heatmap |
| Meal Session Utilization | `sp_session_utilization` | Attendance rate, food utilization, orders per hour |
| Customer Return Rate | `sp_customer_return_rate` | Returning customers, loyalty, lapsed regulars |
| Customer Feedback Intelligence | `sp_feedback_intelligence` | Sentiment (lexicon + rating), complaint themes, actions |
| Staff Attendance Insights | `sp_attendance_insights` | Attendance rate, absenteeism, absence streaks (gaps-and-islands) |
| Menu Popularity Ranking | `sp_menu_popularity` | Rank and rank change with window functions |
| Menu Decision Matrix | `sp_menu_decision_matrix` | Star / Plowhorse / Puzzle / Dog menu engineering |
| Unusual Activity Detector | `sp_detect_anomalies` | Z-score detection on orders, revenue, waste, purchases, usage |
| Live Notification Center | `sp_generate_notifications` + event | Persistent alerts, read/unread, history |
| Smart Operational Checklist | `sp_checklist_auto_tasks` | Daily tasks + automatic data-driven tasks |
| QR Feedback System | `sp_submit_public_feedback` | Validated, rate-limited public feedback |

## 4. Customer Phone App

Customers open `/portal`, tap **Create your account** once, and get a phone-style app with five tabs:

| Tab | What the customer can do |
|---|---|
| **Home** | Greeting, live orders with status, quick actions, meals open for pre-order, favourite dish |
| **Order** | "Order now" or pre-order for an upcoming meal; search, category filter, ADD / + / −, cart sheet, Dine in or Takeaway |
| **My orders** | Placed → Preparing → Served tracker that updates itself, **Pay now**, Cancel (until the kitchen starts), Order again |
| **Reviews** | 1–5 stars with quick tags ("Tasty", "Cold food"…) |
| **Profile** | Order and spending stats, change password, install the app, sign out |

**Payments are in DEMO mode.** UPI, Card and Cash only record an `OrderPayment` row with a `DEMO-…` reference. No money is moved and every payment screen says so.

All rules are in MySQL (`3. Procedures/06_customer_app_procedures.sql`):
- Prices always come from `MenuItem`, never from the phone.
- Stock is checked against the recipes before an order is placed.
- Cancelling an order puts the ingredients back into stock and marks a demo payment as refunded.
- A customer can only see and pay for their own orders.

Staff see a **📱 App** badge and the payment status on the Orders page, and a bell notification for every new app order.

The app can be added to the phone's home screen (Android: **Install**; iPhone: Share → **Add to Home Screen**). This needs the https link from `start_public.py`.

## 5. Installation

### Prerequisites
- MySQL Server **8.0** or later (MySQL Workbench is optional)
- Python **3.10** or later

### Step 1: Get the project and install packages
```bash
cd MessMind
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # macOS / Linux
pip install -r requirements.txt
```

### Step 2: Configure
Copy `.env.example` to `.env` and fill in your MySQL password and a `SECRET_KEY`. To generate a key:
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### Step 3: Create the database (one command)
```bash
python setup_database.py --demo --tests
```
This runs every SQL script in the right order, generates 60 days of realistic demo data (in SQL) and runs the SQL test suite.

| Situation | Command |
|---|---|
| Fresh install with demo data | `python setup_database.py --demo` |
| **You already have a MessMind database with your own data** | `python setup_database.py --upgrade` (keeps your data; safe to run again) |
| Start again from scratch | `python setup_database.py --reset --demo` |
| Also create MySQL roles and users | add `--roles` (needs root) |

Turn on the MySQL event scheduler so notifications refresh automatically:
```sql
SET GLOBAL event_scheduler = ON;
```

### Step 4: Run
```bash
cd Backend
python app.py
```
Open **http://127.0.0.1:5000** and sign in with **admin / Admin@123**. You will be asked to choose a new password.

### Step 5 (optional): Open it on a phone
| How | Steps |
|---|---|
| **Any network, including mobile data** (best for demos) | One-time: `winget install --id Cloudflare.cloudflared`. Then, from the main folder, run `python start_public.py` (or double-click `start_public.bat`) and scan the QR code it prints. |
| Same Wi-Fi only | Set `APP_HOST=0.0.0.0` in `.env`, run `python app.py`, open the printed `On your phone:` address. |
| Permanent link (works when the laptop is off) | Host it online. See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). |

The `start_public.py` link works while that window is open and the laptop is online. You get a new link each time it starts.
Feedback QR codes automatically use the phone-reachable link. On a hosted copy, set `PUBLIC_BASE_URL` in `.env`.

## 6. Roles and Accounts

| Role | Access | How the account is created |
|---|---|---|
| **Admin** | Everything, including users and roles, the audit log and organization changes | Default `admin` account, or created by an admin |
| **Manager** | All operations, Smart Insights and exports | **Request an account** on the staff sign-in page → admin approves |
| **Staff** | Daily work: orders, attendance, sessions, checklist, notifications | **Request an account** → admin approves |
| **Customer** | The customer phone app only (`/portal`) | **Create your account** on the portal: active immediately, no approval |

Pending requests appear at the top of **Administration → Users & Roles** with **Approve** / **Reject** buttons. The admin can change a staff member's role while approving.
Sign-up rules are in `3. Procedures/05_account_procedures.sql`.

## 7. Testing

```bash
pip install -r requirements-dev.txt
pytest                          # 137 tests, builds its own MessMind_test database
pytest --cov=Backend            # with coverage (75%)
```
To run only the SQL tests, run `7. Tests/02_smart_feature_tests.sql` in Workbench. It ends with *ALL SQL TESTS PASSED*.

The MySQL account in `.env` needs permission to create databases for the tests (root works).

## 8. Project Structure

```text
MessMind/
├── 1. Database/        01-04 schema and sample data, 05 smart-feature tables, 06 roles (DCL),
│                       07 self-registration columns, 08 customer app (payments)
├── 2. Queries/         basic queries, joins, subqueries, analytics
├── 3. Procedures/      01 basic, 02 analytics, 03 demo data, 04 operations,
│                       05 accounts (sign-up / approval), 06 customer app (orders / payments)
├── 4. Functions/       01 basic, 02 analytics and scoring functions
├── 5. Triggers/        01 stock triggers, 02 audit triggers, 03 scheduled events
├── 6. Views/           01 basic views, 02 analytics views
├── 7. Tests/           01 validation queries, 02 automated SQL tests
├── 8. Diagrams/        ER diagrams (v2 generated from the live database)
├── 9. Screenshots/     screenshots of the console and the phone app
├── Backend/
│   ├── app.py          entry point
│   ├── core.py         configuration, security, helpers
│   ├── db.py           MySQL connection
│   ├── routes/         core management modules (staff, orders, menus, ...)
│   ├── insights.py     Smart Insights pages (call stored procedures)
│   ├── operations.py   notifications, checklist, QR feedback, efficiency index
│   ├── auth.py         login, sign-up, approvals, users, audit log
│   ├── portal.py       customer phone app: menu, orders, demo payment, reviews
│   ├── exports.py      Excel / CSV / PDF exports
│   ├── static/         CSS, JavaScript, bundled libraries, phone-app files (works offline)
│   └── templates/      console pages (base.html) and phone-app pages (portal/)
├── tests/              pytest suite
├── docs/               viva guide, deployment guide, demo video script
├── setup_database.py   one-command database setup / upgrade
├── start_public.py     public https link for phones (Cloudflare quick tunnel)
├── requirements.txt / requirements-dev.txt / .env.example
└── IMPLEMENTATION_AUDIT.md
```

## 9. Documentation
- [`docs/MessMind_Project_Report.pdf`](docs/MessMind_Project_Report.pdf): full project report (29 pages)
- [`docs/VIVA_GUIDE.md`](docs/VIVA_GUIDE.md): architecture, every formula, likely viva questions with answers
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): putting MessMind online (PythonAnywhere)
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): 3-minute demo video script
- [`IMPLEMENTATION_AUDIT.md`](IMPLEMENTATION_AUDIT.md): complete record of changes and verification
- ER diagram: `8. Diagrams/MessMind_ER_Diagram_v2.png`

## 10. Known Limitations

These are deliberate scope limits for an academic project:
- Payments are **demo only**; no payment gateway is connected.
- The `start_public.py` link changes every time it starts and works only while the laptop is on.
- Managers can see data for every outlet (there is no per-outlet manager restriction).
- The app opens a new MySQL connection per request (no connection pool).
- `StaffAttendance` has no foreign key to `Staff`, so attendance history is kept if a staff record is removed.

## 11. Project Team

| | |
|---|---|
| **Project Name** | MessMind |
| **Project Type** | MCA Academic Database Project |
| **Institution** | Thapar Institute of Engineering & Technology |

| Member | Contribution |
|---|---|
| Riva Goyal | _add contribution_ |
| _Member 2_ | _add contribution_ |
| _Member 3_ | _add contribution_ |

---
*MessMind: Smarter management of food service operations through database technology.*
