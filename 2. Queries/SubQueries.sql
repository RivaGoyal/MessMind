USE MessMind;

-- 1. Find menu items having price greater than average price
SELECT item_name, selling_price
FROM MenuItem
WHERE selling_price > (
    SELECT AVG(selling_price)
    FROM MenuItem
);

-- 2. Find the most expensive menu item
SELECT item_name, selling_price
FROM MenuItem
WHERE selling_price = (
    SELECT MAX(selling_price)
    FROM MenuItem
);

-- 3. Find customers who have placed at least one order
SELECT customer_name
FROM Customer
WHERE customer_id IN (
    SELECT customer_id
    FROM CustomerOrder
    WHERE customer_id IS NOT NULL
);

-- 4. Find customers who have never placed an order
SELECT customer_id, customer_name
FROM Customer
WHERE customer_id NOT IN (
    SELECT customer_id
    FROM CustomerOrder
    WHERE customer_id IS NOT NULL
);

-- 5. Find ingredients whose stock is below average stock
SELECT ingredient_name, stock_quantity
FROM Ingredient
WHERE stock_quantity < (
    SELECT AVG(stock_quantity)
    FROM Ingredient
);

-- 6. Find suppliers who have received purchases
SELECT supplier_name
FROM Supplier
WHERE supplier_id IN (
    SELECT supplier_id
    FROM Purchase
);

-- 7. Find suppliers who have not received any purchases
SELECT supplier_id, supplier_name
FROM Supplier
WHERE supplier_id NOT IN (
    SELECT supplier_id
    FROM Purchase
);

-- 8. Find menu items that have never been included in a menu
SELECT item_id, item_name
FROM MenuItem
WHERE item_id NOT IN (
    SELECT item_id
    FROM MenuDetails
);

-- 9. Find customers who have given ratings above average
SELECT customer_name
FROM Customer
WHERE customer_id IN (
    SELECT customer_id
    FROM Feedback
    WHERE rating > (
        SELECT AVG(rating)
        FROM Feedback
    )
);

-- 10. Find menu items having feedback above average rating
SELECT item_id, item_name
FROM MenuItem
WHERE item_id IN (
    SELECT item_id
    FROM Feedback
    WHERE item_id IS NOT NULL
    AND rating > (
        SELECT AVG(rating)
        FROM Feedback
    )
);

-- 11. Find orders whose amount is greater than average order amount
SELECT order_id, total_amount
FROM CustomerOrder
WHERE total_amount > (
    SELECT AVG(total_amount)
    FROM CustomerOrder
);

-- 12. Find meal sessions having food waste records
SELECT session_id, service_date
FROM MealSession
WHERE session_id IN (
    SELECT session_id
    FROM FoodWaste
);

-- 13. Find customers who have attended at least one meal session
SELECT customer_id, customer_name
FROM Customer c
WHERE EXISTS (
    SELECT 1
    FROM MealAttendance ma
    WHERE ma.customer_id = c.customer_id
);

-- 14. Find customers who have never attended a meal session
SELECT customer_id, customer_name
FROM Customer c
WHERE NOT EXISTS (
    SELECT 1
    FROM MealAttendance ma
    WHERE ma.customer_id = c.customer_id
);

-- 15. Correlated Subquery:
-- Find menu items priced above their outlet's average price
SELECT item_name, outlet_id, selling_price
FROM MenuItem mi
WHERE selling_price > (
    SELECT AVG(mi2.selling_price)
    FROM MenuItem mi2
    WHERE mi2.outlet_id = mi.outlet_id
);

-- 16. Find ingredients used in at least one recipe
SELECT ingredient_id, ingredient_name
FROM Ingredient i
WHERE EXISTS (
    SELECT 1
    FROM MenuItemIngredient mii
    WHERE mii.ingredient_id = i.ingredient_id
);

-- 17. Find customers whose feedback rating is 5
SELECT customer_name
FROM Customer
WHERE customer_id IN (
    SELECT customer_id
    FROM Feedback
    WHERE rating = 5
);

-- 18. Derived Table:
-- Calculate average order amount
SELECT order_summary.average_amount
FROM (
    SELECT AVG(total_amount) AS average_amount
    FROM CustomerOrder
) AS order_summary;

-- 19. Find menu items costing more than the cheapest item
SELECT item_name, selling_price
FROM MenuItem
WHERE selling_price > (
    SELECT MIN(selling_price)
    FROM MenuItem
);

-- 20. Find the second highest distinct menu item price
SELECT MAX(selling_price) AS second_highest_price
FROM MenuItem
WHERE selling_price < (
    SELECT MAX(selling_price)
    FROM MenuItem
);
