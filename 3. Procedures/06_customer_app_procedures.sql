-- =====================================================================
-- MessMind - Customer app procedures (orders, demo payments, home screen)
-- =====================================================================
-- Every rule lives here: prices always come from MenuItem (never from the
-- phone), stock is checked against the recipe, a customer can only see and
-- change their own orders, and payments are DEMO records only.
--
--   sp_customer_home              home screen: profile, live orders, stats
--   sp_customer_order_slots       "order now" + upcoming meal sessions
--   sp_customer_menu              items for a slot, with stock + ratings
--   sp_customer_place_order       creates the order from a JSON cart
--   sp_customer_orders            order history with payment status
--   sp_customer_order_detail      one order: header, lines, payment
--   sp_customer_pay_order         DEMO payment (no money is moved)
--   sp_customer_cancel_order      cancel a placed order, restore stock
--   vw_order_payment_status       every order with its payment status
-- =====================================================================

USE MessMind;

DROP VIEW IF EXISTS vw_order_payment_status;
DROP PROCEDURE IF EXISTS sp_customer_home;
DROP PROCEDURE IF EXISTS sp_customer_order_slots;
DROP PROCEDURE IF EXISTS sp_customer_menu;
DROP PROCEDURE IF EXISTS sp_customer_place_order;
DROP PROCEDURE IF EXISTS sp_customer_orders;
DROP PROCEDURE IF EXISTS sp_customer_order_detail;
DROP PROCEDURE IF EXISTS sp_customer_pay_order;
DROP PROCEDURE IF EXISTS sp_customer_cancel_order;
DROP FUNCTION IF EXISTS fn_item_portions_left;
DROP FUNCTION IF EXISTS fn_customer_outlet;


CREATE VIEW vw_order_payment_status AS
SELECT co.order_id, co.outlet_id, co.customer_id, co.order_status, co.total_amount,
       CASE
           WHEN p.payment_status = 'PAID' THEN 'PAID'
           WHEN p.payment_status = 'REFUNDED' THEN 'REFUNDED'
           WHEN co.order_status = 'CANCELLED' THEN 'NOT_REQUIRED'
           WHEN co.order_status = 'COMPLETED' AND p.payment_id IS NULL
                AND co.order_datetime < CURDATE() THEN 'SETTLED_AT_COUNTER'
           ELSE 'UNPAID'
       END AS payment_status,
       p.payment_method, p.reference_no, p.paid_at, p.is_demo
FROM CustomerOrder co
LEFT JOIN OrderPayment p ON p.order_id = co.order_id;


DELIMITER $$

-- How many portions of an item the current stock allows (NULL = no recipe, not limited)
CREATE FUNCTION fn_item_portions_left(p_item INT)
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_left INT;
    SELECT MIN(FLOOR(i.stock_quantity / mii.quantity_required))
      INTO v_left
    FROM MenuItemIngredient mii
    JOIN Ingredient i ON i.ingredient_id = mii.ingredient_id
    WHERE mii.item_id = p_item AND mii.quantity_required > 0;
    RETURN IF(v_left IS NULL, NULL, GREATEST(v_left, 0));
END$$


CREATE FUNCTION fn_customer_outlet(p_customer INT)
RETURNS INT
READS SQL DATA
BEGIN
    DECLARE v_outlet INT;
    SELECT outlet_id INTO v_outlet FROM Customer WHERE customer_id = p_customer;
    RETURN v_outlet;
END$$


