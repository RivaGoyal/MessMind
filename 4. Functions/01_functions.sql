USE MessMind;

DROP FUNCTION IF EXISTS GetItemTotal;
DROP FUNCTION IF EXISTS GetWastePercentage;
DROP FUNCTION IF EXISTS GetStockStatus;
DROP FUNCTION IF EXISTS GetOutletAverageRating;
DROP FUNCTION IF EXISTS GetCustomerOrderCount;
DROP FUNCTION IF EXISTS GetOrderValue;

DELIMITER $$

-- 1. Calculate total price of an order item
CREATE FUNCTION GetItemTotal(
    p_quantity INT,
    p_unit_price DECIMAL(10,2)
)
RETURNS DECIMAL(12,2)
DETERMINISTIC
NO SQL
BEGIN
    RETURN p_quantity * p_unit_price;
END$$

-- 2. Calculate food waste percentage
CREATE FUNCTION GetWastePercentage(
    p_prepared DECIMAL(12,3),
    p_wasted DECIMAL(12,3)
)
RETURNS DECIMAL(7,2)
DETERMINISTIC
NO SQL
BEGIN
    IF p_prepared IS NULL OR p_prepared = 0 THEN
        RETURN 0;
    END IF;

    RETURN (p_wasted / p_prepared) * 100;
END$$

-- 3. Check ingredient stock status
CREATE FUNCTION GetStockStatus(
    p_stock DECIMAL(12,3),
    p_reorder_level DECIMAL(12,3)
)
RETURNS VARCHAR(20)
DETERMINISTIC
NO SQL
BEGIN
    IF p_stock <= p_reorder_level THEN
        RETURN 'LOW STOCK';
    ELSE
        RETURN 'AVAILABLE';
    END IF;
END$$

-- 4. Calculate average rating of an outlet
CREATE FUNCTION GetOutletAverageRating(
    p_outlet_id INT
)
RETURNS DECIMAL(4,2)
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_rating DECIMAL(4,2);

    SELECT AVG(f.rating)
    INTO v_rating
    FROM Feedback f
    JOIN Customer c
        ON f.customer_id = c.customer_id
    WHERE c.outlet_id = p_outlet_id;

    RETURN IFNULL(v_rating, 0);
END$$

-- 5. Count orders placed by a customer
CREATE FUNCTION GetCustomerOrderCount(
    p_customer_id INT
)
RETURNS INT
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_count INT;

    SELECT COUNT(*)
    INTO v_count
    FROM CustomerOrder
    WHERE customer_id = p_customer_id;

    RETURN v_count;
END$$

-- 6. Calculate total value of an order
CREATE FUNCTION GetOrderValue(
    p_order_id INT
)
RETURNS DECIMAL(12,2)
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_total DECIMAL(12,2);

    SELECT IFNULL(SUM(quantity * unit_price), 0)
    INTO v_total
    FROM OrderItem
    WHERE order_id = p_order_id;

    RETURN v_total;
END$$

DELIMITER ;

-- TEST THE FUNCTIONS

SELECT GetItemTotal(3, 50.00) AS Item_Total;

SELECT GetWastePercentage(100, 20) AS Waste_Percentage;

SELECT GetStockStatus(5, 10) AS Stock_Status;

SELECT GetOutletAverageRating(1) AS Average_Rating;

SELECT GetCustomerOrderCount(1) AS Customer_Order_Count;

SELECT GetOrderValue(1) AS Order_Value;
