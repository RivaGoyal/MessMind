USE MessMind;

-- =====================================================================
-- MESSMIND ANALYTICS VIEWS
-- Reusable building blocks for the Smart Insights stored procedures and
-- for the export feature. Run after 4. Functions/02_analytics_functions.sql.
-- =====================================================================

DROP VIEW IF EXISTS vw_order_facts;
DROP VIEW IF EXISTS vw_item_sales;
DROP VIEW IF EXISTS vw_ingredient_usage;
DROP VIEW IF EXISTS vw_session_summary;
DROP VIEW IF EXISTS vw_latest_ingredient_price;
DROP VIEW IF EXISTS vw_menu_item_cost;
DROP VIEW IF EXISTS vw_supplier_performance;
DROP VIEW IF EXISTS vw_customer_visit_summary;
DROP VIEW IF EXISTS vw_feedback_analysis;
DROP VIEW IF EXISTS vw_feedback_theme_hits;
DROP VIEW IF EXISTS vw_staff_attendance_detail;
DROP VIEW IF EXISTS vw_purchase_lines;
DROP VIEW IF EXISTS vw_ingredient_stock_status;
DROP VIEW IF EXISTS vw_daily_outlet_sales;
DROP VIEW IF EXISTS vw_audit_log;


-- 1. Every order with calendar attributes and a cancelled flag
CREATE VIEW vw_order_facts AS
SELECT
    co.order_id,
    co.outlet_id,
    o.outlet_name,
    co.customer_id,
    co.session_id,
    co.order_datetime,
    DATE(co.order_datetime) AS order_day,
    HOUR(co.order_datetime) AS order_hour,
    WEEKDAY(co.order_datetime) AS order_weekday,        -- 0 = Monday
    co.order_type,
    COALESCE(NULLIF(co.order_status, ''), 'UNKNOWN') AS order_status,
    co.total_amount,
    (COALESCE(co.order_status, '') = 'CANCELLED') AS is_cancelled
FROM CustomerOrder co
JOIN Outlet o ON co.outlet_id = o.outlet_id;


-- 2. Sold quantity and revenue per order line (cancelled orders excluded)
CREATE VIEW vw_item_sales AS
SELECT
    oi.order_id,
    f.outlet_id,
    f.session_id,
    f.customer_id,
    f.order_day,
    oi.item_id,
    mi.item_name,
    mi.category,
    oi.quantity,
    oi.quantity * oi.unit_price AS line_revenue
FROM OrderItem oi
JOIN vw_order_facts f ON oi.order_id = f.order_id
JOIN MenuItem mi ON oi.item_id = mi.item_id
WHERE f.is_cancelled = 0;


-- 3. Ingredient quantity used by each sold order line (order quantity x recipe)
CREATE VIEW vw_ingredient_usage AS
SELECT
    s.order_id,
    i.outlet_id,
    s.order_day,
    s.item_id,
    s.item_name,
    mii.ingredient_id,
    i.ingredient_name,
    i.unit,
    s.quantity * mii.quantity_required AS used_quantity
FROM vw_item_sales s
JOIN MenuItemIngredient mii ON s.item_id = mii.item_id
JOIN Ingredient i ON mii.ingredient_id = i.ingredient_id;


-- 4. One row per meal session with demand, attendance and food quantities
CREATE VIEW vw_session_summary AS
SELECT
    ms.session_id,
    ms.outlet_id,
    o.outlet_name,
    ms.meal_type_id,
    mt.meal_name,
    ms.menu_id,
    ms.service_date,
    ms.start_time,
    ms.end_time,
    COALESCE(ms.session_status, 'SCHEDULED') AS session_status,
    COALESCE(ord.orders, 0) AS orders,
    COALESCE(ord.meals, 0) AS meals,
    COALESCE(ord.revenue, 0) AS revenue,
    COALESCE(att.attendance, 0) AS attendance,
    fw.prepared,
    fw.consumed,
    fw.wasted,
    (SELECT COUNT(*) FROM Customer c
      WHERE c.outlet_id = ms.outlet_id
        AND DATE(c.created_at) <= ms.service_date) AS registered,
    TIMESTAMPDIFF(MINUTE, ms.start_time, ms.end_time) / 60 AS duration_hours
