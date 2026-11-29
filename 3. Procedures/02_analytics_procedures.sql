USE MessMind;

-- =====================================================================
-- MESSMIND SMART INSIGHTS - STORED PROCEDURES
-- ---------------------------------------------------------------------
-- Every Smart Insights page of the web application is computed here.
-- The Flask application only calls these procedures and displays the
-- result sets.
--
-- Builder procedures (sp_build_*) fill TEMPORARY tables that other
-- procedures reuse, e.g. the efficiency index reuses the outlet metrics,
-- the waste scores and the demand forecast.
--
-- Run after: 4. Functions/02_analytics_functions.sql
--            6. Views/02_analytics_views.sql
-- Parameters: dates are DATE values; p_outlet NULL means "all outlets".
-- =====================================================================

DROP PROCEDURE IF EXISTS sp_build_forecast;
DROP PROCEDURE IF EXISTS sp_build_backtest;
DROP PROCEDURE IF EXISTS sp_demand_forecast;
DROP PROCEDURE IF EXISTS sp_forecast_model_comparison;
DROP PROCEDURE IF EXISTS sp_preparation_plan;
DROP PROCEDURE IF EXISTS sp_build_reorder;
DROP PROCEDURE IF EXISTS sp_reorder_suggestions;
DROP PROCEDURE IF EXISTS sp_ingredient_consumption;
DROP PROCEDURE IF EXISTS sp_build_waste_scores;
DROP PROCEDURE IF EXISTS sp_waste_reduction_score;
DROP PROCEDURE IF EXISTS sp_build_outlet_metrics;
DROP PROCEDURE IF EXISTS sp_outlet_scorecard;
DROP PROCEDURE IF EXISTS sp_efficiency_index;
DROP PROCEDURE IF EXISTS sp_purchase_analytics;
DROP PROCEDURE IF EXISTS sp_supplier_reliability;
DROP PROCEDURE IF EXISTS sp_peak_hours;
DROP PROCEDURE IF EXISTS sp_session_utilization;
DROP PROCEDURE IF EXISTS sp_customer_return_rate;
DROP PROCEDURE IF EXISTS sp_feedback_intelligence;
DROP PROCEDURE IF EXISTS sp_attendance_insights;
DROP PROCEDURE IF EXISTS sp_menu_popularity;
DROP PROCEDURE IF EXISTS sp_menu_decision_matrix;
DROP PROCEDURE IF EXISTS sp_build_anomalies;
DROP PROCEDURE IF EXISTS sp_detect_anomalies;

DELIMITER $$

-- =====================================================================
-- 1. DEMAND FORECAST
-- =====================================================================

