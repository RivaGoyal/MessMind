# MessMind – Viva Preparation Guide

Use this to explain the project confidently. Each section gives the short answer an examiner wants, then the detail.

---

## 1. The 60-second pitch

> MessMind is a database-centred management system for food service outlets: hostel messes, hotels, restaurants and cafes. It records operations (orders, meal sessions, inventory, purchases, waste, attendance, feedback) and turns that data into decisions: how many meals to cook tomorrow, what to reorder, which menu items to keep, which outlet is performing best.
>
> **All the business logic lives in MySQL**: 29 tables, 89 constraints, 48 triggers, 17 functions, 22 views, 40 stored procedures, 3 scheduled events and role-based privileges. The Flask web app is a thin layer that calls the procedures and displays the results.

## 2. Architecture

```
Browser ──► Flask (Python)  ──►  MySQL 8
            • login, roles, CSRF      • tables + constraints (data integrity)
            • validates input         • triggers (stock, audit)
            • CALLs procedures        • functions (scoring rules)
            • renders HTML / exports  • views (reusable building blocks)
                                      • procedures (every analytic)
                                      • events (scheduled jobs)
                                      • roles (database security)
```

**Why put logic in the database?**
1. One source of truth. The same rule works from the web app, MySQL Workbench or any future mobile app.
2. Integrity. Triggers and constraints cannot be bypassed by a buggy client.
3. Performance. Set-based SQL processes thousands of rows without sending them to Python.
4. It is a DBMS project. The database is the product.

## 3. Database design

- **3NF design.** Repeating groups are separated (`OrderItem`, `PurchaseItem`, `MenuDetails`, `MenuItemIngredient`). Every non-key attribute depends on the whole key.
- **Junction tables** resolve many-to-many relationships: Menu ↔ MenuItem (`MenuDetails`), MenuItem ↔ Ingredient (`MenuItemIngredient`, which stores the recipe).
- **Composite primary keys:** `OrderItem(order_id, item_id)`, `MealAttendance(session_id, customer_id)`.
- **Multi-outlet:** almost every table carries `outlet_id`, so one installation serves many organizations.
- **CHECK constraints** enforce business rules: price ≥ 0, rating 1–5, `prepared = consumed + wasted`, valid user roles, and a customer login must be linked to a customer.
- **Why no foreign keys on the smart-feature tables** (Notification, ChecklistCompletion…)? Notifications are history. Deleting an outlet must not be blocked by old alerts, and the existing delete rules had to stay unchanged. The links are shown as dashed lines in the ER diagram.

## 4. Triggers

| Trigger | When | What it does |
|---|---|---|
| `trg_check_ingredient_stock` | BEFORE INSERT on OrderItem | `SIGNAL` "Insufficient ingredient stock!" if the recipe needs more than is in stock |
| `trg_deduct_ingredient_stock` | AFTER INSERT on OrderItem | Deducts quantity × recipe from Ingredient |
| `trg_update_stock_after_purchase` | AFTER UPDATE on Purchase | Adds stock when status becomes RECEIVED |
| 45 × `trg_audit_<table>_<action>` | AFTER INSERT/UPDATE/DELETE on 15 tables | Writes old and new row as JSON into AuditLog |

**How does the audit log know which web user made a change?** Every database connection from the app runs `SET @app_user = 'username'`. The trigger stores `COALESCE(@app_user, CURRENT_USER())`, so changes from Workbench show the MySQL account instead.

**Why does `trg_audit_purchase_update` use `FOLLOWS`?** Two AFTER UPDATE triggers exist on Purchase. `FOLLOWS` fixes the order: stock is updated first, then the audit row is written.

**Why are unchanged updates not logged?** Each UPDATE trigger compares columns with the null-safe operator `<=>` and only logs real changes.

## 5. Formulas (know these by heart)

### Demand forecast (`sp_build_forecast`)
- Take the last 8 sessions of the same outlet and meal type. **Weighted moving average**: the most recent session has weight 8, the oldest weight 1.
- **Weekday factor** = average on the same weekday ÷ overall average, limited to 0.7–1.4, used when at least 2 same-weekday sessions exist.
- Prediction = WMA × weekday factor. Range = prediction ± standard deviation of the last 8.
- **Confidence:** High if ≥ 6 samples and CV < 0.25; Medium if ≥ 3 and CV < 0.5; else Low (CV = std dev ÷ mean).
- **Accuracy (back-test)** = 100 − MAPE, where each of the last 5 sessions is predicted using only the sessions before it.
- **Model comparison** (`sp_forecast_model_comparison`) tests 3 models on 14 sessions. The weekday-adjusted model wins, which justifies the choice.

### Preparation planner
- Item share = item's sales ÷ total sales for that outlet and meal (last 90 days, limited to the session's menu).
- Plates to prepare = ⌈predicted meals × share × (1 + buffer%)⌉. Ingredient need = Σ plates × recipe quantity.

### Reorder
- Daily usage = ingredient used in the last 30 days ÷ 30.
- Reorder point = reorder level + daily usage × lead time.
- Order quantity = (reorder level + daily usage × (lead time + cover days)) − stock.
- Priority: CRITICAL (stock ≤ reorder level, or cover ≤ lead time), HIGH (≤ reorder point), PLAN, OK.

### Waste Reduction Score (`fn_waste_score`)
- Efficiency = 100 − waste% × 2.5 (0% waste → 100, 40% waste → 0)
- Trend = 50 + (previous% − current%) × 5, limited to 0–100
- Score = 0.8 × efficiency + 0.2 × trend