-- ---------------------------------------------------------------------
-- Home screen
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_home(IN p_customer INT)
BEGIN
    -- 1. profile + outlet
    SELECT c.customer_id, c.customer_name, c.phone, c.email, c.customer_type,
           o.outlet_id, o.outlet_name, org.organization_name
    FROM Customer c
    JOIN Outlet o ON o.outlet_id = c.outlet_id
    JOIN Organization org ON org.organization_id = o.organization_id
    WHERE c.customer_id = p_customer;

    -- 2. live orders (not finished yet), newest first
    SELECT co.order_id, co.order_datetime, co.order_type, co.order_status, co.total_amount,
           ps.payment_status, mt.meal_name, ms.service_date, ms.start_time,
           GROUP_CONCAT(CONCAT(mi.item_name, ' × ', oi.quantity) ORDER BY mi.item_name SEPARATOR ', ') AS items_text
    FROM CustomerOrder co
    JOIN vw_order_payment_status ps ON ps.order_id = co.order_id
    LEFT JOIN MealSession ms ON ms.session_id = co.session_id
    LEFT JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    LEFT JOIN OrderItem oi ON oi.order_id = co.order_id
    LEFT JOIN MenuItem mi ON mi.item_id = oi.item_id
    WHERE co.customer_id = p_customer
      AND (co.order_status IN ('PLACED', 'PREPARING')
           OR (ps.payment_status = 'UNPAID' AND co.order_status <> 'CANCELLED'))
    GROUP BY co.order_id, co.order_datetime, co.order_type, co.order_status, co.total_amount,
             ps.payment_status, mt.meal_name, ms.service_date, ms.start_time
    ORDER BY co.order_datetime DESC
    LIMIT 5;

    -- 3. stats
    SELECT COUNT(*) AS total_orders,
           COALESCE(SUM(CASE WHEN co.order_status <> 'CANCELLED' THEN co.total_amount END), 0) AS total_spent,
           COALESCE(SUM(co.order_datetime >= DATE_FORMAT(CURDATE(), '%Y-%m-01')
                        AND co.order_status <> 'CANCELLED'), 0) AS orders_this_month,
           (SELECT COUNT(*) FROM Feedback f WHERE f.customer_id = p_customer) AS reviews_given,
           (SELECT COUNT(*) FROM CustomerOrder c2
             WHERE c2.customer_id = p_customer AND c2.order_status = 'COMPLETED'
               AND NOT EXISTS (SELECT 1 FROM Feedback f2 WHERE f2.order_id = c2.order_id)) AS to_review,
           (SELECT mi.item_name
              FROM OrderItem oi JOIN CustomerOrder c3 ON c3.order_id = oi.order_id
              JOIN MenuItem mi ON mi.item_id = oi.item_id
             WHERE c3.customer_id = p_customer AND c3.order_status <> 'CANCELLED'
             GROUP BY mi.item_id, mi.item_name
             ORDER BY SUM(oi.quantity) DESC, mi.item_name LIMIT 1) AS favourite_item
    FROM CustomerOrder co
    WHERE co.customer_id = p_customer;
END$$


-- ---------------------------------------------------------------------
-- When can the customer order? "Order now" + meal sessions of the next
-- 7 days that have not finished.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_order_slots(IN p_customer INT)
BEGIN
    DECLARE v_outlet INT DEFAULT fn_customer_outlet(p_customer);

    SELECT ms.session_id, ms.service_date, ms.start_time, ms.end_time, mt.meal_name, m.menu_name,
           CASE
               WHEN ms.service_date = CURDATE() AND CURTIME() BETWEEN ms.start_time AND ms.end_time THEN 'SERVING NOW'
               WHEN ms.service_date = CURDATE() THEN 'TODAY'
               WHEN ms.service_date = CURDATE() + INTERVAL 1 DAY THEN 'TOMORROW'
               ELSE UPPER(DATE_FORMAT(ms.service_date, '%a %d %b'))
           END AS slot_label
    FROM MealSession ms
    JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    LEFT JOIN Menu m ON m.menu_id = ms.menu_id
    WHERE ms.outlet_id = v_outlet
      AND ms.session_status NOT IN ('COMPLETED', 'CANCELLED')
      AND ms.service_date BETWEEN CURDATE() AND CURDATE() + INTERVAL 7 DAY
      AND (ms.service_date > CURDATE() OR ms.end_time IS NULL OR ms.end_time > CURTIME())
    ORDER BY ms.service_date, ms.start_time
    LIMIT 14;
END$$