FROM MealSession ms
JOIN Outlet o ON ms.outlet_id = o.outlet_id
JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
LEFT JOIN (
    SELECT f.session_id,
           COUNT(DISTINCT f.order_id) AS orders,
           SUM(f.total_amount) AS revenue,
           SUM(IFNULL(q.meals, 0)) AS meals
    FROM vw_order_facts f
    LEFT JOIN (SELECT order_id, SUM(quantity) AS meals FROM OrderItem GROUP BY order_id) q
           ON q.order_id = f.order_id
    WHERE f.is_cancelled = 0 AND f.session_id IS NOT NULL
    GROUP BY f.session_id
) ord ON ord.session_id = ms.session_id
LEFT JOIN (
    SELECT session_id, COUNT(*) AS attendance
    FROM MealAttendance
    WHERE COALESCE(attendance_status, 'PRESENT') = 'PRESENT'
    GROUP BY session_id
) att ON att.session_id = ms.session_id
LEFT JOIN (
    SELECT session_id,
           SUM(prepared_quantity) AS prepared,
           SUM(consumed_quantity) AS consumed,
           SUM(wasted_quantity) AS wasted
    FROM FoodWaste
    GROUP BY session_id
) fw ON fw.session_id = ms.session_id;


-- 5. Latest RECEIVED purchase price of every ingredient (window function)
CREATE VIEW vw_latest_ingredient_price AS
SELECT ingredient_id, unit_price, purchase_date
FROM (
    SELECT
        pi.ingredient_id,
        pi.unit_price,
        p.purchase_date,
        ROW_NUMBER() OVER (
            PARTITION BY pi.ingredient_id
            ORDER BY p.purchase_date DESC, p.purchase_id DESC
        ) AS price_rank
    FROM PurchaseItem pi
    JOIN Purchase p ON pi.purchase_id = p.purchase_id
    WHERE UPPER(TRIM(p.purchase_status)) = 'RECEIVED'
) ranked
WHERE price_rank = 1;


-- 6. Food cost and margin per plate for every menu item
CREATE VIEW vw_menu_item_cost AS
SELECT
    mi.item_id,
    mi.outlet_id,
    o.outlet_name,
    mi.item_name,
    mi.category,
    mi.selling_price,
    mi.is_available,
    COUNT(mii.ingredient_id) > 0 AS has_recipe,
    SUM(lp.unit_price IS NULL AND mii.ingredient_id IS NOT NULL) = 0 AS cost_complete,
    CASE WHEN COUNT(mii.ingredient_id) > 0
         THEN ROUND(SUM(mii.quantity_required * IFNULL(lp.unit_price, 0)), 2) END AS food_cost,
    CASE WHEN COUNT(mii.ingredient_id) > 0
         THEN ROUND(mi.selling_price - SUM(mii.quantity_required * IFNULL(lp.unit_price, 0)), 2) END AS margin,
    CASE WHEN COUNT(mii.ingredient_id) > 0
         THEN fn_pct(SUM(mii.quantity_required * IFNULL(lp.unit_price, 0)), mi.selling_price) END AS food_cost_pct
FROM MenuItem mi
JOIN Outlet o ON mi.outlet_id = o.outlet_id
LEFT JOIN MenuItemIngredient mii ON mi.item_id = mii.item_id
LEFT JOIN vw_latest_ingredient_price lp ON mii.ingredient_id = lp.ingredient_id
GROUP BY mi.item_id, mi.outlet_id, o.outlet_name, mi.item_name, mi.category,
         mi.selling_price, mi.is_available;


