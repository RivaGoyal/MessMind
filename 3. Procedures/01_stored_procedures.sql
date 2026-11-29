USE MessMind;

DROP PROCEDURE IF EXISTS GetOrganizationOutlets;
DROP PROCEDURE IF EXISTS GetLowStockIngredients;
DROP PROCEDURE IF EXISTS GetCustomerOrderHistory;
DROP PROCEDURE IF EXISTS GetOutletMenu;
DROP PROCEDURE IF EXISTS GetOutletWasteReport;
DROP PROCEDURE IF EXISTS GetOutletRating;
DROP PROCEDURE IF EXISTS GetOutletRevenue;

DELIMITER $$

-- 1. Get all outlets of an organization

CREATE PROCEDURE GetOrganizationOutlets(
    IN p_organization_id INT
)
BEGIN
    SELECT
        outlet_id,
        outlet_name,
        city,
        address,
        contact_number
    FROM Outlet
    WHERE organization_id = p_organization_id;
END$$

-- 2. Get low-stock ingredients for an outlet

CREATE PROCEDURE GetLowStockIngredients(
    IN p_outlet_id INT
)
BEGIN
    SELECT
        ingredient_id,
        ingredient_name,
        stock_quantity,
        reorder_level,
        unit
    FROM Ingredient
    WHERE outlet_id = p_outlet_id
      AND stock_quantity <= reorder_level
    ORDER BY stock_quantity ASC;
END$$

-- 3. Get customer order history

CREATE PROCEDURE GetCustomerOrderHistory(
    IN p_customer_id INT
)
BEGIN
    SELECT
        co.order_id,
        co.order_datetime,
        co.order_type,
        co.order_status,
        co.total_amount
    FROM CustomerOrder co
    WHERE co.customer_id = p_customer_id
    ORDER BY co.order_datetime DESC;
END$$

-- 4. Get menu items of an outlet

CREATE PROCEDURE GetOutletMenu(
    IN p_outlet_id INT
)
BEGIN
    SELECT
        item_id,
        item_name,
        category,
        selling_price,
        is_available
    FROM MenuItem
    WHERE outlet_id = p_outlet_id
    ORDER BY category, item_name;
END$$

-- 5. Get food waste report for an outlet

CREATE PROCEDURE GetOutletWasteReport(
    IN p_outlet_id INT
)
BEGIN
    SELECT
        ms.service_date,
        mi.item_name,
        fw.prepared_quantity,
        fw.consumed_quantity,
        fw.wasted_quantity,
        fw.unit
    FROM FoodWaste fw
    INNER JOIN MealSession ms
        ON fw.session_id = ms.session_id
    LEFT JOIN MenuItem mi
        ON fw.item_id = mi.item_id
    WHERE ms.outlet_id = p_outlet_id
    ORDER BY ms.service_date DESC;
END$$

-- 6. Get average customer rating of an outlet

CREATE PROCEDURE GetOutletRating(
    IN p_outlet_id INT
)
BEGIN
    SELECT
        o.outlet_name,
        ROUND(AVG(f.rating), 2) AS average_rating,
        COUNT(f.feedback_id) AS total_feedback
    FROM Outlet o
    LEFT JOIN Customer c
        ON o.outlet_id = c.outlet_id
    LEFT JOIN Feedback f
        ON c.customer_id = f.customer_id
    WHERE o.outlet_id = p_outlet_id
    GROUP BY o.outlet_id, o.outlet_name;
END$$

-- 7. Get revenue report for an outlet

CREATE PROCEDURE GetOutletRevenue(
    IN p_outlet_id INT
)
BEGIN
    SELECT
        o.outlet_name,
        COUNT(co.order_id) AS total_orders,
        COALESCE(SUM(co.total_amount), 0) AS total_revenue
    FROM Outlet o
    LEFT JOIN CustomerOrder co
        ON o.outlet_id = co.outlet_id
        AND co.order_status <> 'CANCELLED'
    WHERE o.outlet_id = p_outlet_id
    GROUP BY o.outlet_id, o.outlet_name;
END$$

DELIMITER ;

CALL GetOrganizationOutlets(1);

CALL GetLowStockIngredients(1);

CALL GetCustomerOrderHistory(1);

CALL GetOutletMenu(1);

CALL GetOutletWasteReport(1);

CALL GetOutletRating(1);

CALL GetOutletRevenue(1);
