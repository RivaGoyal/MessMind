USE MessMind;

-- =====================================================================
-- MESSMIND OPERATIONS PROCEDURES
-- Notifications, daily checklist, QR feedback, login security and the
-- customer self-service portal.
-- Run after 3. Procedures/02_analytics_procedures.sql.
-- =====================================================================

DROP PROCEDURE IF EXISTS sp_generate_notifications;
DROP PROCEDURE IF EXISTS sp_checklist_auto_tasks;
DROP PROCEDURE IF EXISTS sp_toggle_checklist_task;
DROP PROCEDURE IF EXISTS sp_submit_public_feedback;
DROP PROCEDURE IF EXISTS sp_record_login_attempt;
DROP PROCEDURE IF EXISTS sp_customer_portal;
DROP PROCEDURE IF EXISTS sp_customer_submit_feedback;
DROP FUNCTION IF EXISTS fn_login_locked;

DELIMITER $$

-- =====================================================================
-- 1. LIVE NOTIFICATIONS
-- Creates notifications from live data. Each alert has a unique source_key,
-- so INSERT IGNORE never creates the same notification twice.
-- Called by the web app and every 10 minutes by the event ev_generate_notifications.
-- =====================================================================
CREATE PROCEDURE sp_generate_notifications()
BEGIN
    DECLARE v_created INT DEFAULT 0;

    -- Low and zero stock (one notification per ingredient per day)
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT i.outlet_id, 'INVENTORY',
           IF(i.stock_quantity <= 0, 'CRITICAL', 'WARNING'),
           CONCAT(i.ingredient_name, IF(i.stock_quantity <= 0, ' is out of stock', ' is running low')),
           CONCAT(o.outlet_name, ': ', i.stock_quantity + 0, ' ', i.unit, ' left (reorder level ',
                  i.reorder_level + 0, ').'),
           CONCAT('/insights/reorder-suggestions?outlet_id=', i.outlet_id),
           CONCAT('LOW_STOCK:', i.ingredient_id, ':', CURDATE())
    FROM Ingredient i JOIN Outlet o ON o.outlet_id = i.outlet_id
    WHERE i.stock_quantity <= i.reorder_level;
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- Waste of 30% or more in the last 2 days
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT ms.outlet_id, 'WASTE',
           IF(fw.wasted_quantity / fw.prepared_quantity >= 0.5, 'CRITICAL', 'WARNING'),
           CONCAT('High waste: ', COALESCE(mi.item_name, 'Unmapped item'), ' (',
                  fn_pct(fw.wasted_quantity, fw.prepared_quantity), '%)'),
           CONCAT(o.outlet_name, ' on ', ms.service_date, ': ', fw.wasted_quantity + 0, ' of ',
                  fw.prepared_quantity + 0, ' ', fw.unit, ' wasted.'),
           '/insights/waste-score',
           CONCAT('WASTE:', fw.waste_id)
    FROM FoodWaste fw
    JOIN MealSession ms ON fw.session_id = ms.session_id
    JOIN Outlet o ON o.outlet_id = ms.outlet_id
    LEFT JOIN MenuItem mi ON fw.item_id = mi.item_id
    WHERE ms.service_date >= CURDATE() - INTERVAL 1 DAY
      AND fw.prepared_quantity > 0
      AND fw.wasted_quantity / fw.prepared_quantity >= 0.30;
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- Staff absent today
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT a.outlet_id, 'STAFF', 'INFO',
           CONCAT(a.staff_name, ' is absent today'),
           CONCAT(a.outlet_name, ' - ', a.shift_name, ' shift. Arrange cover if needed.'),
           '/staff-attendance',
           CONCAT('ABSENT:', a.attendance_id)
    FROM vw_staff_attendance_detail a
    WHERE a.attendance_date = CURDATE() AND a.attendance_status = 'ABSENT';
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- 1-2 star feedback in the last 7 days
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT f.outlet_id, 'FEEDBACK', 'WARNING',
           CONCAT(f.rating, '-star feedback', IF(f.item_name IS NULL, '', CONCAT(' on ', f.item_name))),
           LEFT(CONCAT(f.customer_name, ' at ', f.outlet_name, ': "',
                       COALESCE(NULLIF(TRIM(f.comments), ''), 'No comment'), '"'), 500),
           CONCAT('/insights/feedback-intelligence?outlet_id=', f.outlet_id),
           CONCAT('FEEDBACK:', f.feedback_id)
    FROM vw_feedback_analysis f
    WHERE f.rating <= 2 AND f.feedback_date >= CURDATE() - INTERVAL 7 DAY;
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- Purchases pending for more than 7 days
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT p.outlet_id, 'PURCHASE', 'WARNING',
           CONCAT('Purchase #', p.purchase_id, ' is overdue'),
           CONCAT(s.supplier_name, ' (', o.outlet_name, ') - ordered on ', p.purchase_date,
                  ', ₹', FORMAT(p.total_amount, 2), ', still pending.'),
           '/insights/supplier-reliability',
           CONCAT('PO_OVERDUE:', p.purchase_id)
    FROM Purchase p
    JOIN Supplier s ON s.supplier_id = p.supplier_id
    JOIN Outlet o ON o.outlet_id = p.outlet_id
    WHERE UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) = 'PENDING'
      AND p.purchase_date < CURDATE() - INTERVAL 7 DAY;
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- Today's sessions without a menu
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT ms.outlet_id, 'SESSION', 'WARNING',
           CONCAT(mt.meal_name, ' session has no menu'),
           CONCAT(o.outlet_name, ' session #', ms.session_id, ' today has no menu assigned.'),
           CONCAT('/meal-sessions/edit/', ms.session_id),
           CONCAT('NOMENU:', ms.session_id)
    FROM MealSession ms
    JOIN Outlet o ON o.outlet_id = ms.outlet_id
    JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE ms.service_date = CURDATE() AND ms.menu_id IS NULL
      AND COALESCE(ms.session_status, '') NOT IN ('CANCELLED', 'COMPLETED');
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    -- Unusual activity of the last 2 days (critical and warning only)
    CALL sp_build_anomalies(2, 2.5);
    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT o.outlet_id, 'ANOMALY', a.severity, LEFT(a.title, 150),
           LEFT(CONCAT(a.outlet_name, ' on ', a.event_date, ': ', a.detail), 500),
           '/insights/unusual-activity',
           LEFT(CONCAT('ANOMALY:', a.event_type, ':', a.outlet_name, ':', a.event_date, ':', a.title), 191)
    FROM tmp_anomalies a
    LEFT JOIN Outlet o ON o.outlet_name = a.outlet_name
    WHERE a.severity IN ('CRITICAL', 'WARNING');
    SET v_created = v_created + GREATEST(ROW_COUNT(), 0);

    SELECT v_created AS created;
