USE MessMind;

-- =====================================================================
-- MESSMIND DEMO DATA GENERATOR (pure SQL)
-- ---------------------------------------------------------------------
-- CALL sp_generate_demo_data(60);
--
-- Creates realistic operational history for the last N days on top of
-- 04_sample_data.sql: customers, staff, meal sessions, orders, order
-- items, meal attendance, food waste, feedback, staff attendance and
-- purchases. Today's and tomorrow's sessions are created as SCHEDULED.
--
-- It works WITH the existing triggers:
--   * trg_check_ingredient_stock / trg_deduct_ingredient_stock deduct stock
--     for every order item, exactly like a real order.
--   * When stock runs low, a purchase is created as PENDING and then
--     marked RECEIVED, so trg_update_stock_after_purchase restocks it.
--
-- A few events are planted on purpose so the analytics have something to
-- find: an order spike 5 days ago, a very high waste session 3 days ago and
-- two ingredients running low today.
-- Run it ONCE on a database that has the sample data loaded.
-- =====================================================================

DROP PROCEDURE IF EXISTS sp_demo_restock;
DROP PROCEDURE IF EXISTS sp_generate_demo_data;

DELIMITER $$

-- Restock every low ingredient of every outlet on the given date
CREATE PROCEDURE sp_demo_restock(IN p_date DATE)
BEGIN
    DECLARE v_done INT DEFAULT 0;
    DECLARE v_outlet INT;
    DECLARE v_supplier INT;
    DECLARE v_purchase INT;

    DECLARE outlet_cursor CURSOR FOR
        SELECT DISTINCT i.outlet_id
        FROM Ingredient i
        WHERE i.stock_quantity < GREATEST(i.reorder_level * 4, 25);
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;

    OPEN outlet_cursor;
    restock_loop: LOOP
        FETCH outlet_cursor INTO v_outlet;
        IF v_done = 1 THEN
            LEAVE restock_loop;
        END IF;

        -- Main supplier of the outlet (lowest id)
        SELECT MIN(supplier_id) INTO v_supplier
        FROM Supplier WHERE outlet_id = v_outlet;

        IF v_supplier IS NOT NULL THEN
            INSERT INTO Purchase (outlet_id, supplier_id, purchase_date, total_amount, purchase_status)
            VALUES (v_outlet, v_supplier, p_date, 0, 'PENDING');
            SET v_purchase = LAST_INSERT_ID();

            INSERT INTO PurchaseItem (purchase_id, ingredient_id, quantity, unit_price)
            SELECT v_purchase,
                   i.ingredient_id,
                   GREATEST(i.reorder_level * 8, 60),
                   ROUND(IFNULL(lp.unit_price, 50) * (0.94 + RAND() * 0.12), 2)
            FROM Ingredient i
            LEFT JOIN vw_latest_ingredient_price lp ON lp.ingredient_id = i.ingredient_id
            WHERE i.outlet_id = v_outlet
              AND i.stock_quantity < GREATEST(i.reorder_level * 4, 25);

            UPDATE Purchase p
            SET p.total_amount = (SELECT IFNULL(SUM(quantity * unit_price), 0)
                                  FROM PurchaseItem WHERE purchase_id = v_purchase)
            WHERE p.purchase_id = v_purchase;

            -- Receiving the purchase fires trg_update_stock_after_purchase
            UPDATE Purchase SET purchase_status = 'RECEIVED' WHERE purchase_id = v_purchase;
        END IF;
    END LOOP;
    CLOSE outlet_cursor;
END$$