-- Builds:
--   tmp_hist     one row per past session (last 120 days) numbered from the most recent (rn = 1)
--   tmp_hist2    a copy of tmp_hist (MySQL cannot join a temporary table to itself)
--   tmp_forecast one row per outlet x meal type with predictions and back-tested accuracy
--
-- Model: weighted moving average of the last 8 sessions (most recent weighs most)
--        x weekday factor (same-weekday mean / overall mean, limited to 0.7 - 1.4,
--        used when at least 2 same-weekday sessions exist).
--        Range = prediction +/- population standard deviation of the last 8 sessions.
CREATE PROCEDURE sp_build_forecast(IN p_target DATE, IN p_outlet INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_hist;
    DROP TEMPORARY TABLE IF EXISTS tmp_hist2;
    DROP TEMPORARY TABLE IF EXISTS tmp_long;
    DROP TEMPORARY TABLE IF EXISTS tmp_pred;
    DROP TEMPORARY TABLE IF EXISTS tmp_forecast;

    CREATE TEMPORARY TABLE tmp_hist AS
    SELECT
        session_id, outlet_id, outlet_name, meal_type_id, meal_name, service_date,
        meals, orders, attendance,
        ROW_NUMBER() OVER (PARTITION BY outlet_id, meal_type_id
                           ORDER BY service_date DESC, start_time DESC, session_id DESC) AS rn,
        COUNT(*) OVER (PARTITION BY outlet_id, meal_type_id) AS cnt
    FROM vw_session_summary
    WHERE service_date < CURDATE()
      AND service_date >= CURDATE() - INTERVAL 120 DAY
      AND session_status <> 'CANCELLED'
      AND (session_status = 'COMPLETED' OR orders > 0)
      AND (p_outlet IS NULL OR outlet_id = p_outlet);

    CREATE TEMPORARY TABLE tmp_hist2 AS SELECT * FROM tmp_hist;

    -- The same model is applied to three measures: meals (plates), orders and attendance
    CREATE TEMPORARY TABLE tmp_long (
        outlet_id INT, meal_type_id INT, service_date DATE, rn INT, cnt INT,
        metric VARCHAR(12), val DECIMAL(12,3)
    );
    INSERT INTO tmp_long SELECT outlet_id, meal_type_id, service_date, rn, cnt, 'meals', meals FROM tmp_hist;
    INSERT INTO tmp_long SELECT outlet_id, meal_type_id, service_date, rn, cnt, 'orders', orders FROM tmp_hist2;
    INSERT INTO tmp_long SELECT outlet_id, meal_type_id, service_date, rn, cnt, 'attendance', attendance FROM tmp_hist;

    CREATE TEMPORARY TABLE tmp_pred AS
    SELECT
        s.outlet_id, s.meal_type_id, s.metric, s.samples,
        s.wma * s.factor AS prediction,
        s.factor,
        IF(s.recent_n > 1, s.spread_raw, s.wma * s.factor * 0.25) AS spread,
        IF(s.overall_mean > 0,
           IF(s.recent_n > 1, s.spread_raw, s.wma * s.factor * 0.25) / s.overall_mean, 1) AS cv
    FROM (
        SELECT
            outlet_id, meal_type_id, metric,
            MAX(cnt) AS samples,
            SUM(CASE WHEN rn <= 8 THEN val * (LEAST(cnt, 8) + 1 - rn) END)
              / SUM(CASE WHEN rn <= 8 THEN LEAST(cnt, 8) + 1 - rn END) AS wma,
            AVG(val) AS overall_mean,
            STDDEV_POP(CASE WHEN rn <= 8 THEN val END) AS spread_raw,
            SUM(rn <= 8) AS recent_n,
            CASE WHEN SUM(WEEKDAY(service_date) = WEEKDAY(p_target)) >= 2 AND AVG(val) > 0
                 THEN fn_clamp(AVG(CASE WHEN WEEKDAY(service_date) = WEEKDAY(p_target) THEN val END)
                               / AVG(val), 0.7, 1.4)
                 ELSE 1 END AS factor
        FROM tmp_long
        GROUP BY outlet_id, meal_type_id, metric
    ) s;

    -- Back-test: predict each of the last 5 sessions from the sessions before it
    CALL sp_build_backtest(5);

    CREATE TEMPORARY TABLE tmp_forecast AS
    SELECT
        g.outlet_id, g.outlet_name, g.meal_type_id, g.meal_name,
        m.samples,
        ROUND(m.meals_pred, 1) AS meals_pred,
        ROUND(GREATEST(0, m.meals_pred - m.meals_spread), 1) AS meals_low,
        ROUND(m.meals_pred + m.meals_spread, 1) AS meals_high,
        ROUND(m.meals_factor, 2) AS weekday_factor,
        fn_forecast_confidence(m.samples, m.meals_cv) AS confidence,
        ROUND(m.orders_pred, 1) AS orders_pred,
        ROUND(m.attendance_pred, 1) AS attendance_pred,
        bt.accuracy,
        g.last_actual,
        g.last_date
    FROM (
        SELECT outlet_id, outlet_name, meal_type_id, meal_name,
               MAX(CASE WHEN rn = 1 THEN meals END) AS last_actual,
               MAX(CASE WHEN rn = 1 THEN service_date END) AS last_date
        FROM tmp_hist
        GROUP BY outlet_id, outlet_name, meal_type_id, meal_name
    ) g
    JOIN (
        -- one row per group: pivot of the three measures
        SELECT outlet_id, meal_type_id,
               MAX(CASE WHEN metric = 'meals' THEN samples END) AS samples,
               MAX(CASE WHEN metric = 'meals' THEN prediction END) AS meals_pred,
               MAX(CASE WHEN metric = 'meals' THEN spread END) AS meals_spread,
               MAX(CASE WHEN metric = 'meals' THEN factor END) AS meals_factor,
               MAX(CASE WHEN metric = 'meals' THEN cv END) AS meals_cv,
               MAX(CASE WHEN metric = 'orders' THEN prediction END) AS orders_pred,
               MAX(CASE WHEN metric = 'attendance' THEN prediction END) AS attendance_pred
        FROM tmp_pred
        GROUP BY outlet_id, meal_type_id
    ) m ON m.outlet_id = g.outlet_id AND m.meal_type_id = g.meal_type_id
    LEFT JOIN (
        SELECT outlet_id, meal_type_id,
               ROUND(fn_clamp(100 - AVG(ABS(wma * factor - actual) / actual) * 100, 0, 100), 1) AS accuracy
        FROM tmp_backtest
        WHERE actual > 0
        GROUP BY outlet_id, meal_type_id
    ) bt ON bt.outlet_id = g.outlet_id AND bt.meal_type_id = g.meal_type_id;
END$$


-- Builds tmp_backtest from tmp_hist / tmp_hist2: for each of the last p_tests sessions
-- (with at least 3 earlier sessions) the inputs of three models using only earlier sessions.
CREATE PROCEDURE sp_build_backtest(IN p_tests INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_backtest;

    CREATE TEMPORARY TABLE tmp_backtest AS
    SELECT
        b.outlet_id, b.meal_type_id, b.rn, b.actual, b.wma, b.avg7,
        CASE WHEN b.wd_n >= 2 AND b.mean_all > 0
             THEN fn_clamp(b.wd_mean / b.mean_all, 0.7, 1.4) ELSE 1 END AS factor
    FROM (
        SELECT
            t.outlet_id, t.meal_type_id, t.rn, t.meals AS actual,
            SUM(CASE WHEN p.rn - t.rn <= 8 THEN p.meals * (LEAST(t.cnt - t.rn, 8) + 1 - (p.rn - t.rn)) END)
              / SUM(CASE WHEN p.rn - t.rn <= 8 THEN LEAST(t.cnt - t.rn, 8) + 1 - (p.rn - t.rn) END) AS wma,
            AVG(CASE WHEN p.rn - t.rn <= 7 THEN p.meals END) AS avg7,
            AVG(p.meals) AS mean_all,
            AVG(CASE WHEN WEEKDAY(p.service_date) = WEEKDAY(t.service_date) THEN p.meals END) AS wd_mean,
            SUM(WEEKDAY(p.service_date) = WEEKDAY(t.service_date)) AS wd_n
        FROM tmp_hist t
        JOIN tmp_hist2 p
          ON p.outlet_id = t.outlet_id
         AND p.meal_type_id = t.meal_type_id
         AND p.rn > t.rn
        WHERE t.rn <= p_tests
          AND t.cnt - t.rn >= 3
        GROUP BY t.outlet_id, t.meal_type_id, t.rn, t.meals
    ) b;
END$$


-- Result 1: prediction per outlet x meal type (with any session already scheduled on the date)
-- Result 2: the last 14 sessions per group (for the trend chart)
CREATE PROCEDURE sp_demand_forecast(IN p_target DATE, IN p_outlet INT)
BEGIN
    CALL sp_build_forecast(p_target, p_outlet);

    SELECT
        f.*,
        ms.session_id AS scheduled_session_id,
        ms.start_time AS scheduled_start
    FROM tmp_forecast f
    LEFT JOIN MealSession ms
           ON ms.outlet_id = f.outlet_id
          AND ms.meal_type_id = f.meal_type_id
          AND ms.service_date = p_target
          AND COALESCE(ms.session_status, '') <> 'CANCELLED'
    ORDER BY f.outlet_name, f.meal_name;

    SELECT outlet_id, meal_type_id, service_date, meals, rn
    FROM tmp_hist
    WHERE rn <= 14
    ORDER BY outlet_id, meal_type_id, rn DESC;
END$$


-- Compares three forecasting models on the last 14 sessions of every outlet x meal type.
--   A: simple average of the previous 7 sessions
--   B: weighted moving average of the previous 8 sessions
--   C: weighted moving average x weekday factor  (the model used by MessMind)
-- Accuracy = 100 - mean absolute percentage error (MAPE).
CREATE PROCEDURE sp_forecast_model_comparison(IN p_outlet INT)
BEGIN
    CALL sp_build_forecast(CURDATE(), p_outlet);
    CALL sp_build_backtest(14);

    SELECT
        h.outlet_name,
        h.meal_name,
        COUNT(*) AS tested_sessions,
        ROUND(fn_clamp(100 - AVG(ABS(b.avg7 - b.actual) / b.actual) * 100, 0, 100), 1) AS simple_average,
        ROUND(fn_clamp(100 - AVG(ABS(b.wma - b.actual) / b.actual) * 100, 0, 100), 1) AS weighted_average,
        ROUND(fn_clamp(100 - AVG(ABS(b.wma * b.factor - b.actual) / b.actual) * 100, 0, 100), 1) AS weighted_weekday
    FROM tmp_backtest b
    JOIN (SELECT DISTINCT outlet_id, outlet_name, meal_type_id, meal_name FROM tmp_hist) h
      ON h.outlet_id = b.outlet_id AND h.meal_type_id = b.meal_type_id
    WHERE b.actual > 0
    GROUP BY h.outlet_name, h.meal_name
    ORDER BY h.outlet_name, h.meal_name;
END$$


-- =====================================================================
-- 2. MEAL PREPARATION PLANNER
-- Result 1: sessions on the date with predicted plates
-- Result 2: recommended quantity per item per session
-- Result 3: ingredient requirement vs stock
-- =====================================================================
CREATE PROCEDURE sp_preparation_plan(IN p_target DATE, IN p_outlet INT, IN p_buffer INT)
BEGIN
    DECLARE v_buffer INT DEFAULT IFNULL(p_buffer, 5);

    CALL sp_build_forecast(p_target, p_outlet);

    DROP TEMPORARY TABLE IF EXISTS tmp_plan_sessions;
    DROP TEMPORARY TABLE IF EXISTS tmp_plan_items;
    DROP TEMPORARY TABLE IF EXISTS tmp_plan_final;

    CREATE TEMPORARY TABLE tmp_plan_sessions AS
    SELECT
        ms.session_id, ms.outlet_id, o.outlet_name, ms.meal_type_id, mt.meal_name,
        ms.menu_id, m.menu_name, ms.start_time, ms.end_time,
        COALESCE(ms.session_status, 'SCHEDULED') AS session_status,
        IFNULL(f.meals_pred, 0) AS predicted_meals,
        IFNULL(f.confidence, 'No history') AS confidence,
        EXISTS (SELECT 1 FROM MenuDetails md WHERE md.menu_id = ms.menu_id) AS has_menu_items
    FROM MealSession ms
    JOIN Outlet o ON ms.outlet_id = o.outlet_id
    JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
    LEFT JOIN Menu m ON ms.menu_id = m.menu_id
    LEFT JOIN tmp_forecast f ON f.outlet_id = ms.outlet_id AND f.meal_type_id = ms.meal_type_id
    WHERE ms.service_date = p_target
      AND COALESCE(ms.session_status, '') <> 'CANCELLED'
      AND (p_outlet IS NULL OR ms.outlet_id = p_outlet);

    -- Candidate items: the session's menu when one is assigned, otherwise items with sales history.
    -- sold = quantity sold for the same outlet and meal type in the last 90 days.
    CREATE TEMPORARY TABLE tmp_plan_items AS
    SELECT
        s.session_id, s.outlet_id, s.meal_type_id, s.predicted_meals,
        mi.item_id, mi.item_name, mi.is_available,
        IFNULL(h.sold, 0) AS sold
    FROM tmp_plan_sessions s
    JOIN MenuItem mi ON mi.outlet_id = s.outlet_id
    LEFT JOIN (
        SELECT ms.outlet_id, ms.meal_type_id, x.item_id, SUM(x.quantity) AS sold
        FROM vw_item_sales x
        JOIN MealSession ms ON x.session_id = ms.session_id
        WHERE ms.service_date >= CURDATE() - INTERVAL 90 DAY
          AND ms.service_date < CURDATE()
        GROUP BY ms.outlet_id, ms.meal_type_id, x.item_id
    ) h ON h.outlet_id = s.outlet_id AND h.meal_type_id = s.meal_type_id AND h.item_id = mi.item_id
    WHERE (s.has_menu_items = 1
           AND mi.item_id IN (SELECT md.item_id FROM MenuDetails md WHERE md.menu_id = s.menu_id))
       OR (s.has_menu_items = 0 AND IFNULL(h.sold, 0) > 0);

    CREATE TEMPORARY TABLE tmp_plan_final AS
    SELECT
        x.session_id, x.outlet_id, x.item_id, x.item_name, x.is_available,
        ROUND(x.share * 100, 1) AS share,
        ROUND(x.predicted_meals * x.share, 1) AS expected,
        IF(x.predicted_meals * x.share > 0,
           CEIL(x.predicted_meals * x.share * (1 + v_buffer / 100)), 0) AS recommended,
        w.waste_rate AS historical_waste,
        ROUND(w.avg_prepared, 1) AS previous_prepared
    FROM (
        SELECT i.*,
               IF(SUM(i.sold) OVER (PARTITION BY i.session_id) > 0,
                  i.sold / SUM(i.sold) OVER (PARTITION BY i.session_id),
                  1 / COUNT(*) OVER (PARTITION BY i.session_id)) AS share
        FROM tmp_plan_items i
    ) x
    LEFT JOIN (
        SELECT ms.outlet_id, ms.meal_type_id, fw.item_id,
               fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS waste_rate,
               SUM(fw.prepared_quantity) / COUNT(DISTINCT fw.session_id) AS avg_prepared
        FROM FoodWaste fw
        JOIN MealSession ms ON fw.session_id = ms.session_id
        WHERE ms.service_date >= CURDATE() - INTERVAL 90 DAY
        GROUP BY ms.outlet_id, ms.meal_type_id, fw.item_id
    ) w ON w.outlet_id = x.outlet_id AND w.meal_type_id = x.meal_type_id AND w.item_id = x.item_id;

    SELECT * FROM tmp_plan_sessions ORDER BY outlet_name, start_time;

    SELECT
        f.*,
        CASE WHEN f.previous_prepared IS NULL THEN NULL
             ELSE ROUND(f.previous_prepared - f.recommended, 1) END AS saving
    FROM tmp_plan_final f
    ORDER BY f.session_id, f.recommended DESC;

    SELECT
        i.ingredient_id, i.ingredient_name, i.unit, o.outlet_name,
        i.stock_quantity AS stock,
        ROUND(SUM(f.recommended * mii.quantity_required), 3) AS required,
        ROUND(GREATEST(0, SUM(f.recommended * mii.quantity_required) - i.stock_quantity), 3) AS shortfall,
        IF(SUM(f.recommended * mii.quantity_required) > i.stock_quantity, 'SHORTFALL', 'OK') AS status
    FROM tmp_plan_final f
    JOIN MenuItemIngredient mii ON mii.item_id = f.item_id
    JOIN Ingredient i ON i.ingredient_id = mii.ingredient_id
    JOIN Outlet o ON o.outlet_id = i.outlet_id
    GROUP BY i.ingredient_id, i.ingredient_name, i.unit, o.outlet_name, i.stock_quantity
    ORDER BY status = 'OK', o.outlet_name, i.ingredient_name;
END$$


-- =====================================================================
-- 3. SMART REORDER SUGGESTIONS
-- =====================================================================

-- Builds tmp_reorder.
-- daily usage = ingredient used by non-cancelled orders in the last 30 days / 30
-- reorder point = reorder level + daily usage x lead time
-- order quantity tops stock up to reorder level + daily usage x (lead time + cover days)
CREATE PROCEDURE sp_build_reorder(IN p_outlet INT, IN p_lead INT, IN p_cover INT)
BEGIN
    DECLARE v_lead INT DEFAULT IFNULL(p_lead, 3);
    DECLARE v_cover INT DEFAULT IFNULL(p_cover, 7);

    DROP TEMPORARY TABLE IF EXISTS tmp_reorder;

    CREATE TEMPORARY TABLE tmp_reorder AS
    SELECT
        r.*,
        CASE WHEN r.priority = 'OK' THEN 0
             ELSE CEIL(GREATEST(0, r.target_stock - r.stock_quantity) * 10) / 10 END AS suggested_quantity
    FROM (
        SELECT
            s.ingredient_id, s.ingredient_name, s.unit, s.outlet_id, s.outlet_name,
            s.stock_quantity, s.reorder_level,
            s.used_last_30_days AS consumed_30,
            s.daily_usage, s.days_of_cover AS days_cover,
            ROUND(s.reorder_level + s.daily_usage * v_lead, 3) AS reorder_point,
            CASE WHEN s.daily_usage = 0 AND s.stock_quantity <= s.reorder_level
                 THEN s.reorder_level * 2
                 ELSE s.reorder_level + s.daily_usage * (v_lead + v_cover) END AS target_stock,
            CASE
                WHEN s.stock_quantity <= s.reorder_level
                  OR (s.days_of_cover IS NOT NULL AND s.days_of_cover <= v_lead) THEN 'CRITICAL'
                WHEN s.stock_quantity <= s.reorder_level + s.daily_usage * v_lead THEN 'HIGH'
                WHEN s.days_of_cover IS NOT NULL AND s.days_of_cover <= v_lead + v_cover THEN 'PLAN'
                ELSE 'OK'
            END AS priority,
            ps.supplier_name AS supplier,
            lp.unit_price
        FROM vw_ingredient_stock_status s
        LEFT JOIN vw_latest_ingredient_price lp ON lp.ingredient_id = s.ingredient_id
        LEFT JOIN (
            -- preferred supplier: most received purchases of the ingredient, then most recent
            SELECT ingredient_id, supplier_name
            FROM (
                SELECT pl.ingredient_id, pl.supplier_name,
                       ROW_NUMBER() OVER (PARTITION BY pl.ingredient_id
                                          ORDER BY COUNT(*) DESC, MAX(pl.purchase_date) DESC) AS pick
                FROM vw_purchase_lines pl
                WHERE pl.purchase_status = 'RECEIVED'
                GROUP BY pl.ingredient_id, pl.supplier_id, pl.supplier_name
            ) ranked
            WHERE pick = 1
        ) ps ON ps.ingredient_id = s.ingredient_id
        WHERE p_outlet IS NULL OR s.outlet_id = p_outlet
    ) r;
END$$


-- Result 1: one row per ingredient, most urgent first
CREATE PROCEDURE sp_reorder_suggestions(IN p_outlet INT, IN p_lead INT, IN p_cover INT)
BEGIN
    CALL sp_build_reorder(p_outlet, p_lead, p_cover);

    SELECT
        r.*,
        CASE WHEN r.suggested_quantity > 0 AND r.unit_price IS NOT NULL
             THEN ROUND(r.suggested_quantity * r.unit_price, 2) END AS estimated_cost
    FROM tmp_reorder r
    ORDER BY FIELD(r.priority, 'CRITICAL', 'HIGH', 'PLAN', 'OK'), r.outlet_name, r.ingredient_name;
END$$


-- =====================================================================
-- 4. INGREDIENT CONSUMPTION INSIGHTS
-- Result 1: per ingredient analytics   Result 2: daily usage of the top 5 ingredients
-- =====================================================================
CREATE PROCEDURE sp_ingredient_consumption(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DECLARE v_days INT DEFAULT DATEDIFF(p_end, p_start) + 1;
    DECLARE v_prev_start DATE DEFAULT p_start - INTERVAL (DATEDIFF(p_end, p_start) + 1) DAY;
    DECLARE v_prev_end DATE DEFAULT p_start - INTERVAL 1 DAY;

    DROP TEMPORARY TABLE IF EXISTS tmp_consumption;

    CREATE TEMPORARY TABLE tmp_consumption AS
    SELECT
        i.ingredient_id, i.ingredient_name, i.unit, i.stock_quantity, i.reorder_level, o.outlet_name,
        ROUND(IFNULL(cur.used, 0), 3) AS consumed,
        ROUND(IFNULL(prev.used, 0), 3) AS previous,
        CASE WHEN IFNULL(prev.used, 0) > 0
             THEN ROUND((IFNULL(cur.used, 0) - prev.used) / prev.used * 100, 1) END AS change_pct,
        ROUND(IFNULL(cur.used, 0) / v_days, 3) AS daily,
        ROUND(IFNULL(w.wasted, 0), 3) AS wasted,
        fn_pct(IFNULL(w.wasted, 0), IFNULL(cur.used, 0) + IFNULL(w.wasted, 0)) AS waste_share,
        ROUND(IFNULL(pu.purchased, 0), 3) AS purchased,
        ROUND(IFNULL(pu.spend, 0), 2) AS spend,
        drv.item_name AS driver,
        CASE WHEN IFNULL(cur.used, 0) > 0
             THEN ROUND(i.stock_quantity / (cur.used / v_days), 1) END AS stock_days
    FROM Ingredient i
    JOIN Outlet o ON i.outlet_id = o.outlet_id
    LEFT JOIN (SELECT ingredient_id, SUM(used_quantity) AS used FROM vw_ingredient_usage
               WHERE order_day BETWEEN p_start AND p_end GROUP BY ingredient_id) cur
           ON cur.ingredient_id = i.ingredient_id
    LEFT JOIN (SELECT ingredient_id, SUM(used_quantity) AS used FROM vw_ingredient_usage
               WHERE order_day BETWEEN v_prev_start AND v_prev_end GROUP BY ingredient_id) prev
           ON prev.ingredient_id = i.ingredient_id
    LEFT JOIN (SELECT mii.ingredient_id, SUM(fw.wasted_quantity * mii.quantity_required) AS wasted
               FROM FoodWaste fw
               JOIN MealSession ms ON fw.session_id = ms.session_id
               JOIN MenuItemIngredient mii ON fw.item_id = mii.item_id
               WHERE ms.service_date BETWEEN p_start AND p_end
               GROUP BY mii.ingredient_id) w
           ON w.ingredient_id = i.ingredient_id
    LEFT JOIN (SELECT ingredient_id, SUM(quantity) AS purchased, SUM(line_amount) AS spend
               FROM vw_purchase_lines
               WHERE purchase_status = 'RECEIVED' AND purchase_date BETWEEN p_start AND p_end
               GROUP BY ingredient_id) pu
           ON pu.ingredient_id = i.ingredient_id
    LEFT JOIN (SELECT ingredient_id, item_name
               FROM (SELECT ingredient_id, item_name,
                            ROW_NUMBER() OVER (PARTITION BY ingredient_id ORDER BY SUM(used_quantity) DESC) AS pick
                     FROM vw_ingredient_usage
                     WHERE order_day BETWEEN p_start AND p_end
                     GROUP BY ingredient_id, item_name) d
               WHERE pick = 1) drv
           ON drv.ingredient_id = i.ingredient_id
    WHERE p_outlet IS NULL OR i.outlet_id = p_outlet;

    SELECT * FROM tmp_consumption ORDER BY consumed DESC, ingredient_name;

    SELECT u.ingredient_id, u.order_day, ROUND(SUM(u.used_quantity), 3) AS consumed
    FROM vw_ingredient_usage u
    JOIN (SELECT ingredient_id FROM tmp_consumption WHERE consumed > 0
          ORDER BY consumed DESC LIMIT 5) top5 ON top5.ingredient_id = u.ingredient_id
    WHERE u.order_day BETWEEN p_start AND p_end
    GROUP BY u.ingredient_id, u.order_day
    ORDER BY u.ingredient_id, u.order_day;
END$$


-- =====================================================================
-- 5. WASTE REDUCTION SCORE
-- =====================================================================

-- Builds tmp_waste_scores: waste % this period vs the previous period of equal length
CREATE PROCEDURE sp_build_waste_scores(IN p_start DATE, IN p_end DATE)
BEGIN
    DECLARE v_prev_start DATE DEFAULT p_start - INTERVAL (DATEDIFF(p_end, p_start) + 1) DAY;
    DECLARE v_prev_end DATE DEFAULT p_start - INTERVAL 1 DAY;

    DROP TEMPORARY TABLE IF EXISTS tmp_waste_scores;

    CREATE TEMPORARY TABLE tmp_waste_scores AS
    SELECT
        c.outlet_id,
        c.prepared, c.wasted,
        c.percentage,
        p.percentage AS previous_percentage,
        CASE WHEN p.percentage IS NOT NULL THEN ROUND(c.percentage - p.percentage, 2) END AS change_pts,
        fn_waste_score(c.percentage, p.percentage) AS score,
        ROUND(fn_clamp(100 - c.percentage * 2.5, 0, 100), 1) AS efficiency,
        ROUND(IF(p.percentage IS NULL, 50, fn_clamp(50 + (p.percentage - c.percentage) * 5, 0, 100)), 1) AS trend,
        fn_grade(fn_waste_score(c.percentage, p.percentage)) AS grade
    FROM (
        SELECT ms.outlet_id,
               SUM(fw.prepared_quantity) AS prepared,
               SUM(fw.wasted_quantity) AS wasted,
               fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS percentage
        FROM FoodWaste fw
        JOIN MealSession ms ON fw.session_id = ms.session_id
        WHERE ms.service_date BETWEEN p_start AND p_end
        GROUP BY ms.outlet_id
        HAVING SUM(fw.prepared_quantity) > 0
    ) c
    LEFT JOIN (
        SELECT ms.outlet_id,
               fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS percentage
        FROM FoodWaste fw
        JOIN MealSession ms ON fw.session_id = ms.session_id
        WHERE ms.service_date BETWEEN v_prev_start AND v_prev_end
        GROUP BY ms.outlet_id
        HAVING SUM(fw.prepared_quantity) > 0
    ) p ON p.outlet_id = c.outlet_id;
END$$


-- Result 1: score per outlet (all outlets)  Result 2: top 3 waste items per outlet
-- Result 3: weekly waste % per outlet
CREATE PROCEDURE sp_waste_reduction_score(IN p_start DATE, IN p_end DATE)
BEGIN
    CALL sp_build_waste_scores(p_start, p_end);

    SELECT o.outlet_id, o.outlet_name, w.*
    FROM Outlet o
    LEFT JOIN tmp_waste_scores w ON w.outlet_id = o.outlet_id
    ORDER BY w.score IS NULL, w.score DESC, o.outlet_name;

    SELECT outlet_id, item_name, wasted, percentage
    FROM (
        SELECT ms.outlet_id,
               COALESCE(mi.item_name, 'Unmapped item') AS item_name,
               SUM(fw.wasted_quantity) AS wasted,
               fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS percentage,
               ROW_NUMBER() OVER (PARTITION BY ms.outlet_id ORDER BY SUM(fw.wasted_quantity) DESC) AS pick
        FROM FoodWaste fw
        JOIN MealSession ms ON fw.session_id = ms.session_id
        LEFT JOIN MenuItem mi ON fw.item_id = mi.item_id
        WHERE ms.service_date BETWEEN p_start AND p_end
        GROUP BY ms.outlet_id, mi.item_name
        HAVING SUM(fw.wasted_quantity) > 0
    ) ranked
    WHERE pick <= 3
    ORDER BY outlet_id, pick;

    SELECT ms.outlet_id, o.outlet_name,
           DATE_SUB(ms.service_date, INTERVAL WEEKDAY(ms.service_date) DAY) AS week_start,
           fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS percentage
    FROM FoodWaste fw
    JOIN MealSession ms ON fw.session_id = ms.session_id
    JOIN Outlet o ON ms.outlet_id = o.outlet_id
    WHERE ms.service_date BETWEEN p_start AND p_end
    GROUP BY ms.outlet_id, o.outlet_name, week_start
    ORDER BY week_start, o.outlet_name;
END$$


-- =====================================================================
-- 6. OUTLET PERFORMANCE SCORECARD and 7. EFFICIENCY INDEX
-- =====================================================================

-- Builds tmp_outlet_metrics: every raw metric per outlet for the period
CREATE PROCEDURE sp_build_outlet_metrics(IN p_start DATE, IN p_end DATE)
BEGIN
    CALL sp_build_waste_scores(p_start, p_end);

    DROP TEMPORARY TABLE IF EXISTS tmp_outlet_metrics;

    CREATE TEMPORARY TABLE tmp_outlet_metrics AS
    SELECT
        o.outlet_id, o.outlet_name, o.city,
        IFNULL(s.orders, 0) AS orders,
        IFNULL(s.total_orders, 0) AS total_orders,
        IFNULL(s.cancelled, 0) AS cancelled,
        IFNULL(s.completed, 0) AS completed,
        ROUND(IFNULL(s.revenue, 0), 2) AS revenue,
        CASE WHEN IFNULL(s.orders, 0) > 0 THEN ROUND(s.revenue / s.orders, 2) ELSE 0 END AS aov,
        IFNULL(s.customers, 0) AS customers,
        fn_pct(s.cancelled, s.total_orders) AS cancel_rate,
        CASE WHEN IFNULL(s.total_orders, 0) > 0
             THEN ROUND(100 - fn_pct(s.cancelled, s.total_orders), 1) END AS fulfilment,
        w.percentage AS waste_pct,
        w.score AS waste_score,
        IFNULL(inv.total, 0) AS ingredients,
        IFNULL(inv.low, 0) AS low_stock,
        CASE WHEN IFNULL(inv.total, 0) > 0
             THEN ROUND(100 - fn_pct(inv.low, inv.total), 1) END AS inventory_health,
        IFNULL(fb.reviews, 0) AS reviews,
        ROUND(fb.rating, 2) AS rating,
        att.attendance_rate,
        fu.food_utilization
    FROM Outlet o
    LEFT JOIN (
        SELECT outlet_id,
               SUM(is_cancelled = 0) AS orders,
               COUNT(*) AS total_orders,
               SUM(is_cancelled = 1) AS cancelled,
               SUM(order_status = 'COMPLETED') AS completed,
               SUM(IF(is_cancelled = 0, total_amount, 0)) AS revenue,
               COUNT(DISTINCT customer_id) AS customers
        FROM vw_order_facts
        WHERE order_day BETWEEN p_start AND p_end
        GROUP BY outlet_id
    ) s ON s.outlet_id = o.outlet_id
    LEFT JOIN tmp_waste_scores w ON w.outlet_id = o.outlet_id
    LEFT JOIN (
        SELECT outlet_id, COUNT(*) AS total, SUM(stock_quantity <= reorder_level) AS low
        FROM Ingredient GROUP BY outlet_id
    ) inv ON inv.outlet_id = o.outlet_id
    LEFT JOIN (
        SELECT c.outlet_id, COUNT(*) AS reviews, AVG(f.rating) AS rating
        FROM Feedback f JOIN Customer c ON f.customer_id = c.customer_id
        WHERE DATE(f.feedback_date) BETWEEN p_start AND p_end
        GROUP BY c.outlet_id
    ) fb ON fb.outlet_id = o.outlet_id
    LEFT JOIN (
        SELECT outlet_id, fn_pct(SUM(credit), COUNT(*)) AS attendance_rate
        FROM vw_staff_attendance_detail
        WHERE attendance_date BETWEEN p_start AND p_end
        GROUP BY outlet_id
    ) att ON att.outlet_id = o.outlet_id
    LEFT JOIN (
        SELECT ms.outlet_id, fn_pct(SUM(fw.consumed_quantity), SUM(fw.prepared_quantity)) AS food_utilization
        FROM FoodWaste fw JOIN MealSession ms ON fw.session_id = ms.session_id
        WHERE ms.service_date BETWEEN p_start AND p_end
        GROUP BY ms.outlet_id
    ) fu ON fu.outlet_id = o.outlet_id;
END$$


-- Weights: revenue 20, orders 15, fulfilment 15, waste 20, inventory 10,
--          satisfaction 15, staff attendance 5. Missing components are skipped
--          and the remaining weights re-balanced.
CREATE PROCEDURE sp_outlet_scorecard(IN p_start DATE, IN p_end DATE)
BEGIN
    CALL sp_build_outlet_metrics(p_start, p_end);

    SELECT
        z.*,
        fn_grade(z.overall) AS grade,
        CASE WHEN z.overall IS NULL THEN NULL
             ELSE RANK() OVER (ORDER BY z.overall IS NULL, z.overall DESC) END AS outlet_rank,
        CASE GREATEST(IFNULL(z.revenue_score, -1), IFNULL(z.orders_score, -1), IFNULL(z.fulfilment, -1),
                      IFNULL(z.waste_score, -1), IFNULL(z.inventory_health, -1),
                      IFNULL(z.satisfaction, -1), IFNULL(z.attendance_rate, -1))
            WHEN -1 THEN NULL
            WHEN z.revenue_score THEN 'Revenue' WHEN z.orders_score THEN 'Order volume'
            WHEN z.fulfilment THEN 'Order fulfilment' WHEN z.waste_score THEN 'Waste reduction'
            WHEN z.inventory_health THEN 'Inventory health' WHEN z.satisfaction THEN 'Customer satisfaction'
            ELSE 'Staff attendance' END AS strength,
        CASE LEAST(IFNULL(z.revenue_score, 999), IFNULL(z.orders_score, 999), IFNULL(z.fulfilment, 999),
                   IFNULL(z.waste_score, 999), IFNULL(z.inventory_health, 999),
                   IFNULL(z.satisfaction, 999), IFNULL(z.attendance_rate, 999))
            WHEN 999 THEN NULL
            WHEN z.revenue_score THEN 'Revenue' WHEN z.orders_score THEN 'Order volume'
            WHEN z.fulfilment THEN 'Order fulfilment' WHEN z.waste_score THEN 'Waste reduction'
            WHEN z.inventory_health THEN 'Inventory health' WHEN z.satisfaction THEN 'Customer satisfaction'
            ELSE 'Staff attendance' END AS focus
    FROM (
        SELECT
            y.*,
            ROUND(
                (IFNULL(y.revenue_score, 0) * 20 + IFNULL(y.orders_score, 0) * 15
                 + IFNULL(y.fulfilment, 0) * 15 + IFNULL(y.waste_score, 0) * 20
                 + IFNULL(y.inventory_health, 0) * 10 + IFNULL(y.satisfaction, 0) * 15
                 + IFNULL(y.attendance_rate, 0) * 5)
                / NULLIF((y.revenue_score IS NOT NULL) * 20 + (y.orders_score IS NOT NULL) * 15
                         + (y.fulfilment IS NOT NULL) * 15 + (y.waste_score IS NOT NULL) * 20
                         + (y.inventory_health IS NOT NULL) * 10 + (y.satisfaction IS NOT NULL) * 15
                         + (y.attendance_rate IS NOT NULL) * 5, 0), 1) AS overall
        FROM (
            SELECT
                m.*,
                CASE WHEN MAX(m.revenue) OVER () > 0
                     THEN ROUND(m.revenue / MAX(m.revenue) OVER () * 100, 1) END AS revenue_score,
                CASE WHEN MAX(m.orders) OVER () > 0
                     THEN ROUND(m.orders / MAX(m.orders) OVER () * 100, 1) END AS orders_score,
                CASE WHEN m.rating IS NOT NULL THEN ROUND(m.rating / 5 * 100, 1) END AS satisfaction
            FROM tmp_outlet_metrics m
        ) y
    ) z
    ORDER BY z.overall IS NULL, z.overall DESC;
END$$


-- MessMind Efficiency Index (0 - 100)
-- waste 25, satisfaction 20, fulfilment 15, inventory 15, attendance 15, forecast accuracy 10
-- Result 1: per outlet   Result 2: organisation-wide (average of each component)
CREATE PROCEDURE sp_efficiency_index(IN p_start DATE, IN p_end DATE)
BEGIN
    CALL sp_build_outlet_metrics(p_start, p_end);
    CALL sp_build_forecast(CURDATE() + INTERVAL 1 DAY, NULL);

    DROP TEMPORARY TABLE IF EXISTS tmp_efficiency;

    CREATE TEMPORARY TABLE tmp_efficiency AS
    SELECT
        c.*,
        ROUND(
            (IFNULL(c.waste, 0) * 25 + IFNULL(c.satisfaction, 0) * 20 + IFNULL(c.fulfilment, 0) * 15
             + IFNULL(c.inventory, 0) * 15 + IFNULL(c.attendance, 0) * 15 + IFNULL(c.forecast, 0) * 10)
            / NULLIF((c.waste IS NOT NULL) * 25 + (c.satisfaction IS NOT NULL) * 20
                     + (c.fulfilment IS NOT NULL) * 15 + (c.inventory IS NOT NULL) * 15
                     + (c.attendance IS NOT NULL) * 15 + (c.forecast IS NOT NULL) * 10, 0), 1) AS efficiency_index,
        (c.waste IS NOT NULL) * 25 + (c.satisfaction IS NOT NULL) * 20 + (c.fulfilment IS NOT NULL) * 15
          + (c.inventory IS NOT NULL) * 15 + (c.attendance IS NOT NULL) * 15 + (c.forecast IS NOT NULL) * 10 AS coverage
    FROM (
        SELECT
            m.outlet_id, m.outlet_name, m.city,
            m.waste_score AS waste,
            CASE WHEN m.rating IS NOT NULL THEN ROUND(m.rating / 5 * 100, 1) END AS satisfaction,
            m.fulfilment,
            m.inventory_health AS inventory,
            m.attendance_rate AS attendance,
            fa.forecast
        FROM tmp_outlet_metrics m
        LEFT JOIN (SELECT outlet_id, ROUND(AVG(accuracy), 1) AS forecast
                   FROM tmp_forecast WHERE accuracy IS NOT NULL GROUP BY outlet_id) fa
               ON fa.outlet_id = m.outlet_id
    ) c;

    SELECT e.*, fn_grade(e.efficiency_index) AS grade
    FROM tmp_efficiency e
    ORDER BY e.efficiency_index IS NULL, e.efficiency_index DESC;

    SELECT
        ROUND(AVG(waste), 1) AS waste,
        ROUND(AVG(satisfaction), 1) AS satisfaction,
        ROUND(AVG(fulfilment), 1) AS fulfilment,
        ROUND(AVG(inventory), 1) AS inventory,
        ROUND(AVG(attendance), 1) AS attendance,
        ROUND(AVG(forecast), 1) AS forecast
    FROM tmp_efficiency;
END$$


-- =====================================================================
-- 8. PURCHASE SPENDING ANALYTICS
-- Result 1 summary, 2 status, 3 supplier, 4 outlet, 5 ingredient, 6 trend
-- =====================================================================
CREATE PROCEDURE sp_purchase_analytics(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DECLARE v_prev_start DATE DEFAULT p_start - INTERVAL (DATEDIFF(p_end, p_start) + 1) DAY;
    DECLARE v_prev_end DATE DEFAULT p_start - INTERVAL 1 DAY;
    DECLARE v_spend DECIMAL(14,2) DEFAULT 0;
    DECLARE v_previous DECIMAL(14,2) DEFAULT 0;
    DECLARE v_monthly BOOLEAN DEFAULT DATEDIFF(p_end, p_start) > 62;
    DECLARE v_count INT DEFAULT 0;

    DROP TEMPORARY TABLE IF EXISTS tmp_purchases;
    CREATE TEMPORARY TABLE tmp_purchases AS
    SELECT p.purchase_id, p.purchase_date, p.total_amount,
           UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) AS status,
           s.supplier_name, o.outlet_name
    FROM Purchase p
    JOIN Supplier s ON p.supplier_id = s.supplier_id
    JOIN Outlet o ON p.outlet_id = o.outlet_id
    WHERE p.purchase_date BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR p.outlet_id = p_outlet);

    SELECT IFNULL(SUM(total_amount), 0), COUNT(*) INTO v_spend, v_count
    FROM tmp_purchases WHERE status = 'RECEIVED';

    SELECT IFNULL(SUM(total_amount), 0) INTO v_previous
    FROM Purchase
    WHERE UPPER(TRIM(purchase_status)) = 'RECEIVED'
      AND purchase_date BETWEEN v_prev_start AND v_prev_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet);

    SELECT
        v_spend AS spend,
        v_count AS purchases,
        ROUND(v_spend / NULLIF(v_count, 0), 2) AS average,
        v_previous AS previous,
        CASE WHEN v_previous > 0 THEN ROUND((v_spend - v_previous) / v_previous * 100, 1) END AS change_pct,
        IF(v_monthly, 'Month', 'Week starting') AS trend_unit;

    SELECT status, COUNT(*) AS count, ROUND(SUM(total_amount), 2) AS amount
    FROM tmp_purchases GROUP BY status ORDER BY amount DESC;

    SELECT supplier_name AS name, COUNT(*) AS count, ROUND(SUM(total_amount), 2) AS amount,
           fn_pct(SUM(total_amount), v_spend) AS share
    FROM tmp_purchases WHERE status = 'RECEIVED'
    GROUP BY supplier_name ORDER BY amount DESC;

    SELECT outlet_name AS name, COUNT(*) AS count, ROUND(SUM(total_amount), 2) AS amount,
           fn_pct(SUM(total_amount), v_spend) AS share
    FROM tmp_purchases WHERE status = 'RECEIVED'
    GROUP BY outlet_name ORDER BY amount DESC;

    SELECT
        ingredient_name, unit, outlet_name,
        ROUND(SUM(quantity), 3) AS quantity,
        ROUND(SUM(line_amount), 2) AS amount,
        ROUND(SUM(line_amount) / NULLIF(SUM(quantity), 0), 2) AS avg_price,
        MIN(unit_price) AS min_price,
        MAX(unit_price) AS max_price,
        ROUND((MAX(last_price) - MAX(first_price)) / NULLIF(MAX(first_price), 0) * 100, 1) AS price_change,
        fn_pct(SUM(line_amount), v_spend) AS share
    FROM (
        SELECT pl.*,
               FIRST_VALUE(unit_price) OVER w AS first_price,
               LAST_VALUE(unit_price) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING) AS last_price
        FROM vw_purchase_lines pl
        WHERE pl.purchase_status = 'RECEIVED'
          AND pl.purchase_date BETWEEN p_start AND p_end
          AND (p_outlet IS NULL OR pl.outlet_id = p_outlet)
        WINDOW w AS (PARTITION BY pl.ingredient_id ORDER BY pl.purchase_date, pl.purchase_id)
    ) x
    GROUP BY ingredient_id, ingredient_name, unit, outlet_name
    ORDER BY amount DESC;

    SELECT
        IF(v_monthly, DATE_FORMAT(purchase_date, '%Y-%m'),
           DATE_FORMAT(DATE_SUB(purchase_date, INTERVAL WEEKDAY(purchase_date) DAY), '%Y-%m-%d')) AS period,
        ROUND(SUM(total_amount), 2) AS amount
    FROM tmp_purchases
    WHERE status = 'RECEIVED'
    GROUP BY period
    ORDER BY period;
