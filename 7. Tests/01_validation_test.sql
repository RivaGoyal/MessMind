USE MessMind;

SHOW TABLES;

SELECT
    organization_name,
    organization_type
FROM Organization;

SELECT
    outlet_name,
    city,
    organization_id
FROM Outlet;

SELECT
    ingredient_name,
    stock_quantity,
    reorder_level,
    GetStockStatus(stock_quantity, reorder_level) AS stock_status
FROM Ingredient;

SELECT
    co.order_id,
    co.total_amount AS recorded_total,
    IFNULL(SUM(oi.quantity * oi.unit_price), 0) AS calculated_total
FROM CustomerOrder co
LEFT JOIN OrderItem oi
    ON co.order_id = oi.order_id
GROUP BY co.order_id, co.total_amount;

SELECT
    co.order_id,
    co.total_amount AS recorded_total,
    IFNULL(SUM(oi.quantity * oi.unit_price), 0) AS calculated_total
FROM CustomerOrder co
LEFT JOIN OrderItem oi
    ON co.order_id = oi.order_id
GROUP BY co.order_id, co.total_amount
HAVING ABS(
    co.total_amount -
    IFNULL(SUM(oi.quantity * oi.unit_price), 0)
) > 0.01;

SELECT
    waste_id,
    prepared_quantity,
    consumed_quantity,
    wasted_quantity,
    (consumed_quantity + wasted_quantity) AS calculated_quantity
FROM FoodWaste;

SELECT
    feedback_id,
    rating,
    comments
FROM Feedback
WHERE rating < 1 OR rating > 5;

SELECT
    p.purchase_id,
    s.supplier_name,
    p.purchase_status,
    p.total_amount
FROM Purchase p
JOIN Supplier s
    ON p.supplier_id = s.supplier_id;

CALL GetOrganizationOutlets(1);

SELECT GetItemTotal(2, 100.00) AS Test_Item_Total;

SELECT GetWastePercentage(100, 25) AS Test_Waste_Percentage;

SELECT GetStockStatus(5, 10) AS Test_Stock_Status;

SELECT * FROM vw_outlet_details;
SELECT * FROM vw_menu_details;
SELECT * FROM vw_customer_order_details;
SELECT * FROM vw_low_stock_ingredients;
SELECT * FROM vw_food_waste_report;
SELECT * FROM vw_outlet_feedback;
SELECT * FROM vw_purchase_details;

SHOW TRIGGERS;