-- 7. Supplier performance and reliability score
CREATE VIEW vw_supplier_performance AS
WITH purchase_counts AS (
    SELECT
        s.supplier_id,
        COUNT(p.purchase_id) AS total,
        SUM(UPPER(TRIM(p.purchase_status)) = 'RECEIVED') AS received,
        SUM(UPPER(TRIM(p.purchase_status)) = 'CANCELLED') AS cancelled,
        SUM(UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) = 'PENDING') AS pending,
        SUM(UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) = 'PENDING'
            AND p.purchase_date < CURDATE() - INTERVAL 7 DAY) AS overdue,
        SUM(IF(UPPER(TRIM(p.purchase_status)) = 'RECEIVED', p.total_amount, 0)) AS received_value,
        MIN(p.purchase_date) AS first_date,
        MAX(p.purchase_date) AS last_date
    FROM Supplier s
    LEFT JOIN Purchase p ON s.supplier_id = p.supplier_id
    GROUP BY s.supplier_id
),
price_variation AS (
    -- coefficient of variation (%) of unit prices per ingredient, averaged per supplier
    SELECT supplier_id,
           ROUND(AVG(cv), 1) AS price_variation,
           COUNT(*) AS priced_ingredients
    FROM (
        SELECT p.supplier_id, pi.ingredient_id,
               STDDEV_POP(pi.unit_price) / AVG(pi.unit_price) * 100 AS cv
        FROM PurchaseItem pi
        JOIN Purchase p ON pi.purchase_id = p.purchase_id
        WHERE UPPER(TRIM(p.purchase_status)) = 'RECEIVED'
        GROUP BY p.supplier_id, pi.ingredient_id
        HAVING COUNT(*) >= 2 AND AVG(pi.unit_price) > 0
    ) per_ingredient
    GROUP BY supplier_id
),
ingredient_counts AS (
    SELECT p.supplier_id, COUNT(DISTINCT pi.ingredient_id) AS ingredients
    FROM PurchaseItem pi
    JOIN Purchase p ON pi.purchase_id = p.purchase_id
    WHERE UPPER(TRIM(p.purchase_status)) = 'RECEIVED'
    GROUP BY p.supplier_id
)
SELECT
    s.supplier_id,
    s.supplier_name,
    s.contact_person,
    s.phone,
    o.outlet_id,
    o.outlet_name,
    pc.total,
    pc.received,
    pc.cancelled,
    pc.pending,
    pc.overdue,
    pc.received_value,
    pc.first_date,
    pc.last_date,
    CASE WHEN pc.received + pc.cancelled > 0
         THEN ROUND(pc.received / (pc.received + pc.cancelled) * 100, 1) END AS fulfilment,
    pv.price_variation,
    IFNULL(ic.ingredients, 0) AS ingredients,
    fn_supplier_score(pc.total, pc.received, pc.cancelled, pc.overdue, pv.price_variation) AS score,
    fn_grade(fn_supplier_score(pc.total, pc.received, pc.cancelled, pc.overdue, pv.price_variation)) AS grade
FROM Supplier s
JOIN Outlet o ON s.outlet_id = o.outlet_id
JOIN purchase_counts pc ON pc.supplier_id = s.supplier_id
LEFT JOIN price_variation pv ON pv.supplier_id = s.supplier_id
LEFT JOIN ingredient_counts ic ON ic.supplier_id = s.supplier_id;


-- 8. All-time visit summary per customer (cancelled orders excluded)
CREATE VIEW vw_customer_visit_summary AS
SELECT
    c.customer_id,
    c.customer_name,
    COALESCE(c.customer_type, 'REGULAR') AS customer_type,
    c.outlet_id,
    o.outlet_name,
    COUNT(f.order_id) AS orders,
    COUNT(DISTINCT f.order_day) AS visit_days,
    IFNULL(SUM(f.total_amount), 0) AS spend,
    MIN(f.order_day) AS first_order_day,
    MAX(f.order_day) AS last_order_day
FROM Customer c
JOIN Outlet o ON c.outlet_id = o.outlet_id
LEFT JOIN vw_order_facts f ON f.customer_id = c.customer_id AND f.is_cancelled = 0
GROUP BY c.customer_id, c.customer_name, c.customer_type, c.outlet_id, o.outlet_name;


-- 9. Feedback with outlet, item, meal and computed sentiment
CREATE VIEW vw_feedback_analysis AS
SELECT
    f.feedback_id,
    f.customer_id,
    c.customer_name,
    c.outlet_id,
    o.outlet_name,
    f.item_id,
    mi.item_name,
    f.session_id,
    mt.meal_name,
    f.order_id,
    f.rating,
    f.comments,
    f.feedback_date,
    fn_feedback_sentiment(f.rating, f.comments) AS sentiment,
    fn_sentiment_label(fn_feedback_sentiment(f.rating, f.comments)) AS sentiment_label
FROM Feedback f
JOIN Customer c ON f.customer_id = c.customer_id
JOIN Outlet o ON c.outlet_id = o.outlet_id
LEFT JOIN MenuItem mi ON f.item_id = mi.item_id
LEFT JOIN MealSession ms ON f.session_id = ms.session_id
LEFT JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id;


-- 10. Complaint / praise themes found in each comment (whole-word regular expression match)
CREATE VIEW vw_feedback_theme_hits AS
SELECT DISTINCT
    f.feedback_id,
    c.outlet_id,
    f.feedback_date,
    f.rating,
    ft.theme_id,
    ft.theme_name,
    ft.suggested_action