-- ---------------------------------------------------------------------
-- Menu for a slot (p_session NULL = order now = every available item).
-- A session with a planned menu shows only that menu's items.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_menu(IN p_customer INT, IN p_session INT)
BEGIN
    DECLARE v_outlet INT DEFAULT fn_customer_outlet(p_customer);
    DECLARE v_menu INT DEFAULT NULL;

    IF p_session IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM MealSession WHERE session_id = p_session AND outlet_id = v_outlet
                         AND session_status NOT IN ('COMPLETED', 'CANCELLED')) THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This meal is not open for orders.';
        END IF;
        SELECT menu_id INTO v_menu FROM MealSession WHERE session_id = p_session;
        IF NOT EXISTS (SELECT 1 FROM MenuDetails WHERE menu_id = v_menu) THEN
            SET v_menu = NULL;
        END IF;
    END IF;

    SELECT mi.item_id, mi.item_name, COALESCE(NULLIF(mi.category, ''), 'Other') AS category,
           mi.description, mi.selling_price,
           LEAST(COALESCE(fn_item_portions_left(mi.item_id), 20), 20) AS max_quantity,
           ROUND(r.avg_rating, 1) AS avg_rating, COALESCE(r.reviews, 0) AS reviews,
           COALESCE(pop.sold_30d, 0) AS sold_30d,
           (pop.sold_rank = 1 AND pop.sold_30d > 0) AS is_bestseller
    FROM MenuItem mi
    LEFT JOIN (
        SELECT item_id, AVG(rating) AS avg_rating, COUNT(*) AS reviews
        FROM Feedback WHERE item_id IS NOT NULL GROUP BY item_id
    ) r ON r.item_id = mi.item_id
    LEFT JOIN (
        SELECT oi.item_id, SUM(oi.quantity) AS sold_30d,
               RANK() OVER (ORDER BY SUM(oi.quantity) DESC) AS sold_rank
        FROM OrderItem oi
        JOIN CustomerOrder co ON co.order_id = oi.order_id
        WHERE co.outlet_id = v_outlet AND co.order_status <> 'CANCELLED'
          AND co.order_datetime >= NOW() - INTERVAL 30 DAY
        GROUP BY oi.item_id
    ) pop ON pop.item_id = mi.item_id
    WHERE mi.outlet_id = v_outlet
      AND mi.is_available = TRUE
      AND (v_menu IS NULL OR mi.item_id IN (SELECT item_id FROM MenuDetails WHERE menu_id = v_menu))
    ORDER BY category, is_bestseller DESC, mi.item_name;
END$$