END$$


-- =====================================================================
-- 2. SMART OPERATIONAL CHECKLIST - tasks generated from live data
-- task_key format AUTO:<rule>:<id> so completion can be tracked per day.
-- =====================================================================
CREATE PROCEDURE sp_checklist_auto_tasks(IN p_outlet INT, IN p_date DATE)
BEGIN
    DROP TEMPORARY TABLE IF EXISTS tmp_auto_tasks;
    CREATE TEMPORARY TABLE tmp_auto_tasks (
        task_key VARCHAR(100), task_title VARCHAR(255), category VARCHAR(50),
        shift VARCHAR(30), link VARCHAR(255), detail VARCHAR(255)
    );

    -- Reorders (only meaningful for today's stock)
    IF p_date = CURDATE() THEN
        CALL sp_build_reorder(p_outlet, 3, 7);
        INSERT INTO tmp_auto_tasks
        SELECT CONCAT('AUTO:REORDER:', ingredient_id),
               CONCAT('Reorder ', ingredient_name, ' (', suggested_quantity + 0, ' ', unit, ')'),
               'INVENTORY', 'OPENING',
               CONCAT('/insights/reorder-suggestions?outlet_id=', p_outlet),
               CONCAT('Stock ', stock_quantity + 0, ' ', unit, ', priority ', priority, '.')
        FROM tmp_reorder
        WHERE priority IN ('CRITICAL', 'HIGH');
    END IF;

    -- Sessions of the day: prepare, assign menu, record waste
    INSERT INTO tmp_auto_tasks
    SELECT CONCAT('AUTO:PREP:', ms.session_id),
           CONCAT('Prepare for ', mt.meal_name, ' session at ', IFNULL(TIME_FORMAT(ms.start_time, '%H:%i'), '--:--')),
           'PLANNING', 'SERVICE',
           CONCAT('/insights/preparation-planner?outlet_id=', p_outlet, '&target_date=', p_date),
           'Use the preparation planner for recommended quantities.'
    FROM MealSession ms JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE ms.outlet_id = p_outlet AND ms.service_date = p_date
      AND COALESCE(ms.session_status, '') <> 'CANCELLED';

    INSERT INTO tmp_auto_tasks
    SELECT CONCAT('AUTO:MENU:', ms.session_id),
           CONCAT('Assign a menu to the ', mt.meal_name, ' session'),
           'PLANNING', 'OPENING', CONCAT('/meal-sessions/edit/', ms.session_id), NULL
    FROM MealSession ms JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE ms.outlet_id = p_outlet AND ms.service_date = p_date AND ms.menu_id IS NULL
      AND COALESCE(ms.session_status, '') <> 'CANCELLED';

    INSERT INTO tmp_auto_tasks
    SELECT CONCAT('AUTO:WASTE:', ms.session_id),
           CONCAT('Record food waste for the ', mt.meal_name, ' session'),
           'WASTE', 'CLOSING', '/food-waste', NULL
    FROM MealSession ms JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE ms.outlet_id = p_outlet AND ms.service_date = p_date
      AND COALESCE(ms.session_status, '') <> 'CANCELLED'
      AND NOT EXISTS (SELECT 1 FROM FoodWaste fw WHERE fw.session_id = ms.session_id);

    -- Staff whose attendance is not marked
    INSERT INTO tmp_auto_tasks
    SELECT 'AUTO:ATTENDANCE', CONCAT('Mark attendance for ', COUNT(*), ' staff member(s)'),
           'STAFF', 'OPENING', '/staff-attendance', NULL
    FROM Staff s
    WHERE s.outlet_id = p_outlet
      AND NOT EXISTS (SELECT 1 FROM StaffAttendance sa
                      WHERE sa.staff_id = s.staff_id AND sa.attendance_date = p_date)
    HAVING COUNT(*) > 0;

    -- Low-rated feedback of the day and the day before
    INSERT INTO tmp_auto_tasks
    SELECT CONCAT('AUTO:FEEDBACK:', f.feedback_id),
           CONCAT('Follow up ', f.rating, '-star feedback from ', c.customer_name),
           'FEEDBACK', 'CLOSING', CONCAT('/insights/feedback-intelligence?outlet_id=', p_outlet), NULL
    FROM Feedback f JOIN Customer c ON c.customer_id = f.customer_id
    WHERE c.outlet_id = p_outlet AND f.rating <= 2
      AND DATE(f.feedback_date) BETWEEN p_date - INTERVAL 1 DAY AND p_date;

    -- Purchases pending for more than 7 days
    INSERT INTO tmp_auto_tasks
    SELECT CONCAT('AUTO:PO:', p.purchase_id),
           CONCAT('Follow up pending purchase #', p.purchase_id, ' with ', s.supplier_name),
           'PURCHASE', 'OPENING', '/insights/supplier-reliability', NULL
    FROM Purchase p JOIN Supplier s ON s.supplier_id = p.supplier_id
    WHERE p.outlet_id = p_outlet
      AND UPPER(TRIM(COALESCE(p.purchase_status, 'PENDING'))) = 'PENDING'
      AND p.purchase_date < p_date - INTERVAL 7 DAY;

    SELECT * FROM tmp_auto_tasks;
END$$


-- Marks a checklist task done, or undoes it when it is already done.
-- Returns completed = 1 when the task is now done.
CREATE PROCEDURE sp_toggle_checklist_task(
    IN p_outlet INT, IN p_date DATE, IN p_task_key VARCHAR(100), IN p_title VARCHAR(255),
    IN p_completed_by VARCHAR(100), IN p_notes VARCHAR(255))
BEGIN
    IF NOT EXISTS (SELECT 1 FROM Outlet WHERE outlet_id = p_outlet) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Selected outlet does not exist.';
    END IF;
    IF p_date > CURDATE() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Tasks cannot be completed for a future date.';
    END IF;

    IF EXISTS (SELECT 1 FROM ChecklistCompletion
               WHERE outlet_id = p_outlet AND checklist_date = p_date AND task_key = p_task_key) THEN
        DELETE FROM ChecklistCompletion
        WHERE outlet_id = p_outlet AND checklist_date = p_date AND task_key = p_task_key;
        SELECT 0 AS completed;
    ELSE
        INSERT INTO ChecklistCompletion (outlet_id, checklist_date, task_key, task_title, completed_by, notes)
        VALUES (p_outlet, p_date, p_task_key, p_title, NULLIF(TRIM(p_completed_by), ''), NULLIF(TRIM(p_notes), ''));
        SELECT 1 AS completed;
    END IF;
END$$


-- =====================================================================
-- 3. QR FEEDBACK - validated, rate-limited submission in one transaction
-- * finds the customer by phone at the outlet, or registers a GUEST
-- * links the customer's latest order in the chosen session
-- * at most 3 submissions per phone number per outlet every 10 minutes
-- =====================================================================
CREATE PROCEDURE sp_submit_public_feedback(
    IN p_outlet INT, IN p_name VARCHAR(150), IN p_phone VARCHAR(20), IN p_email VARCHAR(100),
    IN p_session INT, IN p_item INT, IN p_rating INT, IN p_comments TEXT)
BEGIN
    DECLARE v_customer INT DEFAULT NULL;
    DECLARE v_order INT DEFAULT NULL;
    DECLARE v_new_customer BOOLEAN DEFAULT FALSE;

    IF NOT EXISTS (SELECT 1 FROM Outlet WHERE outlet_id = p_outlet) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This feedback link is not valid.';
    END IF;
    IF p_rating IS NULL OR p_rating NOT BETWEEN 1 AND 5 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Please choose a rating from 1 to 5 stars.';
    END IF;
    IF p_phone IS NULL OR p_phone NOT REGEXP '^[0-9]{10}$' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Phone number must contain exactly 10 digits.';
    END IF;
    IF p_session IS NOT NULL AND NOT EXISTS (SELECT 1 FROM MealSession
                                             WHERE session_id = p_session AND outlet_id = p_outlet) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select a valid meal session.';
    END IF;
    IF p_item IS NOT NULL AND NOT EXISTS (SELECT 1 FROM MenuItem
                                          WHERE item_id = p_item AND outlet_id = p_outlet) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select a valid food item.';
    END IF;

    IF (SELECT COUNT(*) FROM Feedback f JOIN Customer c ON c.customer_id = f.customer_id
        WHERE c.outlet_id = p_outlet AND c.phone = p_phone
          AND f.feedback_date >= NOW() - INTERVAL 10 MINUTE) >= 3 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Too many feedback submissions from this phone number. Please try again in a few minutes.';
    END IF;

    SELECT customer_id INTO v_customer
    FROM Customer WHERE outlet_id = p_outlet AND phone = p_phone
    ORDER BY customer_id LIMIT 1;

    IF v_customer IS NULL THEN
        INSERT INTO Customer (outlet_id, customer_name, customer_type, email, phone)
        VALUES (p_outlet, p_name, 'GUEST', NULLIF(TRIM(p_email), ''), p_phone);
        SET v_customer = LAST_INSERT_ID();
        SET v_new_customer = TRUE;
    END IF;

    IF p_session IS NOT NULL THEN
        SELECT order_id INTO v_order
        FROM CustomerOrder
        WHERE customer_id = v_customer AND session_id = p_session
        ORDER BY order_datetime DESC LIMIT 1;
    END IF;

    INSERT INTO Feedback (customer_id, session_id, order_id, item_id, rating, comments)
    VALUES (v_customer, p_session, v_order, p_item, p_rating, NULLIF(TRIM(p_comments), ''));

    SELECT LAST_INSERT_ID() AS feedback_id, v_customer AS customer_id, v_new_customer AS new_customer;
END$$


-- =====================================================================
-- 4. LOGIN SECURITY
-- =====================================================================

-- An account is locked after 5 failed logins within 15 minutes
-- (counted since the last successful login).
CREATE FUNCTION fn_login_locked(p_username VARCHAR(50))
RETURNS BOOLEAN
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_failures INT;

    SELECT COUNT(*) INTO v_failures
    FROM LoginAttempt la
    WHERE la.username = p_username
      AND la.was_successful = FALSE
      AND la.attempted_at >= NOW() - INTERVAL 15 MINUTE
      AND la.attempted_at > IFNULL((SELECT MAX(attempted_at) FROM LoginAttempt
                                    WHERE username = p_username AND was_successful = TRUE),
                                   '1970-01-01');

    RETURN v_failures >= 5;
END$$


CREATE PROCEDURE sp_record_login_attempt(IN p_username VARCHAR(50), IN p_ip VARCHAR(45), IN p_success BOOLEAN)
BEGIN
    INSERT INTO LoginAttempt (username, ip_address, was_successful)
    VALUES (LEFT(p_username, 50), p_ip, p_success);

    IF p_success THEN
        UPDATE AppUser SET last_login = NOW() WHERE username = p_username;
    END IF;
END$$


-- =====================================================================
-- 5. CUSTOMER SELF-SERVICE PORTAL
-- Results: 1 profile and totals, 2 recent orders, 3 meals attended, 4 feedback given
-- =====================================================================
CREATE PROCEDURE sp_customer_portal(IN p_customer INT)
BEGIN
    SELECT v.*, c.email, c.phone, c.created_at,
           (SELECT COUNT(*) FROM Feedback f WHERE f.customer_id = p_customer) AS feedback_count,
           (SELECT COUNT(*) FROM MealAttendance ma WHERE ma.customer_id = p_customer) AS meals_attended
    FROM vw_customer_visit_summary v
    JOIN Customer c ON c.customer_id = v.customer_id
    WHERE v.customer_id = p_customer;

    SELECT f.order_id, f.order_datetime, f.order_type, f.order_status, f.total_amount,
           GROUP_CONCAT(CONCAT(mi.item_name, ' x ', oi.quantity) ORDER BY mi.item_name SEPARATOR ', ') AS items,
           EXISTS (SELECT 1 FROM Feedback fb WHERE fb.order_id = f.order_id) AS has_feedback
    FROM vw_order_facts f
    LEFT JOIN OrderItem oi ON oi.order_id = f.order_id
    LEFT JOIN MenuItem mi ON mi.item_id = oi.item_id
    WHERE f.customer_id = p_customer
    GROUP BY f.order_id, f.order_datetime, f.order_type, f.order_status, f.total_amount
    ORDER BY f.order_datetime DESC
    LIMIT 25;

    SELECT ms.service_date, mt.meal_name, ma.attendance_status, ma.attendance_time
    FROM MealAttendance ma
    JOIN MealSession ms ON ms.session_id = ma.session_id
    JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE ma.customer_id = p_customer
    ORDER BY ms.service_date DESC, ms.start_time DESC
    LIMIT 25;

    SELECT feedback_id, feedback_date, item_name, rating, comments, sentiment_label
    FROM vw_feedback_analysis
    WHERE customer_id = p_customer
    ORDER BY feedback_date DESC
    LIMIT 25;
END$$


-- Feedback from a logged-in customer about one of their own orders
CREATE PROCEDURE sp_customer_submit_feedback(
    IN p_customer INT, IN p_order INT, IN p_item INT, IN p_rating INT, IN p_comments TEXT)
BEGIN
    DECLARE v_session INT;

    IF p_rating IS NULL OR p_rating NOT BETWEEN 1 AND 5 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Please choose a rating from 1 to 5 stars.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM CustomerOrder WHERE order_id = p_order AND customer_id = p_customer) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can only review your own orders.';
    END IF;
    IF EXISTS (SELECT 1 FROM Feedback WHERE order_id = p_order AND customer_id = p_customer) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You have already reviewed this order.';
    END IF;
    IF p_item IS NOT NULL AND NOT EXISTS (SELECT 1 FROM OrderItem WHERE order_id = p_order AND item_id = p_item) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select an item from this order.';
    END IF;

    SELECT session_id INTO v_session FROM CustomerOrder WHERE order_id = p_order;

    INSERT INTO Feedback (customer_id, session_id, order_id, item_id, rating, comments)
    VALUES (p_customer, v_session, p_order, p_item, p_rating, NULLIF(TRIM(p_comments), ''));

    SELECT LAST_INSERT_ID() AS feedback_id;
END$$

DELIMITER ;