CREATE PROCEDURE sp_generate_demo_data(IN p_days INT)
BEGIN
    DECLARE v_day INT;
    DECLARE v_date DATE;
    DECLARE v_done INT DEFAULT 0;
    DECLARE v_outlet INT;
    DECLARE v_meal_type INT;
    DECLARE v_meal_name VARCHAR(50);
    DECLARE v_menu INT;
    DECLARE v_start TIME;
    DECLARE v_end TIME;
    DECLARE v_minutes INT;
    DECLARE v_session INT;
    DECLARE v_orders INT;
    DECLARE v_k INT;
    DECLARE v_order INT;
    DECLARE v_customer INT;
    DECLARE v_item1 INT;
    DECLARE v_item2 INT;
    DECLARE v_status VARCHAR(20);
    DECLARE v_order_time DATETIME;
    DECLARE v_rating INT;
    DECLARE v_item_failed INT DEFAULT 0;
    DECLARE v_lines INT;
    DECLARE v_started DATETIME(3) DEFAULT NOW(3);

    DECLARE meal_cursor CURSOR FOR
        SELECT mt.meal_type_id, mt.outlet_id, mt.meal_name,
               (SELECT MIN(m.menu_id) FROM Menu m WHERE m.outlet_id = mt.outlet_id)
        FROM MealType mt
        ORDER BY mt.outlet_id, mt.meal_type_id;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = 1;

    IF p_days IS NULL OR p_days < 7 OR p_days > 180 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Choose between 7 and 180 days of demo data.';
    END IF;

    IF EXISTS (SELECT 1 FROM Customer WHERE email LIKE 'demo.%@example.com') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Demo data has already been generated in this database.';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM MealType) OR NOT EXISTS (SELECT 1 FROM MenuItem) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Load 04_sample_data.sql (or add outlets, meal types and menu items) first.';
    END IF;

    -- 1. Customers: 20 more per outlet, joined over the period
    INSERT INTO Customer (outlet_id, customer_name, customer_type, email, phone, created_at)
    WITH RECURSIVE n AS (SELECT 1 AS k UNION ALL SELECT k + 1 FROM n WHERE k < 20)
    SELECT o.outlet_id,
           CONCAT(ELT(1 + FLOOR(RAND() * 12), 'Aarav', 'Diya', 'Kabir', 'Isha', 'Rohan', 'Meera',
                      'Vivaan', 'Anika', 'Arjun', 'Sara', 'Kunal', 'Tara'), ' ',
                  ELT(1 + FLOOR(RAND() * 10), 'Sharma', 'Verma', 'Gill', 'Kaur', 'Mehta', 'Singh',
                      'Kapoor', 'Arora', 'Malhotra', 'Bansal')),
           ELT(1 + FLOOR(RAND() * 3), 'STUDENT', 'REGULAR', 'GUEST'),
           CONCAT('demo.', o.outlet_id, '.', n.k, '@example.com'),
           CONCAT('7', LPAD(o.outlet_id, 2, '0'), LPAD(n.k, 7, '0')),
           TIMESTAMP(CURDATE() - INTERVAL FLOOR(RAND() * p_days) DAY, '10:00:00')
    FROM Outlet o
    CROSS JOIN n;

    -- 2. Staff: 2 more per outlet
    INSERT INTO Staff (outlet_id, staff_name, designation, phone, email, joining_date)
    WITH RECURSIVE n AS (SELECT 1 AS k UNION ALL SELECT k + 1 FROM n WHERE k < 2)
    SELECT o.outlet_id,
           CONCAT(ELT(n.k, 'Vikas', 'Pooja'), ' ', ELT(1 + MOD(o.outlet_id, 4), 'Rana', 'Joshi', 'Saini', 'Bhatia')),
           ELT(n.k, 'Cook', 'Server'),
           CONCAT('6', LPAD(o.outlet_id, 2, '0'), LPAD(n.k, 7, '0')),
           CONCAT('staff.demo.', o.outlet_id, '.', n.k, '@example.com'),
           CURDATE() - INTERVAL 400 DAY
    FROM Outlet o
    CROSS JOIN n;

    -- 3. A second, less reliable supplier per outlet (gives the reliability score contrast)
    INSERT INTO Supplier (outlet_id, supplier_name, contact_person, phone, email, address)
    SELECT o.outlet_id, CONCAT(o.city, ' Wholesale Mart'), 'Sales Desk',
           CONCAT('5', LPAD(o.outlet_id, 9, '0')), CONCAT('wholesale.', o.outlet_id, '@example.com'), o.city
    FROM Outlet o;

    -- 4. Day-by-day operations
    SET v_day = p_days;
    WHILE v_day >= -1 DO
        SET v_date = CURDATE() - INTERVAL v_day DAY;

        IF v_day >= 0 THEN
            CALL sp_demo_restock(v_date);
        END IF;

        -- Occasional purchase from the weaker supplier: often pending or cancelled
        IF v_day > 0 AND MOD(v_day, 6) = 0 THEN
            INSERT INTO Purchase (outlet_id, supplier_id, purchase_date, total_amount, purchase_status)
            SELECT s.outlet_id, s.supplier_id, v_date, 0,
                   ELT(1 + FLOOR(RAND() * 4), 'PENDING', 'CANCELLED', 'CANCELLED', 'PENDING')
            FROM Supplier s
            WHERE s.supplier_name LIKE '% Wholesale Mart';

            INSERT INTO PurchaseItem (purchase_id, ingredient_id, quantity, unit_price)
            SELECT p.purchase_id, i.ingredient_id, GREATEST(i.reorder_level * 8, 60),
                   ROUND(IFNULL(lp.unit_price, 50) * (1.05 + RAND() * 0.35), 2)
            FROM Purchase p
            JOIN Ingredient i ON i.outlet_id = p.outlet_id
            LEFT JOIN vw_latest_ingredient_price lp ON lp.ingredient_id = i.ingredient_id
            WHERE p.purchase_date = v_date
              AND p.supplier_id IN (SELECT supplier_id FROM Supplier WHERE supplier_name LIKE '% Wholesale Mart')
              AND p.total_amount = 0;

            UPDATE Purchase p
            JOIN (SELECT purchase_id, SUM(quantity * unit_price) AS total
                  FROM PurchaseItem GROUP BY purchase_id) t ON t.purchase_id = p.purchase_id
            SET p.total_amount = t.total
            WHERE p.purchase_date = v_date AND p.total_amount = 0;

            -- About half of the pending orders are delivered (fires the restock trigger)
            UPDATE Purchase
            SET purchase_status = 'RECEIVED'
            WHERE purchase_date = v_date
              AND purchase_status = 'PENDING'
              AND supplier_id IN (SELECT supplier_id FROM Supplier WHERE supplier_name LIKE '% Wholesale Mart')
              AND v_day > 7
              AND RAND() < 0.6;
        END IF;

        SET v_done = 0;
        OPEN meal_cursor;
        meal_loop: LOOP
            FETCH meal_cursor INTO v_meal_type, v_outlet, v_meal_name, v_menu;
            IF v_done = 1 THEN
                LEAVE meal_loop;
            END IF;

            SET v_start = CASE
                WHEN v_meal_name LIKE '%Breakfast%' THEN '07:30:00'
                WHEN v_meal_name LIKE '%Lunch%' THEN '12:00:00'
                WHEN v_meal_name LIKE '%Dinner%' THEN '19:00:00'
                WHEN v_meal_name LIKE '%Snack%' THEN '16:00:00'
                ELSE '13:00:00' END;
            SET v_end = ADDTIME(v_start, '02:30:00');
            SET v_minutes = 150;

            INSERT INTO MealSession (outlet_id, meal_type_id, menu_id, service_date, start_time, end_time, session_status)
            VALUES (v_outlet, v_meal_type, v_menu, v_date, v_start, v_end,
                    IF(v_day > 0, 'COMPLETED', 'SCHEDULED'));
            SET v_session = LAST_INSERT_ID();

            IF v_day > 0 THEN
                -- Base demand, weekend uplift and a planted spike 5 days ago
                SET v_orders = FLOOR(9 + v_outlet * 2 + RAND() * 7);
                IF WEEKDAY(v_date) >= 5 THEN
                    SET v_orders = ROUND(v_orders * 1.3);
                END IF;
                IF v_day = 5 AND v_outlet = (SELECT MAX(outlet_id) FROM Outlet) THEN
                    SET v_orders = v_orders * 4;
                END IF;

                SET v_k = 0;
                WHILE v_k < v_orders DO
                    SET v_k = v_k + 1;
                    SET v_customer = IF(RAND() < 0.85,
                        (SELECT customer_id FROM Customer
                          WHERE outlet_id = v_outlet AND DATE(created_at) <= v_date
                          ORDER BY RAND() LIMIT 1), NULL);
                    SET v_order_time = TIMESTAMP(v_date, v_start) + INTERVAL FLOOR(RAND() * v_minutes) MINUTE;
                    SET v_status = IF(RAND() < 0.06, 'CANCELLED', 'COMPLETED');

                    INSERT INTO CustomerOrder (outlet_id, customer_id, session_id, order_datetime, order_type, order_status, total_amount)
                    VALUES (v_outlet, v_customer, v_session, v_order_time,
                            IF(RAND() < 0.75, 'DINE_IN', 'TAKEAWAY'), v_status, 0);
                    SET v_order = LAST_INSERT_ID();

                    SELECT item_id INTO v_item1 FROM MenuItem
                    WHERE outlet_id = v_outlet AND is_available = TRUE
                    ORDER BY RAND() LIMIT 1;

                    SET v_item2 = NULL;
                    IF RAND() < 0.35 THEN
                        SELECT item_id INTO v_item2 FROM MenuItem
                        WHERE outlet_id = v_outlet AND is_available = TRUE AND item_id <> v_item1
                        ORDER BY RAND() LIMIT 1;
                    END IF;

                    -- Order lines: the stock triggers may refuse a line when stock is short
                    BEGIN
                        DECLARE CONTINUE HANDLER FOR SQLSTATE '45000' SET v_item_failed = 1;

                        INSERT INTO OrderItem (order_id, item_id, quantity, unit_price)
                        SELECT v_order, item_id, IF(RAND() < 0.75, 1, 2), selling_price
                        FROM MenuItem WHERE item_id = v_item1;

                        IF v_item2 IS NOT NULL THEN
                            INSERT INTO OrderItem (order_id, item_id, quantity, unit_price)
                            SELECT v_order, item_id, 1, selling_price
                            FROM MenuItem WHERE item_id = v_item2;
                        END IF;
                    END;

                    SELECT COUNT(*) INTO v_lines FROM OrderItem WHERE order_id = v_order;

                    IF v_lines = 0 THEN
                        DELETE FROM CustomerOrder WHERE order_id = v_order;
                    ELSE
                        UPDATE CustomerOrder
                        SET total_amount = (SELECT SUM(quantity * unit_price) FROM OrderItem WHERE order_id = v_order)
                        WHERE order_id = v_order;

                        IF v_status = 'CANCELLED' THEN
                            -- Same stock restore the application performs for cancelled orders
                            UPDATE Ingredient i
                            JOIN MenuItemIngredient mii ON i.ingredient_id = mii.ingredient_id
                            JOIN OrderItem oi ON mii.item_id = oi.item_id
                            SET i.stock_quantity = i.stock_quantity + mii.quantity_required * oi.quantity
                            WHERE oi.order_id = v_order;
                        ELSEIF v_customer IS NOT NULL THEN
                            INSERT IGNORE INTO MealAttendance (session_id, customer_id, attendance_status, attendance_time)
                            VALUES (v_session, v_customer, 'PRESENT', v_order_time);

                            IF RAND() < 0.12 THEN
                                SET v_rating = ELT(1 + FLOOR(RAND() * 20),
                                    1, 2, 2, 3, 3, 3, 4, 4, 4, 4, 4, 4, 5, 5, 5, 5, 5, 5, 5, 5);
                                INSERT INTO Feedback (customer_id, session_id, order_id, item_id, rating, comments, feedback_date)
                                VALUES (v_customer, v_session, v_order, v_item1, v_rating,
                                    CASE v_rating
                                        WHEN 1 THEN ELT(1 + FLOOR(RAND() * 3), 'Food was cold and stale', 'Too oily and bad taste', 'Waited too long, very slow service')
                                        WHEN 2 THEN ELT(1 + FLOOR(RAND() * 3), 'Portion too small for the price', 'Overpriced and not fresh', 'Not hot enough')
                                        WHEN 3 THEN ELT(1 + FLOOR(RAND() * 3), 'Average taste', 'Okay but could be hotter', NULL)
                                        WHEN 4 THEN ELT(1 + FLOOR(RAND() * 3), 'Good taste', 'Nice and fresh', 'Tasty and quick service')
                                        ELSE ELT(1 + FLOOR(RAND() * 3), 'Excellent, loved it', 'Delicious and hot', 'Amazing food and friendly staff')
                                    END,
                                    LEAST(NOW(), v_order_time + INTERVAL 30 MINUTE));
                            END IF;
                        END IF;
                    END IF;
                END WHILE;

                -- Food waste per item sold in this session (planted 60% waste 3 days ago)
                INSERT INTO FoodWaste (session_id, item_id, prepared_quantity, consumed_quantity, wasted_quantity, unit, recorded_at)
                SELECT v_session, sold.item_id,
                       sold.qty + sold.waste, sold.qty, sold.waste, 'PLATES',
                       TIMESTAMP(v_date, v_end)
                FROM (
                    SELECT oi.item_id, SUM(oi.quantity) AS qty,
                           CASE
                               WHEN v_day = 3 AND v_outlet = (SELECT MIN(outlet_id) FROM Outlet)
                                    AND v_meal_name LIKE '%Breakfast%'
                                    AND oi.item_id = (SELECT MIN(item_id) FROM MenuItem WHERE outlet_id = v_outlet)
                                    THEN CEIL(SUM(oi.quantity) * 1.5)
                               WHEN MAX(mi.selling_price) = (SELECT MAX(selling_price) FROM MenuItem WHERE outlet_id = v_outlet)
                                    THEN FLOOR(SUM(oi.quantity) * (0.12 + RAND() * 0.25))
                               ELSE FLOOR(SUM(oi.quantity) * (0.03 + RAND() * 0.15))
                           END AS waste
                    FROM OrderItem oi
                    JOIN CustomerOrder co ON oi.order_id = co.order_id
                    JOIN MenuItem mi ON oi.item_id = mi.item_id
                    WHERE co.session_id = v_session
                      AND co.order_status <> 'CANCELLED'
                    GROUP BY oi.item_id
                ) sold;
            END IF;
        END LOOP;
        CLOSE meal_cursor;

        -- Staff attendance for past days and today
        IF v_day >= 0 THEN
            INSERT IGNORE INTO StaffAttendance (staff_id, attendance_date, shift_name, attendance_status, check_in, check_out)
            SELECT r.staff_id, v_date, 'GENERAL', r.status,
                   CASE WHEN r.status IN ('ABSENT', 'ON_LEAVE') THEN NULL
                        WHEN r.status = 'LATE' THEN SEC_TO_TIME(9 * 3600 + (35 + FLOOR(r.minute_seed * 25)) * 60)
                        ELSE SEC_TO_TIME(9 * 3600 + FLOOR(r.minute_seed * 15) * 60) END,
                   CASE WHEN r.status IN ('ABSENT', 'ON_LEAVE') THEN NULL
                        WHEN r.status = 'HALF_DAY' THEN '13:30:00'
                        ELSE '17:30:00' END
            FROM (
                SELECT s.staff_id,
                       RAND() AS minute_seed,
                       ELT(1 + FLOOR(RAND() * 20), 'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT',
                           'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT', 'PRESENT',
                           'PRESENT', 'PRESENT', 'PRESENT', 'LATE', 'LATE', 'ABSENT', 'HALF_DAY', 'ON_LEAVE') AS status
                FROM Staff s
            ) r;
        END IF;

        SET v_day = v_day - 1;
    END WHILE;

    -- 5. Planted: the two most-used ingredients run low today (reorder alerts)
    UPDATE Ingredient i
    JOIN (
        SELECT ingredient_id
        FROM vw_ingredient_stock_status
        ORDER BY daily_usage DESC
        LIMIT 2
    ) busiest ON busiest.ingredient_id = i.ingredient_id
    SET i.stock_quantity = ROUND(i.reorder_level * 0.8, 3);

    -- 6. Generated history is sample data, not user activity: keep the audit log clean
    DELETE FROM AuditLog WHERE changed_at >= v_started;

    SELECT
        (SELECT COUNT(*) FROM CustomerOrder) AS total_orders,
        (SELECT COUNT(*) FROM MealSession) AS total_sessions,
        (SELECT COUNT(*) FROM FoodWaste) AS waste_records,
        (SELECT COUNT(*) FROM Feedback) AS feedback_records,
        (SELECT COUNT(*) FROM StaffAttendance) AS attendance_records,
        (SELECT COUNT(*) FROM Purchase) AS purchases;
END$$

DELIMITER ;

-- Example:
-- CALL sp_generate_demo_data(60);
