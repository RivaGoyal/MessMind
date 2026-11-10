USE MessMind;

-- 1. INNER JOIN: Organization and Outlet
SELECT
    o.organization_name,
    ot.outlet_name,
    ot.city
FROM Organization o
INNER JOIN Outlet ot
    ON o.organization_id = ot.organization_id;

-- 2. INNER JOIN: Customer and Outlet
SELECT
    c.customer_name,
    c.customer_type,
    ot.outlet_name
FROM Customer c
INNER JOIN Outlet ot
    ON c.outlet_id = ot.outlet_id;

-- 3. INNER JOIN: Staff and Outlet
SELECT
    s.staff_name,
    s.designation,
    ot.outlet_name
FROM Staff s
INNER JOIN Outlet ot
    ON s.outlet_id = ot.outlet_id;

-- 4. INNER JOIN: Menu and Menu Details
SELECT
    m.menu_name,
    mi.item_name,
    mi.selling_price
FROM Menu m
INNER JOIN MenuDetails md
    ON m.menu_id = md.menu_id
INNER JOIN MenuItem mi
    ON md.item_id = mi.item_id;

-- 5. INNER JOIN: Menu Item and Ingredients
SELECT
    mi.item_name,
    i.ingredient_name,
    mii.quantity_required,
    i.unit
FROM MenuItem mi
INNER JOIN MenuItemIngredient mii
    ON mi.item_id = mii.item_id
INNER JOIN Ingredient i
    ON mii.ingredient_id = i.ingredient_id;

-- 6. INNER JOIN: Purchase and Supplier
SELECT
    p.purchase_id,
    s.supplier_name,
    p.purchase_date,
    p.total_amount,
    p.purchase_status
FROM Purchase p
INNER JOIN Supplier s
    ON p.supplier_id = s.supplier_id;

-- 7. INNER JOIN: Purchase Details
SELECT
    p.purchase_id,
    i.ingredient_name,
    pi.quantity,
    pi.unit_price
FROM PurchaseItem pi
INNER JOIN Purchase p
    ON pi.purchase_id = p.purchase_id
INNER JOIN Ingredient i
    ON pi.ingredient_id = i.ingredient_id;

-- 8. INNER JOIN: Meal Session and Meal Type
SELECT
    ms.session_id,
    mt.meal_name,
    ms.service_date,
    ms.start_time,
    ms.end_time
FROM MealSession ms
INNER JOIN MealType mt
    ON ms.meal_type_id = mt.meal_type_id;

-- 9. INNER JOIN: Customer Orders
SELECT
    co.order_id,
    c.customer_name,
    co.order_datetime,
    co.order_status,
    co.total_amount
FROM CustomerOrder co
INNER JOIN Customer c
    ON co.customer_id = c.customer_id;

-- 10. INNER JOIN: Order Items and Menu Items
SELECT
    oi.order_id,
    mi.item_name,
    oi.quantity,
    oi.unit_price,
    (oi.quantity * oi.unit_price) AS item_total
FROM OrderItem oi
INNER JOIN MenuItem mi
    ON oi.item_id = mi.item_id;

-- 11. INNER JOIN: Meal Attendance
SELECT
    c.customer_name,
    ms.service_date,
    mt.meal_name,
    ma.attendance_status
FROM MealAttendance ma
INNER JOIN Customer c
    ON ma.customer_id = c.customer_id
INNER JOIN MealSession ms
    ON ma.session_id = ms.session_id
INNER JOIN MealType mt
    ON ms.meal_type_id = mt.meal_type_id;

-- 12. INNER JOIN: Food Waste Details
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
    ON fw.item_id = mi.item_id;

-- 13. INNER JOIN: Customer Feedback
SELECT
    c.customer_name,
    mi.item_name,
    f.rating,
    f.comments,
    f.feedback_date
FROM Feedback f
INNER JOIN Customer c
    ON f.customer_id = c.customer_id
LEFT JOIN MenuItem mi
    ON f.item_id = mi.item_id;

-- 14. LEFT JOIN: All Customers and Their Orders
SELECT
    c.customer_name,
    co.order_id,
    co.total_amount
FROM Customer c
LEFT JOIN CustomerOrder co
    ON c.customer_id = co.customer_id;

-- 15. LEFT JOIN: All Menu Items and Their Menus
SELECT
    mi.item_name,
    m.menu_name
FROM MenuItem mi
LEFT JOIN MenuDetails md
    ON mi.item_id = md.item_id
LEFT JOIN Menu m
    ON md.menu_id = m.menu_id;

-- 16. LEFT JOIN: All Ingredients and Their Recipes
SELECT
    i.ingredient_name,
    mi.item_name,
    mii.quantity_required
FROM Ingredient i
LEFT JOIN MenuItemIngredient mii
    ON i.ingredient_id = mii.ingredient_id
LEFT JOIN MenuItem mi
    ON mii.item_id = mi.item_id;

-- 17. INNER JOIN: Feedback with Customer and Meal Session
SELECT
    c.customer_name,
    mt.meal_name,
    ms.service_date,
    f.rating
FROM Feedback f
INNER JOIN Customer c
    ON f.customer_id = c.customer_id
INNER JOIN MealSession ms
    ON f.session_id = ms.session_id
INNER JOIN MealType mt
    ON ms.meal_type_id = mt.meal_type_id;
