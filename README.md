# MessMind
### Smart Food Service and Mess Management System

MessMind is a **database-centred** food service management system for hostel messes, hotels, restaurants and cafes. All business rules and analytics live in **MySQL 8**: tables with constraints, triggers, stored functions, views, stored procedures, scheduled events and role-based privileges. A Flask web application provides the interface.

![Dashboard](9.%20Screenshots/02_dashboard.png)

---

## 1. Highlights

| Area | What MessMind does |
|---|---|
| **Operations** | Organizations, outlets, customers, staff, attendance, menus, meal sessions, orders, suppliers, inventory, food waste, feedback |
| **Smart Insights (20 features)** | Demand forecasting, preparation planning, smart reorders, waste score, outlet scorecard, efficiency index, menu engineering, anomaly detection and more, **all computed by stored procedures** |
| **Automation** | Stock deducted and restored by triggers, every change audited by triggers, notifications refreshed by a MySQL event |
| **Security** | Login with hashed passwords, 4 roles, account lockout, CSRF protection, MySQL roles and privileges |
| **Customer side** | QR-code feedback form and a customer self-service portal |
| **Reports** | 15 reports downloadable as Excel, CSV or PDF |
| **Quality** | 47 SQL tests + 101 automated pytest tests (75% code coverage) |

## 2. Database Objects

| Object type | Count | Where |
|---|---|---|
| Tables | 29 | `1. Database/02_create_table.sql`, `05_smart_features.sql` |
| Constraints | 89 (29 PK, 32 FK, 19 CHECK, 9 UNIQUE) | `1. Database/03_constraints.sql`, `05_smart_features.sql` |
| Stored functions | 17 | `4. Functions/` |
| Views | 22 | `6. Views/` |
| Stored procedures | 40 (+2 for the SQL tests) | `3. Procedures/` |
| Triggers | 48 (3 business + 45 audit) | `5. Triggers/01_Triggers.sql`, `02_audit_triggers.sql` |
| Scheduled events | 3 | `5. Triggers/03_scheduled_events.sql` |
| Roles and users (DCL) | 4 roles, 2 users | `1. Database/06_security_roles.sql` |
| SQL test procedure | 47 checks | `7. Tests/02_smart_feature_tests.sql` |

**SQL concepts demonstrated:** DDL, DML, DCL and TCL; primary, foreign, unique and CHECK constraints; joins; subqueries; correlated subqueries; aggregate functions with GROUP BY / HAVING; common table expressions (including recursive CTEs); window functions (`ROW_NUMBER`, `RANK`, `FIRST_VALUE`, `LAST_VALUE`, `SUM/AVG/COUNT OVER`); views; stored functions; stored procedures with cursors, loops, handlers and multiple result sets; temporary tables; triggers (`BEFORE`/`AFTER`, `FOLLOWS`); `SIGNAL` for business rules; JSON functions; regular expressions; scheduled events; roles and privileges; transactions with rollback.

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

## 4. Installation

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
Copy `.env.example` to `.env` and fill in your MySQL password and a `SECRET_KEY`:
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
| **You already have a MessMind database with your own data** | `python setup_database.py --upgrade` (keeps your data) |
| Start again from scratch | `python setup_database.py --reset --demo` |
| Also create MySQL roles and users | add `--roles` (needs root) |

You can also run the scripts manually in MySQL Workbench in the order listed in `setup_database.py`.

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

## 5. Roles

| Role | Access |
|---|---|
| **Admin** | Everything, including users and roles, the audit log and organization changes |
| **Manager** | All operations, Smart Insights and exports |
| **Staff** | Daily work: orders, attendance, sessions, checklist, notifications |
| **Customer** | Customer portal only (own orders, meals and feedback) at `/portal/login` |

Create users under **Administration → Users & Roles**.

## 6. Testing

```bash
pip install -r requirements-dev.txt
pytest                          # 101 tests, builds its own MessMind_test database
pytest --cov=Backend            # with coverage
```
SQL tests only: run `7. Tests/02_smart_feature_tests.sql` in Workbench (ends with *ALL SQL TESTS PASSED*).

The `.env` MySQL account needs permission to create databases for the tests (root works).

## 7. Project Structure

