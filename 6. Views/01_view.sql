USE MessMind;

DROP VIEW IF EXISTS vw_outlet_details;
DROP VIEW IF EXISTS vw_menu_details;
DROP VIEW IF EXISTS vw_customer_order_details;
DROP VIEW IF EXISTS vw_low_stock_ingredients;
DROP VIEW IF EXISTS vw_food_waste_report;
DROP VIEW IF EXISTS vw_outlet_feedback;
DROP VIEW IF EXISTS vw_purchase_details;

-- 1. Organization and outlet information
CREATE VIEW vw_outlet_details AS
SELECT
    o.organization_id,
    o.organization_name,
    o.organization_type,
    ot.outlet_id,
    ot.outlet_name,
    ot.address,
    ot.city,
    ot.contact_number
FROM Organization o
JOIN Outlet ot
    ON o.organization_id = ot.organization_id;

-- 2. Menu and menu item information
CREATE VIEW vw_menu_details AS
SELECT
    m.menu_id,
    m.menu_name,
    m.outlet_id,
    mi.item_id,
    mi.item_name,
    mi.category,
    mi.selling_price,
    mi.is_available
FROM Menu m
JOIN MenuDetails md
    ON m.menu_id = md.menu_id
JOIN MenuItem mi
    ON md.item_id = mi.item_id;

-- 3. Customer order information
CREATE VIEW vw_customer_order_details AS
SELECT
    co.order_id,
    co.outlet_id,
    c.customer_id,
    c.customer_name,
    co.order_datetime,
    co.order_type,
    co.order_status,
    co.total_amount
FROM CustomerOrder co
LEFT JOIN Customer c
    ON co.customer_id = c.customer_id;

-- 4. Ingredients with low stock
CREATE VIEW vw_low_stock_ingredients AS
SELECT
    ingredient_id,
    outlet_id,
    ingredient_name,
    unit,
    stock_quantity,
    reorder_level
FROM Ingredient
WHERE stock_quantity <= reorder_level;

-- 5. Food waste information
CREATE VIEW vw_food_waste_report AS
SELECT
    fw.waste_id,
    fw.session_id,
    ms.outlet_id,
    mi.item_name,
    fw.prepared_quantity,
    fw.consumed_quantity,
    fw.wasted_quantity,
    fw.unit,
    fw.recorded_at
FROM FoodWaste fw
JOIN MealSession ms
    ON fw.session_id = ms.session_id
LEFT JOIN MenuItem mi
    ON fw.item_id = mi.item_id;

-- 6. Customer feedback and ratings
CREATE VIEW vw_outlet_feedback AS
SELECT
    f.feedback_id,
    c.customer_name,
    c.outlet_id,
    mi.item_name,
    f.rating,
    f.comments,
    f.feedback_date
FROM Feedback f
JOIN Customer c
    ON f.customer_id = c.customer_id
LEFT JOIN MenuItem mi
    ON f.item_id = mi.item_id;

-- 7. Purchase and supplier information
CREATE VIEW vw_purchase_details AS
SELECT
    p.purchase_id,
    p.outlet_id,
    s.supplier_name,
    p.purchase_date,
    p.total_amount,
    p.purchase_status
FROM Purchase p
JOIN Supplier s
    ON p.supplier_id = s.supplier_id;

-- TEST ALL VIEWS

SELECT * FROM vw_outlet_details;
SELECT * FROM vw_menu_details;
SELECT * FROM vw_customer_order_details;
SELECT * FROM vw_low_stock_ingredients;
SELECT * FROM vw_food_waste_report;
SELECT * FROM vw_outlet_feedback;
SELECT * FROM vw_purchase_details;