END$$


-- =====================================================================
-- 9. SUPPLIER RELIABILITY SCORE
-- =====================================================================
CREATE PROCEDURE sp_supplier_reliability()
BEGIN
    SELECT
        sp.*,
        CASE
            WHEN sp.score IS NULL THEN 'No purchase history yet.'
            WHEN sp.score >= 85 THEN 'Highly reliable. Preferred supplier.'
            WHEN sp.score >= 70 THEN 'Reliable. Continue and monitor.'
            WHEN sp.score >= 55 THEN 'Inconsistent. Agree delivery and price terms.'
            ELSE 'Unreliable. Look for an alternative supplier.'
        END AS recommendation
    FROM vw_supplier_performance sp
    ORDER BY sp.score IS NULL, sp.score DESC, sp.supplier_name;
END$$


-- =====================================================================
-- 10. PEAK HOUR ANALYZER
-- Result 1 by hour, 2 weekday x hour heatmap, 3 peak per outlet, 4 peak per meal
-- =====================================================================
CREATE PROCEDURE sp_peak_hours(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DECLARE v_days INT DEFAULT DATEDIFF(p_end, p_start) + 1;

    DROP TEMPORARY TABLE IF EXISTS tmp_peak_orders;
    CREATE TEMPORARY TABLE tmp_peak_orders AS
    SELECT f.order_id, f.outlet_id, f.outlet_name, f.order_hour, f.order_weekday, f.total_amount, f.session_id
    FROM vw_order_facts f
    WHERE f.is_cancelled = 0
      AND f.order_day BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR f.outlet_id = p_outlet);

    SELECT
        h.*,
        ROUND(h.orders / v_days, 1) AS per_day,
        fn_pct(h.orders, SUM(h.orders) OVER ()) AS share,
        CASE WHEN h.orders >= AVG(h.orders) OVER () * 1.5 THEN 'PEAK'
             WHEN h.orders >= AVG(h.orders) OVER () THEN 'BUSY'
             ELSE 'QUIET' END AS level
    FROM (
        SELECT order_hour AS hour, COUNT(*) AS orders, ROUND(SUM(total_amount), 2) AS revenue
        FROM tmp_peak_orders GROUP BY order_hour
    ) h
    ORDER BY h.hour;

    SELECT order_weekday AS weekday, order_hour AS hour, COUNT(*) AS orders
    FROM tmp_peak_orders GROUP BY order_weekday, order_hour;

    SELECT outlet_name, hour, orders, share
    FROM (
        SELECT outlet_name, order_hour AS hour, COUNT(*) AS orders,
               fn_pct(COUNT(*), SUM(COUNT(*)) OVER (PARTITION BY outlet_id)) AS share,
               ROW_NUMBER() OVER (PARTITION BY outlet_id ORDER BY COUNT(*) DESC, order_hour) AS pick
        FROM tmp_peak_orders GROUP BY outlet_id, outlet_name, order_hour
    ) r
    WHERE pick = 1
    ORDER BY outlet_name;

    SELECT meal_name, hour, orders
    FROM (
        SELECT mt.meal_name, t.order_hour AS hour, COUNT(*) AS orders,
               ROW_NUMBER() OVER (PARTITION BY mt.meal_name ORDER BY COUNT(*) DESC, t.order_hour) AS pick
        FROM tmp_peak_orders t
        JOIN MealSession ms ON t.session_id = ms.session_id
        JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
        GROUP BY mt.meal_name, t.order_hour
    ) r
    WHERE pick = 1
    ORDER BY meal_name;