FROM Feedback f
JOIN Customer c ON f.customer_id = c.customer_id
JOIN ThemeKeyword tk
    ON f.comments IS NOT NULL
   AND REGEXP_LIKE(LOWER(f.comments), CONCAT('\\b', tk.keyword, '\\b'))
JOIN FeedbackTheme ft ON tk.theme_id = ft.theme_id;


-- 11. Staff attendance with outlet, attendance credit and hours worked
CREATE VIEW vw_staff_attendance_detail AS
SELECT
    sa.attendance_id,
    sa.staff_id,
    s.staff_name,
    s.designation,
    s.outlet_id,
    o.outlet_name,
    sa.attendance_date,
    WEEKDAY(sa.attendance_date) AS attendance_weekday,
    sa.shift_name,
    UPPER(sa.attendance_status) AS attendance_status,
    fn_attendance_credit(sa.attendance_status) AS credit,
    CASE WHEN sa.check_in IS NOT NULL AND sa.check_out IS NOT NULL
              AND sa.check_out > sa.check_in
         THEN ROUND(TIME_TO_SEC(TIMEDIFF(sa.check_out, sa.check_in)) / 3600, 2) END AS hours_worked
FROM StaffAttendance sa
JOIN Staff s ON sa.staff_id = s.staff_id
JOIN Outlet o ON s.outlet_id = o.outlet_id;


-- 12. Received purchase lines with ingredient, supplier and outlet
CREATE VIEW vw_purchase_lines AS
SELECT
    p.purchase_id,
    p.purchase_date,
    UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) AS purchase_status,
    p.outlet_id,
    o.outlet_name,
    p.supplier_id,
    s.supplier_name,
    pi.ingredient_id,
    i.ingredient_name,
    i.unit,
    pi.quantity,
    pi.unit_price,
    pi.quantity * pi.unit_price AS line_amount
FROM PurchaseItem pi
JOIN Purchase p ON pi.purchase_id = p.purchase_id
JOIN Supplier s ON p.supplier_id = s.supplier_id
JOIN Outlet o ON p.outlet_id = o.outlet_id
JOIN Ingredient i ON pi.ingredient_id = i.ingredient_id;


-- 13. Stock status with 30-day usage and days of cover
CREATE VIEW vw_ingredient_stock_status AS
SELECT
    i.ingredient_id,
    i.ingredient_name,
    i.unit,
    i.outlet_id,
    o.outlet_name,
    i.stock_quantity,
    i.reorder_level,
    GetStockStatus(i.stock_quantity, i.reorder_level) AS stock_status,
    ROUND(IFNULL(u.used_30, 0), 3) AS used_last_30_days,
    ROUND(IFNULL(u.used_30, 0) / 30, 3) AS daily_usage,
    CASE WHEN IFNULL(u.used_30, 0) > 0
         THEN ROUND(i.stock_quantity / (u.used_30 / 30), 1) END AS days_of_cover
FROM Ingredient i
JOIN Outlet o ON i.outlet_id = o.outlet_id
LEFT JOIN (
    SELECT ingredient_id, SUM(used_quantity) AS used_30
    FROM vw_ingredient_usage
    WHERE order_day >= CURDATE() - INTERVAL 29 DAY
    GROUP BY ingredient_id
) u ON u.ingredient_id = i.ingredient_id;


-- 14. Daily orders, revenue and cancellations per outlet
CREATE VIEW vw_daily_outlet_sales AS
SELECT
    outlet_id,
    outlet_name,
    order_day,
    SUM(is_cancelled = 0) AS orders,
    SUM(IF(is_cancelled = 0, total_amount, 0)) AS revenue,
    SUM(is_cancelled = 1) AS cancelled,
    COUNT(*) AS total_orders
FROM vw_order_facts
GROUP BY outlet_id, outlet_name, order_day;


-- 15. Readable audit trail
CREATE VIEW vw_audit_log AS
SELECT
    audit_id,
    changed_at,
    changed_by,
    action,
    table_name,
    record_id,
    old_data,
    new_data
FROM AuditLog;


-- QUICK CHECKS
SELECT COUNT(*) AS sessions FROM vw_session_summary;
SELECT * FROM vw_menu_item_cost LIMIT 5;
SELECT supplier_name, score, grade FROM vw_supplier_performance;
