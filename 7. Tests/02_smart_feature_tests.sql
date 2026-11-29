USE MessMind;

-- =====================================================================
-- MESSMIND AUTOMATED SQL TESTS
-- ---------------------------------------------------------------------
-- Run the whole file. Every check calls sp_assert; the first failing
-- check stops the script with "TEST FAILED: <name>". When everything
-- passes the last line shows ALL SQL TESTS PASSED.
--
-- Tests that change data run inside a transaction that is rolled back,
-- so this file can be run on a real database safely.
-- =====================================================================

DROP PROCEDURE IF EXISTS sp_assert;
DROP PROCEDURE IF EXISTS sp_run_messmind_tests;

DELIMITER $$

CREATE PROCEDURE sp_assert(IN p_condition BOOLEAN, IN p_name VARCHAR(200))
BEGIN
    DECLARE v_message VARCHAR(255);
    IF p_condition IS NULL OR NOT p_condition THEN
        SET v_message = LEFT(CONCAT('TEST FAILED: ', p_name), 255);
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_message;
    END IF;
END$$


CREATE PROCEDURE sp_run_messmind_tests()
BEGIN
    DECLARE v_count INT;
    DECLARE v_value DECIMAL(10,2);
    DECLARE v_text VARCHAR(255);
    DECLARE v_error VARCHAR(255) DEFAULT NULL;
    DECLARE v_outlet INT;
    DECLARE v_customer INT;
    DECLARE v_before INT;
    DECLARE v_tests INT DEFAULT 0;

    -- ---------- 1. Scoring functions ----------
    CALL sp_assert(fn_pct(25, 200) = 12.50, 'fn_pct basic');                         SET v_tests = v_tests + 1;
    CALL sp_assert(fn_pct(5, 0) = 0, 'fn_pct divide by zero');                       SET v_tests = v_tests + 1;
    CALL sp_assert(fn_clamp(150, 0, 100) = 100, 'fn_clamp upper');                   SET v_tests = v_tests + 1;
    CALL sp_assert(fn_grade(85) = 'A' AND fn_grade(84.9) = 'B' AND fn_grade(10) = 'E', 'fn_grade boundaries'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_grade(NULL) = 'N/A', 'fn_grade null');                         SET v_tests = v_tests + 1;
    CALL sp_assert(fn_waste_score(0, NULL) = 90.0, 'waste score: 0% waste, no history'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_waste_score(40, 40) = 10.0, 'waste score: 40% waste unchanged');  SET v_tests = v_tests + 1;
    CALL sp_assert(fn_waste_score(10, 12) = 72.0, 'waste score: improving');           SET v_tests = v_tests + 1;
    CALL sp_assert(fn_attendance_credit('HALF_DAY') = 0.5 AND fn_attendance_credit('late') = 1
                   AND fn_attendance_credit('ABSENT') = 0, 'attendance credit');     SET v_tests = v_tests + 1;
    CALL sp_assert(fn_supplier_score(0, 0, 0, 0, NULL) IS NULL, 'supplier score without purchases'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_supplier_score(10, 10, 0, 0, 0) = 100.0, 'supplier score perfect'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_supplier_score(2, 2, 0, 0, 0) < 100, 'supplier score low history pulled to 60'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_forecast_confidence(10, 0.1) = 'High' AND fn_forecast_confidence(2, 0.1) = 'Low', 'forecast confidence'); SET v_tests = v_tests + 1;

    -- ---------- 2. Sentiment ----------
    CALL sp_assert(fn_text_sentiment('Delicious and hot') = 1, 'sentiment positive');        SET v_tests = v_tests + 1;
    CALL sp_assert(fn_text_sentiment('cold and stale') = -1, 'sentiment negative');          SET v_tests = v_tests + 1;
    CALL sp_assert(fn_text_sentiment('The food was not good') < 0, 'sentiment negation');    SET v_tests = v_tests + 1;
    CALL sp_assert(fn_text_sentiment('The table is blue') IS NULL, 'sentiment no keywords'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_text_sentiment('It isn''t tasty') < 0, 'sentiment apostrophe negation'); SET v_tests = v_tests + 1;
    CALL sp_assert(fn_sentiment_label(fn_feedback_sentiment(1, 'Excellent')) <> 'Positive', 'rating outweighs text'); SET v_tests = v_tests + 1;

    -- ---------- 3. Views are consistent with base tables ----------
    SELECT COUNT(*) INTO v_count FROM vw_session_summary;
    CALL sp_assert(v_count = (SELECT COUNT(*) FROM MealSession), 'one summary row per session'); SET v_tests = v_tests + 1;

    SELECT COUNT(*) INTO v_count FROM vw_order_facts;
    CALL sp_assert(v_count = (SELECT COUNT(*) FROM CustomerOrder), 'one fact row per order');  SET v_tests = v_tests + 1;

    SELECT IFNULL(SUM(quantity), 0) INTO v_value FROM vw_item_sales;
    CALL sp_assert(v_value = (SELECT IFNULL(SUM(oi.quantity), 0) FROM OrderItem oi
                              JOIN CustomerOrder co ON co.order_id = oi.order_id
                              WHERE COALESCE(co.order_status, '') <> 'CANCELLED'),
                   'item sales exclude cancelled orders');                           SET v_tests = v_tests + 1;

    SELECT COUNT(*) INTO v_count FROM vw_latest_ingredient_price;
    CALL sp_assert(v_count = (SELECT COUNT(DISTINCT pi.ingredient_id) FROM PurchaseItem pi
                              JOIN Purchase p ON p.purchase_id = pi.purchase_id
                              WHERE UPPER(TRIM(p.purchase_status)) = 'RECEIVED'),
                   'one latest price per purchased ingredient');                    SET v_tests = v_tests + 1;

    SELECT COUNT(*) INTO v_count FROM FoodWaste
    WHERE prepared_quantity <> consumed_quantity + wasted_quantity;
    CALL sp_assert(v_count = 0, 'waste rows balance (prepared = consumed + wasted)'); SET v_tests = v_tests + 1;

    SELECT COUNT(*) INTO v_count FROM Ingredient WHERE stock_quantity < 0;
    CALL sp_assert(v_count = 0, 'no negative stock');                               SET v_tests = v_tests + 1;

    -- ---------- 4. Analytics procedures run and build their tables ----------
    CALL sp_build_forecast(CURDATE() + INTERVAL 1 DAY, NULL);
    SELECT COUNT(*) INTO v_count FROM tmp_forecast WHERE meals_pred < 0 OR meals_low > meals_pred OR meals_high < meals_pred;
    CALL sp_assert(v_count = 0, 'forecast range contains the prediction');          SET v_tests = v_tests + 1;
    SELECT COUNT(*) INTO v_count FROM tmp_forecast WHERE weekday_factor NOT BETWEEN 0.7 AND 1.4;
    CALL sp_assert(v_count = 0, 'weekday factor limited to 0.7 - 1.4');             SET v_tests = v_tests + 1;
    SELECT COUNT(*) INTO v_count FROM tmp_forecast WHERE accuracy NOT BETWEEN 0 AND 100;
    CALL sp_assert(v_count = 0, 'forecast accuracy between 0 and 100');             SET v_tests = v_tests + 1;

    CALL sp_build_reorder(NULL, 3, 7);
    SELECT COUNT(*) INTO v_count FROM tmp_reorder WHERE priority = 'OK' AND suggested_quantity <> 0;
    CALL sp_assert(v_count = 0, 'no order quantity for healthy stock');             SET v_tests = v_tests + 1;
    SELECT COUNT(*) INTO v_count FROM tmp_reorder WHERE stock_quantity <= reorder_level AND priority <> 'CRITICAL';
    CALL sp_assert(v_count = 0, 'stock at or below reorder level is CRITICAL');     SET v_tests = v_tests + 1;
    CALL sp_assert((SELECT COUNT(*) FROM tmp_reorder) = (SELECT COUNT(*) FROM Ingredient), 'one reorder row per ingredient'); SET v_tests = v_tests + 1;

    CALL sp_build_outlet_metrics(CURDATE() - INTERVAL 29 DAY, CURDATE());
    CALL sp_assert((SELECT COUNT(*) FROM tmp_outlet_metrics) = (SELECT COUNT(*) FROM Outlet), 'one metrics row per outlet'); SET v_tests = v_tests + 1;
    SELECT COUNT(*) INTO v_count FROM tmp_outlet_metrics WHERE fulfilment NOT BETWEEN 0 AND 100 OR inventory_health NOT BETWEEN 0 AND 100;
    CALL sp_assert(v_count = 0, 'outlet percentages between 0 and 100');           SET v_tests = v_tests + 1;

    CALL sp_build_waste_scores(CURDATE() - INTERVAL 29 DAY, CURDATE());
    SELECT COUNT(*) INTO v_count FROM tmp_waste_scores WHERE score NOT BETWEEN 0 AND 100;
    CALL sp_assert(v_count = 0, 'waste scores between 0 and 100');                  SET v_tests = v_tests + 1;

    CALL sp_build_anomalies(14, 2.5);
    SELECT COUNT(*) INTO v_count FROM tmp_anomalies WHERE severity NOT IN ('CRITICAL', 'WARNING', 'INFO');
    CALL sp_assert(v_count = 0, 'anomaly severities valid');                        SET v_tests = v_tests + 1;

    -- ---------- 5. Data-changing behaviour (rolled back) ----------
    START TRANSACTION;

    SELECT MIN(outlet_id) INTO v_outlet FROM Outlet;

    -- Notifications are never duplicated
    CALL sp_generate_notifications();
    SELECT COUNT(*) INTO v_before FROM Notification;
    CALL sp_generate_notifications();
    CALL sp_assert((SELECT COUNT(*) FROM Notification) = v_before, 'notifications are not duplicated'); SET v_tests = v_tests + 1;

    -- Audit trigger records who changed what
    SET @app_user = 'sql-test';
    SELECT MIN(customer_id) INTO v_customer FROM Customer;
    UPDATE Customer SET customer_name = CONCAT(customer_name, ' X') WHERE customer_id = v_customer;
    CALL sp_assert(EXISTS (SELECT 1 FROM AuditLog WHERE table_name = 'Customer' AND record_id = v_customer
                           AND action = 'UPDATE' AND changed_by = 'sql-test'), 'audit trigger on update'); SET v_tests = v_tests + 1;

    -- An update that changes nothing is not logged
    SELECT COUNT(*) INTO v_before FROM AuditLog;
    UPDATE Customer SET customer_name = customer_name WHERE customer_id = v_customer;
    CALL sp_assert((SELECT COUNT(*) FROM AuditLog) = v_before, 'no audit row for unchanged update'); SET v_tests = v_tests + 1;
    SET @app_user = NULL;

    -- QR feedback: valid submission registers a guest and stores feedback
    CALL sp_submit_public_feedback(v_outlet, 'Sql Test Guest', '9999900001', NULL, NULL, NULL, 2, 'Food was cold');
    CALL sp_assert(EXISTS (SELECT 1 FROM Customer WHERE phone = '9999900001' AND customer_type = 'GUEST'), 'QR feedback registers guest'); SET v_tests = v_tests + 1;

    -- QR feedback: invalid phone is rejected
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLSTATE '45000' SET v_error = 'rejected';
        SET v_error = NULL;
        CALL sp_submit_public_feedback(v_outlet, 'Bad Phone', '123', NULL, NULL, NULL, 5, NULL);
    END;
    CALL sp_assert(v_error = 'rejected', 'QR feedback rejects invalid phone');      SET v_tests = v_tests + 1;

    -- QR feedback: rate limit after 3 submissions in 10 minutes
    CALL sp_submit_public_feedback(v_outlet, 'Sql Test Guest', '9999900001', NULL, NULL, NULL, 4, NULL);
    CALL sp_submit_public_feedback(v_outlet, 'Sql Test Guest', '9999900001', NULL, NULL, NULL, 4, NULL);
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLSTATE '45000' SET v_error = 'limited';
        SET v_error = NULL;
        CALL sp_submit_public_feedback(v_outlet, 'Sql Test Guest', '9999900001', NULL, NULL, NULL, 4, NULL);
    END;
    CALL sp_assert(v_error = 'limited', 'QR feedback rate limit');                 SET v_tests = v_tests + 1;

    -- Checklist toggle: on, then off
    CALL sp_toggle_checklist_task(v_outlet, CURDATE(), 'STD:999999', 'Test task', 'tester', NULL);
    CALL sp_assert(EXISTS (SELECT 1 FROM ChecklistCompletion WHERE task_key = 'STD:999999'), 'checklist task completed'); SET v_tests = v_tests + 1;
    CALL sp_toggle_checklist_task(v_outlet, CURDATE(), 'STD:999999', 'Test task', 'tester', NULL);
    CALL sp_assert(NOT EXISTS (SELECT 1 FROM ChecklistCompletion WHERE task_key = 'STD:999999'), 'checklist task undone'); SET v_tests = v_tests + 1;

    -- Login lockout after 5 failures
    CALL sp_record_login_attempt('sql-test-user', '127.0.0.1', FALSE);
    CALL sp_record_login_attempt('sql-test-user', '127.0.0.1', FALSE);
    CALL sp_record_login_attempt('sql-test-user', '127.0.0.1', FALSE);
    CALL sp_record_login_attempt('sql-test-user', '127.0.0.1', FALSE);
    CALL sp_assert(fn_login_locked('sql-test-user') = FALSE, 'not locked after 4 failures'); SET v_tests = v_tests + 1;
    CALL sp_record_login_attempt('sql-test-user', '127.0.0.1', FALSE);
    CALL sp_assert(fn_login_locked('sql-test-user') = TRUE, 'locked after 5 failures');      SET v_tests = v_tests + 1;

    -- Stock trigger still protects stock (existing business rule)
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLSTATE '45000' SET v_error = 'blocked';
        SET v_error = NULL;
        INSERT INTO CustomerOrder (outlet_id, order_status, total_amount) VALUES (v_outlet, 'PLACED', 0);
        INSERT INTO OrderItem (order_id, item_id, quantity, unit_price)
        SELECT LAST_INSERT_ID(), mii.item_id, 100000, 1
        FROM MenuItemIngredient mii JOIN MenuItem mi ON mi.item_id = mii.item_id
        WHERE mi.outlet_id = v_outlet LIMIT 1;
    END;
    CALL sp_assert(v_error = 'blocked', 'stock trigger blocks impossible order');  SET v_tests = v_tests + 1;

    -- AppUser role rule (CHECK constraint)
    BEGIN
        DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET v_error = 'check';
        SET v_error = NULL;
        INSERT INTO AppUser (username, password_hash, full_name, role) VALUES ('bad-role', 'x', 'x', 'OWNER');
    END;
    CALL sp_assert(v_error = 'check', 'AppUser role CHECK constraint');            SET v_tests = v_tests + 1;

    ROLLBACK;

    SELECT CONCAT('ALL SQL TESTS PASSED (', v_tests, ' checks)') AS result;
END$$

DELIMITER ;

CALL sp_run_messmind_tests();