END$$


-- =====================================================================
-- 11. MEAL SESSION UTILIZATION
-- Result 1 summary per outlet x meal, Result 2 latest 100 sessions
-- utilization = average of attendance rate and food utilization (consumed / prepared)
-- =====================================================================
CREATE PROCEDURE sp_session_utilization(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_sessions;
    CREATE TEMPORARY TABLE tmp_sessions AS
    SELECT
        s.*,
        CASE WHEN s.duration_hours > 0 THEN ROUND(s.orders / s.duration_hours, 1) END AS orders_per_hour,
        CASE WHEN s.registered > 0 THEN fn_pct(s.attendance, s.registered) END AS attendance_rate,
        CASE WHEN s.prepared > 0 THEN fn_pct(s.consumed, s.prepared) END AS food_utilization,
        s.service_date < CURDATE() AS is_past
    FROM vw_session_summary s
    WHERE s.service_date BETWEEN p_start AND p_end
      AND s.session_status <> 'CANCELLED'
      AND (p_outlet IS NULL OR s.outlet_id = p_outlet);

    SELECT
        g.*,
        CASE
            WHEN g.utilization IS NULL THEN 'Record attendance and food quantities to measure utilization.'
            WHEN g.utilization >= 80 THEN 'Well utilised. Keep capacity and timing unchanged.'
            WHEN g.utilization >= 60 THEN 'Moderate use. Tighten preparation quantities.'
            ELSE 'Under-used. Consider shorter timing, a merged session or reduced preparation.'
        END AS advice
    FROM (
        SELECT
            outlet_name, meal_name,
            COUNT(*) AS sessions,
            SUM(orders) AS orders,
            ROUND(AVG(orders), 1) AS avg_orders,
            ROUND(AVG(revenue), 2) AS avg_revenue,
            ROUND(AVG(attendance_rate), 1) AS attendance_rate,
            ROUND(AVG(food_utilization), 1) AS food_utilization,
            ROUND(AVG(orders_per_hour), 1) AS orders_per_hour,
            SUM(orders = 0 AND attendance = 0) AS empty_sessions,
            CASE
                WHEN AVG(attendance_rate) IS NOT NULL AND AVG(food_utilization) IS NOT NULL
                     THEN ROUND((AVG(attendance_rate) + AVG(food_utilization)) / 2, 1)
                ELSE ROUND(COALESCE(AVG(attendance_rate), AVG(food_utilization)), 1)
            END AS utilization
        FROM tmp_sessions
        WHERE is_past = 1
        GROUP BY outlet_name, meal_name
    ) g
    ORDER BY g.utilization IS NULL, g.utilization;

    SELECT * FROM tmp_sessions ORDER BY service_date DESC, start_time DESC LIMIT 100;
END$$


-- =====================================================================
-- 12. CUSTOMER RETURN RATE
-- returning customer = orders on 2+ different days in the period
-- Results: 1 summary, 2 by outlet, 3 by type, 4 loyal, 5 lapsed, 6 weekly new vs returning
-- =====================================================================
CREATE PROCEDURE sp_customer_return_rate(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_customer_period;
    DROP TEMPORARY TABLE IF EXISTS tmp_customer_period2;

    CREATE TEMPORARY TABLE tmp_customer_period AS
    SELECT
        v.customer_id, v.customer_name, v.customer_type, v.outlet_name,
        COUNT(f.order_id) AS orders,
        COUNT(DISTINCT f.order_day) AS visit_days,
        ROUND(SUM(f.total_amount), 2) AS spend,
        MIN(f.order_day) AS first_in_period,
        MAX(f.order_day) AS last_in_period,
        v.first_order_day AS first_ever,
        v.last_order_day AS last_ever,
        v.first_order_day >= p_start AS is_new,
        COUNT(DISTINCT f.order_day) >= 2 AS is_returning,
        CASE WHEN COUNT(DISTINCT f.order_day) >= 2
             THEN ROUND(DATEDIFF(MAX(f.order_day), MIN(f.order_day)) / (COUNT(DISTINCT f.order_day) - 1), 1)
        END AS avg_gap
    FROM vw_customer_visit_summary v
    JOIN vw_order_facts f ON f.customer_id = v.customer_id AND f.is_cancelled = 0
    WHERE f.order_day BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR f.outlet_id = p_outlet)
    GROUP BY v.customer_id, v.customer_name, v.customer_type, v.outlet_name, v.first_order_day, v.last_order_day;

    CREATE TEMPORARY TABLE tmp_customer_period2 AS SELECT * FROM tmp_customer_period;

    SELECT
        COUNT(*) AS active,
        SUM(is_returning) AS returning_customers,
        fn_pct(SUM(is_returning), COUNT(*)) AS rate,
        SUM(is_new) AS new_customers,
        ROUND(AVG(orders), 1) AS avg_orders,
        ROUND(AVG(avg_gap), 1) AS avg_gap,
        (SELECT COUNT(*) FROM vw_order_facts
          WHERE is_cancelled = 0 AND customer_id IS NULL
            AND order_day BETWEEN p_start AND p_end
            AND (p_outlet IS NULL OR outlet_id = p_outlet)) AS walk_in
    FROM tmp_customer_period;

    SELECT outlet_name AS name, COUNT(*) AS active, SUM(is_returning) AS returning_customers,
           fn_pct(SUM(is_returning), COUNT(*)) AS rate, ROUND(AVG(orders), 1) AS avg_orders
    FROM tmp_customer_period2 GROUP BY outlet_name ORDER BY rate DESC;

    SELECT customer_type AS name, COUNT(*) AS active, SUM(is_returning) AS returning_customers,
           fn_pct(SUM(is_returning), COUNT(*)) AS rate, ROUND(AVG(orders), 1) AS avg_orders
    FROM tmp_customer_period GROUP BY customer_type ORDER BY rate DESC;

    SELECT * FROM tmp_customer_period2 ORDER BY visit_days DESC, spend DESC LIMIT 10;

    SELECT * FROM tmp_customer_period
    WHERE orders >= 3 AND last_ever < p_end - INTERVAL 21 DAY
    ORDER BY last_ever LIMIT 10;

    SELECT
        DATE_SUB(f.order_day, INTERVAL WEEKDAY(f.order_day) DAY) AS week_start,
        COUNT(DISTINCT CASE WHEN v.first_order_day >= DATE_SUB(f.order_day, INTERVAL WEEKDAY(f.order_day) DAY)
                            THEN f.customer_id END) AS new_customers,
        COUNT(DISTINCT CASE WHEN v.first_order_day < DATE_SUB(f.order_day, INTERVAL WEEKDAY(f.order_day) DAY)
                            THEN f.customer_id END) AS returning_customers
    FROM vw_order_facts f
    JOIN vw_customer_visit_summary v ON v.customer_id = f.customer_id
    WHERE f.is_cancelled = 0
      AND f.order_day BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR f.outlet_id = p_outlet)
    GROUP BY week_start
    ORDER BY week_start;