```text
MessMind/
├── 1. Database/        01-04 schema and sample data, 05 smart-feature tables, 06 roles (DCL)
├── 2. Queries/         basic queries, joins, subqueries, analytics
├── 3. Procedures/      01 basic, 02 analytics, 03 demo data generator, 04 operations
├── 4. Functions/       01 basic, 02 analytics and scoring functions
├── 5. Triggers/        01 stock triggers, 02 audit triggers, 03 scheduled events
├── 6. Views/           01 basic views, 02 analytics views
├── 7. Tests/           01 validation queries, 02 automated SQL tests
├── 8. Diagrams/        ER diagrams (v2 generated from the live database)
├── 9. Screenshots/     screenshots of the application
├── Backend/
│   ├── app.py          entry point
│   ├── core.py         configuration, security, helpers
│   ├── db.py           MySQL connection
│   ├── routes/         core management modules
│   ├── insights.py     Smart Insights pages (call stored procedures)
│   ├── operations.py   notifications, checklist, QR feedback, efficiency index
│   ├── auth.py         login, users, customer portal, audit log
│   ├── exports.py      Excel / CSV / PDF exports
│   ├── static/         CSS, JavaScript and bundled libraries (works offline)
│   └── templates/      HTML pages (all share base.html)
├── tests/              pytest suite
├── docs/               viva guide, deployment guide, demo video script
├── setup_database.py   one-command database setup
├── requirements.txt / requirements-dev.txt / .env.example
└── IMPLEMENTATION_AUDIT.md
```

## 8. Documentation
- [`docs/VIVA_GUIDE.md`](docs/VIVA_GUIDE.md): architecture, every formula, likely viva questions with answers
- [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md): putting MessMind online (PythonAnywhere)
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md): 3-minute demo video script
- [`IMPLEMENTATION_AUDIT.md`](IMPLEMENTATION_AUDIT.md): complete record of changes and verification
- ER diagram: `8. Diagrams/MessMind_ER_Diagram_v2.png`

## 9. Project Team

**Project Name:** MessMind
**Project Type:** MCA Academic Database Project
**Team Members:** To be added.
**Institution:** Thapar Institute of Engineering & Technology

---
*MessMind: Smarter management of food service operations through database technology.*

## Opening MessMind on a phone

**Any network, including mobile data (recommended for demos):**
1. One-time: `winget install --id Cloudflare.cloudflared`, then close and reopen the terminal.
2. From the main `MessMind` folder run `python start_public.py`, or double-click `start_public.bat`.
3. It prints a link such as `https://some-words.trycloudflare.com` and a QR code. Open the link or scan the code on any phone.

The link works while that window is open and the laptop is awake and online. Each start gives a new link.

**Same Wi-Fi only:** set `APP_HOST=0.0.0.0` in `.env`, run `python app.py`, and open the printed `On your phone:` address.

**Permanent link that works when the laptop is off:** host it online. See `docs/DEPLOYMENT.md` (PythonAnywhere).

On screens narrower than a tablet, the sidebar becomes a slide-out menu (the ☰ button) and wide tables scroll sideways.

## Accounts: people choose their own password

* **Customers:** Customer portal → *Create your account*. They enter their name and mobile number and choose a password.
  The account works at once - customers never need approval. (A number the mess already has must match the stored name.)
* **Staff / managers:** Staff sign-in → *Request an account*. They choose a username and password. The admin approves the request and can change the role.
* **Admin:** *Users & Roles* shows **Waiting for Approval** at the top, with Approve and Reject buttons, and the bell shows a notification for each request.
  All the rules are in MySQL (`3. Procedures/05_account_procedures.sql`).

## Feedback QR codes

The QR code always holds an address a phone can open. If you start the app with `python start_public.py`, it uses that public link; if the app is hosted online, set `PUBLIC_BASE_URL` in `.env`.
If phones can't reach the address (plain `python app.py`), the QR page shows a red warning instead of a QR that doesn't work.

## Customer app (phone)

Customers sign in at `/portal` and get a phone-style app with five tabs:

* **Home:** greeting, live orders, quick actions, meals open for pre-order, and their favourite dish.
* **Order:** choose "Order now" or an upcoming meal; search, filter by category, ADD/+/− buttons, cart sheet, Dine in or Takeaway.
* **My orders:** live status tracker (refreshes itself), Pay now, Cancel (before the kitchen starts), Order again.
* **Reviews:** star rating with quick tags.
* **Profile:** stats, change password, install the app, sign out.

**Payments are in DEMO mode.** UPI, Card and Cash only record an `OrderPayment` row with a `DEMO-...` reference; no money is moved.
Staff see a 📱 App badge and the payment status on the Orders page.
All rules are in MySQL (`3. Procedures/06_customer_app_procedures.sql`): prices always come from `MenuItem`, stock is checked against recipes, cancelling restores stock and refunds the demo payment, and customers can only see their own orders.

The app can be installed on the phone's home screen (Android: *Install*; iPhone: Share → *Add to Home Screen*).
This needs the https link from `start_public.py`.