### Outlet Scorecard and Efficiency Index
- Scorecard weights: revenue 20, orders 15, fulfilment 15, waste 20, inventory 10, satisfaction 15, attendance 5. Revenue and orders are relative to the best outlet (`MAX() OVER ()`).
- Efficiency Index weights: waste 25, satisfaction 20, fulfilment 15, inventory 15, attendance 15, forecast accuracy 10.
- Missing components are skipped and the weights re-balanced: Σ(value × weight) ÷ Σ(weights of available values).

### Supplier Reliability (`fn_supplier_score`)
- 50% fulfilment (received ÷ (received + cancelled)) + 30% price stability (100 − CV% × 4) + 20% timeliness (share not pending > 7 days).
- Fewer than 5 purchases → pulled towards 60 (not enough evidence).

### Sentiment (`fn_text_sentiment`, `fn_feedback_sentiment`)
- The comment is cleaned with `REGEXP_REPLACE`, split into words in a `WHILE` loop, and each word looked up in the `SentimentKeyword` table (+1 / −1).
- A negation word ("not", "never") within the previous 3 words flips the polarity, so "not good" is negative.
- Combined = 0.6 × rating score ((rating − 3) ÷ 2) + 0.4 × text score. Positive ≥ 0.25, Negative ≤ −0.15.
- Themes: whole-word regex match `REGEXP_LIKE(comment, '\\bkeyword\\b')` against `ThemeKeyword`.

### Menu Decision Matrix (menu engineering)
- Popular if quantity ≥ 70% of the outlet's average quantity per item.
- Profitable if margin per plate (price − recipe cost at latest prices) ≥ the outlet's sales-weighted average margin.
- Star (popular + profitable), Plowhorse (popular, low margin), Puzzle (profitable, unpopular), Dog (neither).

### Unusual Activity (z-score)
- z = (value − mean) ÷ standard deviation, using the previous 60 days as the baseline.
- Flag |z| ≥ 2.5. Waste ≥ 50% is always critical. Purchases ≥ 3 × median quantity or ≥ 1.3 × median price.
- The median is computed in SQL with `ROW_NUMBER()` and `COUNT() OVER()` (MySQL has no MEDIAN function).

### Attendance absence streak (gaps-and-islands)
`ROW_NUMBER() OVER (PARTITION BY staff ORDER BY date) − ROW_NUMBER() OVER (PARTITION BY staff, status ORDER BY date)` is constant within a run of the same status. Group by it and count to get the longest absence streak.

## 6. Security

| Layer | Implementation |
|---|---|
| Passwords | PBKDF2-SHA256 with salt (werkzeug), never stored in plain text, never audited |
| Brute force | `fn_login_locked`: 5 failures in 15 minutes lock the account |
| Authorisation | 4 roles checked before every request (`security_guard` in core.py) |
| CSRF | Random token per session, required on every POST |
| SQL injection | Every query uses parameters (`%s`). Values are never concatenated into SQL |
| Sessions | HttpOnly, SameSite=Lax cookies, 8-hour lifetime, secret key from `.env` |
| Errors | Database details are logged, never shown. Trigger messages are shown as friendly popups |
| Database | MySQL roles `messmind_admin / manager / staff / readonly` (least privilege) |
| Public form | Validation + rate limit in `sp_submit_public_feedback` (3 per phone per 10 minutes) |

## 7. Likely questions

**Q: What is the difference between a view and a stored procedure here?**
A view is a saved query: reusable, filterable, no parameters (e.g. `vw_item_sales`). A procedure takes parameters, uses variables, temporary tables, loops and returns several result sets (e.g. `sp_feedback_intelligence` returns 6).

**Q: Why temporary tables in procedures?**
Builder procedures (`sp_build_forecast`, `sp_build_outlet_metrics`) compute once and are reused, for example by the Efficiency Index. MySQL cannot reference the same temporary table twice in one query, which is why `tmp_hist2` exists.

**Q: How do you prevent negative stock?**
Three layers: `trg_check_ingredient_stock` refuses the order line, `chk_stock_quantity CHECK (stock_quantity >= 0)`, and the SQL test "no negative stock".

**Q: What happens if two people order the last portion at the same time?**
The order is inserted inside a transaction. The BEFORE INSERT trigger and the UPDATE in the AFTER trigger run in the same transaction with InnoDB row locks, so the second order waits and then fails the stock check.

**Q: Is this machine learning?**
No. It is statistical forecasting and rule-based scoring, fully explainable and computed in SQL. The model comparison shows the weekday-adjusted weighted average is the most accurate of the three models tested.

**Q: How is the project tested?**
47 SQL assertions (`sp_run_messmind_tests`, run inside a transaction and rolled back) and 101 pytest tests covering security, roles, every page, business flows and full CRUD. Code coverage is 75%.

**Q: How do you get realistic data?**
`sp_generate_demo_data(60)` is written entirely in SQL. It uses cursors and loops to create sessions, orders, waste, attendance, feedback and purchases. It respects the stock triggers: when stock runs low it creates a purchase and marks it RECEIVED, so the purchase trigger restocks it.

**Q: What would you improve next?**
Outlet-level data restriction for managers, purchase delivery dates (for true on-time supplier metrics), and email/SMS delivery of notifications.

## 8. Demo checklist (before the viva)
- [ ] `python setup_database.py --reset --demo --tests` the day before (fresh dates)
- [ ] `SET GLOBAL event_scheduler = ON;`
- [ ] Sign in, change the admin password, create one Manager and one Staff user
- [ ] Open the Smart Insights Hub, Demand Predictor (model comparison), Efficiency Index
- [ ] Place an order that exceeds stock to show the trigger message
- [ ] Show the Audit Log entry that order created
- [ ] Scan the QR code with a phone (same Wi-Fi; see the README)
- [ ] Run `pytest` and show "101 passed"