END$$


-- =====================================================================
-- 13. CUSTOMER FEEDBACK INTELLIGENCE
-- Results: 1 summary, 2 sentiment split, 3 themes, 4 item ratings,
--          5 weekly rating, 6 negative feedback needing attention
-- =====================================================================
CREATE PROCEDURE sp_feedback_intelligence(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_feedback;
    CREATE TEMPORARY TABLE tmp_feedback AS
    SELECT * FROM vw_feedback_analysis
    WHERE DATE(feedback_date) BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet);

    SELECT
        COUNT(*) AS total,
        ROUND(AVG(rating), 2) AS avg_rating,
        fn_pct(SUM(sentiment_label = 'Positive'), COUNT(*)) AS positive,
        fn_pct(SUM(sentiment_label = 'Negative'), COUNT(*)) AS negative,
        SUM(TRIM(IFNULL(comments, '')) <> '') AS with_comments,
        SUM(sentiment_label = 'Positive') AS positive_count,
        SUM(sentiment_label = 'Neutral') AS neutral_count,
        SUM(sentiment_label = 'Negative') AS negative_count
    FROM tmp_feedback;

    SELECT sentiment_label, COUNT(*) AS count FROM vw_feedback_analysis
    WHERE DATE(feedback_date) BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY sentiment_label;

    SELECT
        th.theme_name AS theme,
        COUNT(*) AS mentions,
        SUM(t.sentiment_label = 'Negative') AS negative,
        fn_pct(SUM(t.sentiment_label = 'Negative'), COUNT(*)) AS negative_share,
        ROUND(AVG(t.rating), 2) AS avg_rating,
        th.suggested_action AS action
    FROM tmp_feedback t
    JOIN vw_feedback_theme_hits th ON th.feedback_id = t.feedback_id
    GROUP BY th.theme_name, th.suggested_action
    ORDER BY negative DESC, mentions DESC;

    SELECT
        item_name, outlet_name,
        COUNT(*) AS reviews,
        ROUND(AVG(rating), 2) AS avg_rating,
        fn_pct(SUM(sentiment_label = 'Negative'), COUNT(*)) AS negative_share,
        CASE WHEN AVG(rating) < 3.5 OR fn_pct(SUM(sentiment_label = 'Negative'), COUNT(*)) >= 30 THEN 'Needs attention'
             WHEN AVG(rating) >= 4.3 THEN 'Customer favourite'
             ELSE 'Satisfactory' END AS status
    FROM vw_feedback_analysis
    WHERE item_name IS NOT NULL
      AND DATE(feedback_date) BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY item_name, outlet_name
    ORDER BY avg_rating;

    SELECT DATE_SUB(DATE(feedback_date), INTERVAL WEEKDAY(feedback_date) DAY) AS week_start,
           ROUND(AVG(rating), 2) AS avg_rating
    FROM vw_feedback_analysis
    WHERE DATE(feedback_date) BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY week_start ORDER BY week_start;

    SELECT a.*,
           (SELECT GROUP_CONCAT(DISTINCT th.theme_name ORDER BY th.theme_name SEPARATOR '|')
              FROM vw_feedback_theme_hits th WHERE th.feedback_id = a.feedback_id) AS themes
    FROM vw_feedback_analysis a
    WHERE a.sentiment_label = 'Negative'
      AND DATE(a.feedback_date) BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR a.outlet_id = p_outlet)
    ORDER BY a.feedback_date DESC
    LIMIT 15;