-- ---------------------------------------------------------------------
-- Place an order from a JSON cart: [{"item_id": 1, "qty": 2}, ...]
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_place_order(
    IN p_customer INT,
    IN p_session INT,
    IN p_order_type VARCHAR(30),
    IN p_cart JSON
)
BEGIN
    DECLARE v_outlet INT DEFAULT fn_customer_outlet(p_customer);
    DECLARE v_order INT;
    DECLARE v_lines INT;
    DECLARE v_bad_item VARCHAR(150);
    DECLARE v_total DECIMAL(12,2);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF v_outlet IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Your customer profile was not found.';
    END IF;
    SET p_order_type = UPPER(TRIM(IFNULL(p_order_type, 'DINE_IN')));
    IF p_order_type NOT IN ('DINE_IN', 'TAKEAWAY') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Choose Dine in or Takeaway.';
    END IF;
    IF p_cart IS NULL OR JSON_TYPE(p_cart) <> 'ARRAY' OR JSON_LENGTH(p_cart) = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Your cart is empty.';
    END IF;
    IF p_session IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM MealSession
        WHERE session_id = p_session AND outlet_id = v_outlet
          AND session_status NOT IN ('COMPLETED', 'CANCELLED')
          AND service_date BETWEEN CURDATE() AND CURDATE() + INTERVAL 7 DAY
          AND (service_date > CURDATE() OR end_time IS NULL OR end_time > CURTIME())) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This meal is no longer open for orders.';
    END IF;

    -- Cart lines, duplicates merged
    DROP TEMPORARY TABLE IF EXISTS tmp_cart;
    CREATE TEMPORARY TABLE tmp_cart (item_id INT PRIMARY KEY, qty INT NOT NULL);
    INSERT INTO tmp_cart (item_id, qty)
    SELECT jt.item_id, SUM(jt.qty)
    FROM JSON_TABLE(p_cart, '$[*]' COLUMNS (
            item_id INT PATH '$.item_id' NULL ON ERROR,
            qty INT PATH '$.qty' NULL ON ERROR)) AS jt
    WHERE jt.item_id IS NOT NULL
    GROUP BY jt.item_id;

    SELECT COUNT(*) INTO v_lines FROM tmp_cart;
    IF v_lines = 0 OR v_lines > 20 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Your cart is empty.';
    END IF;
    IF EXISTS (SELECT 1 FROM tmp_cart WHERE qty IS NULL OR qty < 1 OR qty > 20) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Each item can be ordered 1 to 20 times.';
    END IF;

    -- Every item must belong to this outlet and be available
    SET v_bad_item = NULL;
    SELECT COALESCE(mi.item_name, 'An item') INTO v_bad_item
    FROM tmp_cart t
    LEFT JOIN MenuItem mi ON mi.item_id = t.item_id AND mi.outlet_id = v_outlet
    WHERE mi.item_id IS NULL OR mi.is_available = FALSE
    LIMIT 1;
    IF v_bad_item IS NOT NULL THEN
        SET @msg = CONCAT(v_bad_item, ' is not available right now. Please remove it from your cart.');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = @msg;
    END IF;

    -- Enough ingredients? (friendlier than the stock trigger's message)
    SET v_bad_item = NULL;
    SELECT mi.item_name INTO v_bad_item
    FROM tmp_cart t
    JOIN MenuItem mi ON mi.item_id = t.item_id
    WHERE fn_item_portions_left(t.item_id) IS NOT NULL
      AND fn_item_portions_left(t.item_id) < t.qty
    LIMIT 1;
    IF v_bad_item IS NOT NULL THEN
        SET @msg = CONCAT('Sorry, only a few portions of ', v_bad_item,
                          ' are left. Please reduce the quantity.');
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = @msg;
    END IF;

    SELECT SUM(t.qty * mi.selling_price) INTO v_total
    FROM tmp_cart t JOIN MenuItem mi ON mi.item_id = t.item_id;

    START TRANSACTION;

    INSERT INTO CustomerOrder (outlet_id, customer_id, session_id, order_datetime,
                               order_type, order_status, total_amount)
    VALUES (v_outlet, p_customer, p_session, NOW(), p_order_type, 'PLACED', v_total);
    SET v_order = LAST_INSERT_ID();

    -- Prices are taken from MenuItem; the stock triggers deduct ingredients
    INSERT INTO OrderItem (order_id, item_id, quantity, unit_price)
    SELECT v_order, t.item_id, t.qty, mi.selling_price
    FROM tmp_cart t JOIN MenuItem mi ON mi.item_id = t.item_id;

    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    SELECT v_outlet, 'ORDERS', 'INFO',
           CONCAT('New app order #', v_order, ' - ₹', FORMAT(v_total, 0)),
           CONCAT(c.customer_name, ' ordered from the customer app (',
                  REPLACE(p_order_type, '_', ' '), ').'),
           '/orders', CONCAT('APPORDER:', v_order)
    FROM Customer c WHERE c.customer_id = p_customer;

    COMMIT;
    DROP TEMPORARY TABLE IF EXISTS tmp_cart;

    SELECT v_order AS order_id, v_total AS total_amount;
END$$


-- ---------------------------------------------------------------------
-- Order history
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_orders(IN p_customer INT, IN p_limit INT)
BEGIN
    SELECT co.order_id, co.order_datetime, co.order_type, co.order_status, co.total_amount,
           ps.payment_status, ps.payment_method,
           mt.meal_name, ms.service_date,
           GROUP_CONCAT(CONCAT(mi.item_name, ' × ', oi.quantity) ORDER BY mi.item_name SEPARATOR ', ') AS items_text,
           SUM(oi.quantity) AS item_count,
           MAX(fb.rating) AS my_rating
    FROM CustomerOrder co
    JOIN vw_order_payment_status ps ON ps.order_id = co.order_id
    LEFT JOIN MealSession ms ON ms.session_id = co.session_id
    LEFT JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    LEFT JOIN OrderItem oi ON oi.order_id = co.order_id
    LEFT JOIN MenuItem mi ON mi.item_id = oi.item_id
    LEFT JOIN Feedback fb ON fb.order_id = co.order_id AND fb.customer_id = p_customer
    WHERE co.customer_id = p_customer
    GROUP BY co.order_id, co.order_datetime, co.order_type, co.order_status, co.total_amount,
             ps.payment_status, ps.payment_method, mt.meal_name, ms.service_date
    ORDER BY co.order_datetime DESC
    LIMIT p_limit;
END$$


CREATE PROCEDURE sp_customer_order_detail(IN p_customer INT, IN p_order INT)
BEGIN
    IF NOT EXISTS (SELECT 1 FROM CustomerOrder WHERE order_id = p_order AND customer_id = p_customer) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order not found.';
    END IF;

    SELECT co.order_id, co.order_datetime, co.order_type, co.order_status, co.total_amount,
           ps.payment_status, ps.payment_method, ps.reference_no, ps.paid_at, ps.is_demo,
           mt.meal_name, ms.service_date, ms.start_time, ms.end_time,
           o.outlet_name,
           (SELECT rating FROM Feedback f WHERE f.order_id = co.order_id AND f.customer_id = p_customer LIMIT 1) AS my_rating
    FROM CustomerOrder co
    JOIN vw_order_payment_status ps ON ps.order_id = co.order_id
    JOIN Outlet o ON o.outlet_id = co.outlet_id
    LEFT JOIN MealSession ms ON ms.session_id = co.session_id
    LEFT JOIN MealType mt ON mt.meal_type_id = ms.meal_type_id
    WHERE co.order_id = p_order;

    SELECT oi.item_id, mi.item_name, oi.quantity, oi.unit_price, oi.quantity * oi.unit_price AS line_total
    FROM OrderItem oi JOIN MenuItem mi ON mi.item_id = oi.item_id
    WHERE oi.order_id = p_order
    ORDER BY mi.item_name;
END$$


-- ---------------------------------------------------------------------
-- DEMO payment: records the chosen method; no money is moved.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_pay_order(IN p_customer INT, IN p_order INT, IN p_method VARCHAR(20))
BEGIN
    DECLARE v_status VARCHAR(30);
    DECLARE v_total DECIMAL(12,2);
    DECLARE v_ref VARCHAR(40);

    SELECT order_status, total_amount INTO v_status, v_total
    FROM CustomerOrder WHERE order_id = p_order AND customer_id = p_customer;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order not found.';
    END IF;
    IF v_status = 'CANCELLED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This order was cancelled - nothing to pay.';
    END IF;
    IF EXISTS (SELECT 1 FROM OrderPayment WHERE order_id = p_order) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This order is already paid.';
    END IF;
    SET p_method = UPPER(TRIM(IFNULL(p_method, '')));
    IF p_method NOT IN ('UPI', 'CARD', 'CASH') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Choose UPI, Card or Cash.';
    END IF;

    SET v_ref = CONCAT('DEMO-', p_order, '-', UPPER(LEFT(REPLACE(UUID(), '-', ''), 6)));

    INSERT INTO OrderPayment (order_id, amount, payment_method, payment_status, reference_no, is_demo)
    VALUES (p_order, v_total, p_method, 'PAID', v_ref, TRUE);

    SELECT v_ref AS reference_no, v_total AS amount, p_method AS payment_method;
END$$


-- ---------------------------------------------------------------------
-- Customer cancels an order that the kitchen has not started yet.
-- Ingredients go back into stock; a demo payment is marked refunded.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_customer_cancel_order(IN p_customer INT, IN p_order INT)
BEGIN
    DECLARE v_status VARCHAR(30);

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    SELECT order_status INTO v_status
    FROM CustomerOrder WHERE order_id = p_order AND customer_id = p_customer;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Order not found.';
    END IF;
    IF v_status <> 'PLACED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
            'The kitchen has already started this order, so it can no longer be cancelled.';
    END IF;

    START TRANSACTION;

    UPDATE Ingredient i
    JOIN (
        SELECT mii.ingredient_id, SUM(mii.quantity_required * oi.quantity) AS give_back
        FROM OrderItem oi
        JOIN MenuItemIngredient mii ON mii.item_id = oi.item_id
        WHERE oi.order_id = p_order
        GROUP BY mii.ingredient_id
    ) r ON r.ingredient_id = i.ingredient_id
    SET i.stock_quantity = i.stock_quantity + r.give_back;

    UPDATE CustomerOrder SET order_status = 'CANCELLED' WHERE order_id = p_order;

    UPDATE OrderPayment SET payment_status = 'REFUNDED', refunded_at = NOW()
    WHERE order_id = p_order AND payment_status = 'PAID';

    UPDATE Notification SET is_read = TRUE, read_at = NOW()
    WHERE source_key = CONCAT('APPORDER:', p_order);

    COMMIT;
END$$

DELIMITER ;