END$$


-- =====================================================================
-- 14. STAFF ATTENDANCE INSIGHTS
-- Results: 1 summary, 2 status split, 3 daily rate, 4 weekday absence, 5 per-staff performance
-- =====================================================================
CREATE PROCEDURE sp_attendance_insights(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_attendance;
    CREATE TEMPORARY TABLE tmp_attendance AS
    SELECT * FROM vw_staff_attendance_detail
    WHERE attendance_date BETWEEN p_start AND p_end
      AND (p_outlet IS NULL OR outlet_id = p_outlet);

    SELECT
        (SELECT COUNT(*) FROM Staff WHERE p_outlet IS NULL OR outlet_id = p_outlet) AS staff,
        COUNT(*) AS marked,
        fn_pct(SUM(credit), COUNT(*)) AS rate,
        fn_pct(SUM(attendance_status = 'ABSENT'), COUNT(*)) AS absenteeism,
        SUM(attendance_status = 'LATE') AS late,
        fn_pct(COUNT(DISTINCT attendance_date), DATEDIFF(p_end, p_start) + 1) AS coverage
    FROM tmp_attendance;

    SELECT attendance_status AS status, COUNT(*) AS count
    FROM vw_staff_attendance_detail
    WHERE attendance_date BETWEEN p_start AND p_end AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY attendance_status ORDER BY count DESC;

    SELECT attendance_date AS day, fn_pct(SUM(credit), COUNT(*)) AS rate
    FROM vw_staff_attendance_detail
    WHERE attendance_date BETWEEN p_start AND p_end AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY attendance_date ORDER BY attendance_date;

    SELECT attendance_weekday AS weekday, COUNT(*) AS marked,
           SUM(attendance_status = 'ABSENT') AS absent,
           fn_pct(SUM(attendance_status = 'ABSENT'), COUNT(*)) AS rate
    FROM vw_staff_attendance_detail
    WHERE attendance_date BETWEEN p_start AND p_end AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY attendance_weekday ORDER BY attendance_weekday;

    -- Longest run of consecutive ABSENT records (gaps-and-islands)
    SELECT
        s.*,
        CONCAT_WS('|',
            IF(s.absent_rate >= 15, 'Frequent absence', NULL),
            IF(s.late >= 3, 'Frequently late', NULL),
            IF(s.max_streak >= 3, CONCAT(s.max_streak, '-day absence streak'), NULL)) AS flags,
        CASE WHEN s.rate >= 95 THEN 'Excellent' WHEN s.rate >= 85 THEN 'Good'
             WHEN s.rate >= 70 THEN 'Needs improvement' ELSE 'Poor' END AS performance
    FROM (
        SELECT
            a.staff_id, a.staff_name, a.designation, a.outlet_name,
            COUNT(*) AS marked,
            SUM(a.attendance_status = 'PRESENT') AS present,
            SUM(a.attendance_status = 'LATE') AS late,
            SUM(a.attendance_status = 'HALF_DAY') AS half_day,
            SUM(a.attendance_status = 'ON_LEAVE') AS on_leave,
            SUM(a.attendance_status = 'ABSENT') AS absent,
            fn_pct(SUM(a.credit), COUNT(*)) AS rate,
            fn_pct(SUM(a.attendance_status = 'ABSENT'), COUNT(*)) AS absent_rate,
            ROUND(AVG(a.hours_worked), 1) AS avg_hours,
            IFNULL(MAX(st.streak), 0) AS max_streak
        FROM tmp_attendance a
        LEFT JOIN (
            SELECT staff_id, COUNT(*) AS streak
            FROM (
                SELECT staff_id, attendance_status,
                       ROW_NUMBER() OVER (PARTITION BY staff_id ORDER BY attendance_date, attendance_id)
                       - ROW_NUMBER() OVER (PARTITION BY staff_id, attendance_status ORDER BY attendance_date, attendance_id) AS island
                FROM vw_staff_attendance_detail
                WHERE attendance_date BETWEEN p_start AND p_end
                  AND (p_outlet IS NULL OR outlet_id = p_outlet)
            ) runs
            WHERE attendance_status = 'ABSENT'
            GROUP BY staff_id, island
        ) st ON st.staff_id = a.staff_id
        GROUP BY a.staff_id, a.staff_name, a.designation, a.outlet_name
    ) s
    ORDER BY s.rate, s.staff_name;
END$$


-- =====================================================================
-- 15. MENU POPULARITY RANKING
-- Result 1 ranked items with previous-period rank, Result 2 categories
-- Popularity index = 50% quantity + 30% revenue (relative to best item) + 20% rating
-- =====================================================================
CREATE PROCEDURE sp_menu_popularity(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    DECLARE v_prev_start DATE DEFAULT p_start - INTERVAL (DATEDIFF(p_end, p_start) + 1) DAY;
    DECLARE v_prev_end DATE DEFAULT p_start - INTERVAL 1 DAY;
    DECLARE v_max_qty DECIMAL(14,2) DEFAULT 0;
    DECLARE v_max_rev DECIMAL(14,2) DEFAULT 0;
    DECLARE v_total_qty DECIMAL(14,2) DEFAULT 0;
    DECLARE v_total_rev DECIMAL(14,2) DEFAULT 0;

    DROP TEMPORARY TABLE IF EXISTS tmp_pop_current;
    DROP TEMPORARY TABLE IF EXISTS tmp_pop_previous;
    DROP TEMPORARY TABLE IF EXISTS tmp_popularity;

    CREATE TEMPORARY TABLE tmp_pop_current AS
    SELECT item_id, SUM(quantity) AS quantity, SUM(line_revenue) AS revenue, COUNT(DISTINCT order_id) AS orders,
           ROW_NUMBER() OVER (ORDER BY SUM(quantity) DESC, item_id) AS item_rank
    FROM vw_item_sales
    WHERE order_day BETWEEN p_start AND p_end AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY item_id;

    CREATE TEMPORARY TABLE tmp_pop_previous AS
    SELECT item_id, SUM(quantity) AS quantity,
           ROW_NUMBER() OVER (ORDER BY SUM(quantity) DESC, item_id) AS item_rank
    FROM vw_item_sales
    WHERE order_day BETWEEN v_prev_start AND v_prev_end AND (p_outlet IS NULL OR outlet_id = p_outlet)
    GROUP BY item_id;

    SELECT IFNULL(MAX(quantity), 0), IFNULL(MAX(revenue), 0), IFNULL(SUM(quantity), 0), IFNULL(SUM(revenue), 0)
    INTO v_max_qty, v_max_rev, v_total_qty, v_total_rev
    FROM tmp_pop_current;

    CREATE TEMPORARY TABLE tmp_popularity AS
    SELECT
        mi.item_id, mi.item_name, mi.category, mi.selling_price, mi.is_available, o.outlet_name,
        IFNULL(c.quantity, 0) AS quantity,
        ROUND(IFNULL(c.revenue, 0), 2) AS revenue,
        IFNULL(c.orders, 0) AS orders,
        fn_pct(c.quantity, v_total_qty) AS share,
        fn_pct(c.revenue, v_total_rev) AS revenue_share,
        IFNULL(p.quantity, 0) AS previous_quantity,
        CASE WHEN p.quantity > 0 THEN ROUND((IFNULL(c.quantity, 0) - p.quantity) / p.quantity * 100, 1) END AS growth,
        c.item_rank AS current_rank,
        p.item_rank AS previous_rank,
        CASE WHEN c.item_rank IS NOT NULL AND p.item_rank IS NOT NULL
             THEN CAST(p.item_rank AS SIGNED) - CAST(c.item_rank AS SIGNED) END AS rank_change,
        r.rating,
        IFNULL(r.reviews, 0) AS reviews,
        CASE WHEN v_max_qty > 0
             THEN ROUND(fn_pct(c.quantity, v_max_qty) * 0.5 + fn_pct(c.revenue, v_max_rev) * 0.3
                        + IFNULL(r.rating / 5 * 100, 60) * 0.2, 1)
             ELSE 0 END AS popularity_index
    FROM MenuItem mi
    JOIN Outlet o ON mi.outlet_id = o.outlet_id
    LEFT JOIN tmp_pop_current c ON c.item_id = mi.item_id
    LEFT JOIN tmp_pop_previous p ON p.item_id = mi.item_id
    LEFT JOIN (SELECT item_id, ROUND(AVG(rating), 2) AS rating, COUNT(*) AS reviews
               FROM Feedback
               WHERE item_id IS NOT NULL AND DATE(feedback_date) BETWEEN p_start AND p_end
               GROUP BY item_id) r ON r.item_id = mi.item_id
    WHERE p_outlet IS NULL OR mi.outlet_id = p_outlet;

    SELECT * FROM tmp_popularity ORDER BY current_rank IS NULL, current_rank, item_name;

    SELECT IFNULL(category, 'Uncategorised') AS category, COUNT(*) AS items,
           SUM(quantity) AS quantity, fn_pct(SUM(quantity), v_total_qty) AS share,
           ROUND(SUM(revenue), 2) AS revenue
    FROM tmp_popularity
    GROUP BY IFNULL(category, 'Uncategorised')
    ORDER BY quantity DESC;
END$$


-- =====================================================================
-- 16. MENU DECISION MATRIX (menu engineering, analysed per outlet)
-- popular   = quantity >= 70% of the outlet's average quantity per item
-- profitable = margin per plate >= outlet's sales-weighted average margin
-- =====================================================================
CREATE PROCEDURE sp_menu_decision_matrix(IN p_start DATE, IN p_end DATE, IN p_outlet INT)
BEGIN
    SELECT
        c.*,
        CASE c.class
            WHEN 'STAR' THEN 'High popularity and high profit. Keep, feature prominently and protect quality.'
            WHEN 'PLOWHORSE' THEN 'Popular but low margin. Review recipe cost or increase the price slightly.'
            WHEN 'PUZZLE' THEN 'Profitable but rarely ordered. Promote, rename or reposition on the menu.'
            ELSE 'Low popularity and low profit. Redesign or remove from the menu.'
        END AS action,
        CONCAT_WS('|',
            IF(c.waste >= 20, CONCAT('Waste is ', c.waste, '% - reduce preparation quantity.'), NULL),
            IF(c.food_cost_pct > 40, CONCAT('Food cost is ', c.food_cost_pct, '% of price.'), NULL),
            IF(c.food_cost IS NULL, 'No recipe cost recorded - profit estimated from price.', NULL),
            IF(c.food_cost IS NOT NULL AND c.cost_complete = 0, 'Some ingredient prices are missing - cost is partial.', NULL),
            IF(c.is_available = 0, 'Currently marked unavailable.', NULL)) AS notes
    FROM (
        SELECT
            b.*,
            CASE
                WHEN b.quantity >= b.popularity_threshold AND b.quantity > 0
                     AND ((b.margin IS NOT NULL AND b.avg_margin IS NOT NULL AND b.margin >= b.avg_margin)
                          OR ((b.margin IS NULL OR b.avg_margin IS NULL) AND b.price >= b.avg_price)) THEN 'STAR'
                WHEN b.quantity >= b.popularity_threshold AND b.quantity > 0 THEN 'PLOWHORSE'
                WHEN (b.margin IS NOT NULL AND b.avg_margin IS NOT NULL AND b.margin >= b.avg_margin)
                     OR ((b.margin IS NULL OR b.avg_margin IS NULL) AND b.price >= b.avg_price) THEN 'PUZZLE'
                ELSE 'DOG'
            END AS class
        FROM (
            SELECT
                a.*,
                ROUND(SUM(a.quantity) OVER (PARTITION BY a.outlet_id)
                      / COUNT(*) OVER (PARTITION BY a.outlet_id) * 0.7, 1) AS popularity_threshold,
                ROUND(COALESCE(
                    SUM(IF(a.margin IS NOT NULL, a.margin * a.quantity, 0)) OVER (PARTITION BY a.outlet_id)
                      / NULLIF(SUM(IF(a.margin IS NOT NULL, a.quantity, 0)) OVER (PARTITION BY a.outlet_id), 0),
                    AVG(a.margin) OVER (PARTITION BY a.outlet_id)), 2) AS avg_margin,
                AVG(a.price) OVER (PARTITION BY a.outlet_id) AS avg_price
            FROM (
                SELECT
                    mc.item_id, mc.outlet_id, mc.outlet_name, mc.item_name, mc.category,
                    mc.is_available,
                    mc.selling_price AS price,
                    mc.food_cost, mc.cost_complete, mc.margin, mc.food_cost_pct,
                    IFNULL(s.quantity, 0) AS quantity,
                    ROUND(COALESCE(mc.margin, mc.selling_price) * IFNULL(s.quantity, 0), 2) AS total_margin,
                    w.waste,
                    r.rating
                FROM vw_menu_item_cost mc
                LEFT JOIN (SELECT item_id, SUM(quantity) AS quantity FROM vw_item_sales
                           WHERE order_day BETWEEN p_start AND p_end GROUP BY item_id) s
                       ON s.item_id = mc.item_id
                LEFT JOIN (SELECT fw.item_id, fn_pct(SUM(fw.wasted_quantity), SUM(fw.prepared_quantity)) AS waste
                           FROM FoodWaste fw JOIN MealSession ms ON fw.session_id = ms.session_id
                           WHERE ms.service_date BETWEEN p_start AND p_end
                           GROUP BY fw.item_id HAVING SUM(fw.prepared_quantity) > 0) w
                       ON w.item_id = mc.item_id
                LEFT JOIN (SELECT item_id, ROUND(AVG(rating), 2) AS rating FROM Feedback
                           WHERE item_id IS NOT NULL GROUP BY item_id) r
                       ON r.item_id = mc.item_id
                WHERE p_outlet IS NULL OR mc.outlet_id = p_outlet
            ) a
        ) b
    ) c
    ORDER BY FIELD(c.class, 'STAR', 'PLOWHORSE', 'PUZZLE', 'DOG'), c.outlet_name, c.quantity DESC;
END$$


-- =====================================================================
-- 17. UNUSUAL ACTIVITY DETECTOR
-- Each recent day is compared with the previous 60 days (z-score).
-- =====================================================================

-- Builds tmp_anomalies(severity, event_date, event_type, outlet_name, title, detail, link)
CREATE PROCEDURE sp_build_anomalies(IN p_recent_days INT, IN p_threshold DECIMAL(4,2))
BEGIN
    DECLARE v_recent_start DATE DEFAULT CURDATE() - INTERVAL (IFNULL(p_recent_days, 14) - 1) DAY;
    DECLARE v_base_start DATE DEFAULT CURDATE() - INTERVAL (IFNULL(p_recent_days, 14) - 1 + 60) DAY;
    DECLARE v_thr DECIMAL(4,2) DEFAULT IFNULL(p_threshold, 2.5);

    DROP TEMPORARY TABLE IF EXISTS tmp_anomalies;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_daily;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_daily_base;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_waste;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_waste_base;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_purchase;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_purchase_base;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_usage;
    DROP TEMPORARY TABLE IF EXISTS tmp_an_usage_base;

    CREATE TEMPORARY TABLE tmp_anomalies (
        severity VARCHAR(10), event_date DATE, event_type VARCHAR(40), outlet_name VARCHAR(150),
        title VARCHAR(255), detail VARCHAR(500), link VARCHAR(255)
    );

    -- Orders, revenue and cancellations per outlet per day
    CREATE TEMPORARY TABLE tmp_an_daily AS
    SELECT outlet_id, outlet_name, order_day, orders, revenue, cancelled, total_orders,
           fn_pct(cancelled, total_orders) AS cancel_rate
    FROM vw_daily_outlet_sales
    WHERE order_day BETWEEN v_base_start AND CURDATE();

    CREATE TEMPORARY TABLE tmp_an_daily_base AS
    SELECT outlet_id, COUNT(*) AS n,
           AVG(orders) AS orders_mean, STDDEV_POP(orders) AS orders_sd,
           AVG(revenue) AS revenue_mean, STDDEV_POP(revenue) AS revenue_sd,
           AVG(cancel_rate) AS cancel_mean
    FROM tmp_an_daily WHERE order_day < v_recent_start
    GROUP BY outlet_id;

    INSERT INTO tmp_anomalies
    SELECT
        IF(ABS((d.orders - b.orders_mean) / b.orders_sd) >= 4, 'CRITICAL', 'WARNING'),
        d.order_day, 'Order volume', d.outlet_name,
        CONCAT('Order ', IF(d.orders > b.orders_mean, 'spike', 'drop'), ': ', d.orders, ' orders'),
        CONCAT('Normal daily orders are about ', ROUND(b.orders_mean), ' (z-score ',
               ROUND((d.orders - b.orders_mean) / b.orders_sd, 1), ').'),
        '/orders'
    FROM tmp_an_daily d JOIN tmp_an_daily_base b ON b.outlet_id = d.outlet_id
    WHERE d.order_day >= v_recent_start AND b.n >= 5 AND b.orders_sd > 0
      AND ABS((d.orders - b.orders_mean) / b.orders_sd) >= v_thr;

    INSERT INTO tmp_anomalies
    SELECT
        'WARNING', d.order_day, 'Revenue', d.outlet_name,
        CONCAT('Revenue ', IF(d.revenue > b.revenue_mean, 'spike', 'drop'), ': ₹', FORMAT(d.revenue, 2)),
        CONCAT('Normal daily revenue is about ₹', FORMAT(b.revenue_mean, 2), ' (z-score ',
               ROUND((d.revenue - b.revenue_mean) / b.revenue_sd, 1), ').'),
        '/analytics'
    FROM tmp_an_daily d JOIN tmp_an_daily_base b ON b.outlet_id = d.outlet_id
    WHERE d.order_day >= v_recent_start AND b.n >= 5 AND b.revenue_sd > 0
      AND ABS((d.revenue - b.revenue_mean) / b.revenue_sd) >= v_thr;

    INSERT INTO tmp_anomalies
    SELECT
        'WARNING', d.order_day, 'Cancellations', d.outlet_name,
        CONCAT(d.cancelled, ' cancelled orders (', d.cancel_rate, '%)'),
        CONCAT('Usual cancellation rate is ', ROUND(IFNULL(b.cancel_mean, 0), 1), '%.'),
        '/orders'
    FROM tmp_an_daily d LEFT JOIN tmp_an_daily_base b ON b.outlet_id = d.outlet_id
    WHERE d.order_day >= v_recent_start AND d.cancelled >= 3
      AND d.cancel_rate >= GREATEST(15, IFNULL(b.cancel_mean, 0) * 3);

    -- Food waste entries far above an item's normal waste, or 50%+
    CREATE TEMPORARY TABLE tmp_an_waste AS
    SELECT fw.waste_id, fw.item_id, COALESCE(mi.item_name, 'Unmapped item') AS item_name, mt.meal_name,
           o.outlet_name, ms.service_date, fw.prepared_quantity, fw.wasted_quantity, fw.unit,
           fn_pct(fw.wasted_quantity, fw.prepared_quantity) AS rate
    FROM FoodWaste fw
    JOIN MealSession ms ON fw.session_id = ms.session_id
    JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
    JOIN Outlet o ON ms.outlet_id = o.outlet_id
    LEFT JOIN MenuItem mi ON fw.item_id = mi.item_id
    WHERE ms.service_date >= v_base_start AND fw.prepared_quantity > 0;

    CREATE TEMPORARY TABLE tmp_an_waste_base AS
    SELECT item_id, COUNT(*) AS n, AVG(rate) AS mean_rate, STDDEV_POP(rate) AS sd_rate
    FROM tmp_an_waste WHERE service_date < v_recent_start GROUP BY item_id;

    INSERT INTO tmp_anomalies
    SELECT
        IF(w.rate >= 50, 'CRITICAL', 'WARNING'), w.service_date, 'Food waste', w.outlet_name,
        CONCAT(w.item_name, ' (', w.meal_name, '): ', w.rate, '% wasted'),
        CONCAT(w.wasted_quantity + 0, ' of ', w.prepared_quantity + 0, ' ', w.unit, ' wasted',
               IF(b.mean_rate IS NULL, '.', CONCAT('; usual waste is ', ROUND(b.mean_rate, 1), '%.'))),
        '/food-waste'
    FROM tmp_an_waste w LEFT JOIN tmp_an_waste_base b ON b.item_id = w.item_id
    WHERE w.service_date >= v_recent_start
      AND (w.rate >= 50
           OR (b.n >= 5 AND b.sd_rate > 0 AND (w.rate - b.mean_rate) / b.sd_rate >= v_thr AND w.rate >= 20));

    -- Purchases 3x larger than the median quantity, or 30%+ above the median price
    CREATE TEMPORARY TABLE tmp_an_purchase AS
    SELECT pl.purchase_id, pl.purchase_date, pl.ingredient_id, pl.ingredient_name, pl.unit,
           pl.outlet_name, pl.quantity, pl.unit_price
    FROM vw_purchase_lines pl
    WHERE pl.purchase_date >= v_base_start;

    CREATE TEMPORARY TABLE tmp_an_purchase_base AS
    SELECT q.ingredient_id, q.median_quantity, pr.median_price, q.n
    FROM (
        SELECT ingredient_id, AVG(quantity) AS median_quantity, MAX(cnt) AS n
        FROM (SELECT ingredient_id, quantity,
                     ROW_NUMBER() OVER (PARTITION BY ingredient_id ORDER BY quantity) AS rn,
                     COUNT(*) OVER (PARTITION BY ingredient_id) AS cnt
              FROM vw_purchase_lines WHERE purchase_date >= v_base_start AND purchase_date < v_recent_start) x
        WHERE rn IN (FLOOR((cnt + 1) / 2), CEIL((cnt + 1) / 2))
        GROUP BY ingredient_id
    ) q
    JOIN (
        SELECT ingredient_id, AVG(unit_price) AS median_price
        FROM (SELECT ingredient_id, unit_price,
                     ROW_NUMBER() OVER (PARTITION BY ingredient_id ORDER BY unit_price) AS rn,
                     COUNT(*) OVER (PARTITION BY ingredient_id) AS cnt
              FROM vw_purchase_lines WHERE purchase_date >= v_base_start AND purchase_date < v_recent_start) x
        WHERE rn IN (FLOOR((cnt + 1) / 2), CEIL((cnt + 1) / 2))
        GROUP BY ingredient_id
    ) pr ON pr.ingredient_id = q.ingredient_id;

    INSERT INTO tmp_anomalies
    SELECT 'WARNING', p.purchase_date, 'Inventory purchase', p.outlet_name,
           CONCAT('Large purchase of ', p.ingredient_name, ': ', p.quantity + 0, ' ', p.unit),
           CONCAT('Typical purchase quantity is ', ROUND(b.median_quantity, 2) + 0, ' ', p.unit,
                  ' (purchase #', p.purchase_id, ').'),
           '/insights/purchase-analytics'
    FROM tmp_an_purchase p JOIN tmp_an_purchase_base b ON b.ingredient_id = p.ingredient_id
    WHERE p.purchase_date >= v_recent_start AND b.n >= 3 AND b.median_quantity > 0
      AND p.quantity >= b.median_quantity * 3;

    INSERT INTO tmp_anomalies
    SELECT 'WARNING', p.purchase_date, 'Purchase price', p.outlet_name,
           CONCAT(p.ingredient_name, ' price jumped to ₹', FORMAT(p.unit_price, 2)),
           CONCAT('Typical price is ₹', FORMAT(b.median_price, 2), ' per ', p.unit,
                  ' (purchase #', p.purchase_id, ').'),
           '/insights/supplier-reliability'
    FROM tmp_an_purchase p JOIN tmp_an_purchase_base b ON b.ingredient_id = p.ingredient_id
    WHERE p.purchase_date >= v_recent_start AND b.n >= 3 AND b.median_price > 0
      AND p.unit_price >= b.median_price * 1.3;

    -- Daily ingredient usage spikes
    CREATE TEMPORARY TABLE tmp_an_usage AS
    SELECT ingredient_id, ingredient_name, unit, outlet_id, order_day, SUM(used_quantity) AS used
    FROM vw_ingredient_usage
    WHERE order_day >= v_base_start
    GROUP BY ingredient_id, ingredient_name, unit, outlet_id, order_day;

    CREATE TEMPORARY TABLE tmp_an_usage_base AS
    SELECT ingredient_id, COUNT(*) AS n, AVG(used) AS mean_used, STDDEV_POP(used) AS sd_used
    FROM tmp_an_usage WHERE order_day < v_recent_start GROUP BY ingredient_id;

    INSERT INTO tmp_anomalies
    SELECT 'INFO', u.order_day, 'Ingredient usage', o.outlet_name,
           CONCAT('High ', u.ingredient_name, ' usage: ', ROUND(u.used, 2), ' ', u.unit),
           CONCAT('Normal daily usage is ', ROUND(b.mean_used, 2), ' ', u.unit,
                  ' (z-score ', ROUND((u.used - b.mean_used) / b.sd_used, 1), ').'),
           '/insights/ingredient-consumption'
    FROM tmp_an_usage u
    JOIN tmp_an_usage_base b ON b.ingredient_id = u.ingredient_id
    JOIN Outlet o ON o.outlet_id = u.outlet_id
    WHERE u.order_day >= v_recent_start AND b.n >= 5 AND b.sd_used > 0
      AND (u.used - b.mean_used) / b.sd_used >= v_thr + 0.5;

    -- Ingredients with no stock left
    INSERT INTO tmp_anomalies
    SELECT 'CRITICAL', CURDATE(), 'Inventory', o.outlet_name,
           CONCAT(i.ingredient_name, ' is out of stock'),
           'Stock quantity is zero. Orders using this ingredient cannot be fulfilled.',
           '/insights/reorder-suggestions'
    FROM Ingredient i JOIN Outlet o ON o.outlet_id = i.outlet_id
    WHERE i.stock_quantity <= 0;
END$$


CREATE PROCEDURE sp_detect_anomalies(IN p_recent_days INT, IN p_threshold DECIMAL(4,2))
BEGIN
    CALL sp_build_anomalies(p_recent_days, p_threshold);

    SELECT * FROM tmp_anomalies
    ORDER BY FIELD(severity, 'CRITICAL', 'WARNING', 'INFO'), event_date DESC, outlet_name, title;
END$$

DELIMITER ;
