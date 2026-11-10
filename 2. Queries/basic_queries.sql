USE MessMind;

-- 1. Display all organizations
SELECT * FROM Organization;

-- 2. Display all outlets
SELECT * FROM Outlet;

-- 3. Display all customers
SELECT * FROM Customer;

-- 4. Display all staff members
SELECT * FROM Staff;

-- 5. Display all menu items
SELECT * FROM MenuItem;

-- 6. Display only available menu items
SELECT item_id, item_name, category, selling_price FROM MenuItem
WHERE is_available = TRUE;

-- 7. Display menu items in ascending order of price
SELECT item_name, selling_price FROM MenuItem
ORDER BY selling_price ASC;

-- 8. Display menu items in descending order of price
SELECT item_name, selling_price FROM MenuItem
ORDER BY selling_price DESC;

-- 9. Search menu items by name
SELECT * FROM MenuItem
WHERE item_name LIKE '%Paneer%';

-- 10. Display ingredients with their stock
SELECT ingredient_name, unit, stock_quantity, reorder_level
FROM Ingredient;

-- 11. Find ingredients with low stock
SELECT ingredient_name, stock_quantity, reorder_level
FROM Ingredient
WHERE stock_quantity <= reorder_level;

-- 12. Display all suppliers
SELECT *
FROM Supplier;

-- 13. Display purchases made after a particular date
SELECT *
FROM Purchase
WHERE purchase_date >= '2026-01-01';

-- 14. Display pending purchases
SELECT *
FROM Purchase
WHERE purchase_status = 'PENDING';

-- 15. Display all meal sessions
SELECT *
FROM MealSession
ORDER BY service_date DESC;

-- 16. Display scheduled meal sessions
SELECT *
FROM MealSession
WHERE session_status = 'SCHEDULED';

-- 17. Display customer orders
SELECT *
FROM CustomerOrder
ORDER BY order_datetime DESC;

-- 18. Display orders above Rs. 100
SELECT order_id, order_datetime, total_amount
FROM CustomerOrder
WHERE total_amount > 100;

-- 19. Count total customers
SELECT COUNT(*) AS total_customers
FROM Customer;

-- 20. Count total menu items
SELECT COUNT(*) AS total_menu_items
FROM MenuItem;

-- 21. Find average menu item price
SELECT ROUND(AVG(selling_price), 2) AS average_item_price
FROM MenuItem;

-- 22. Find the highest menu item price
SELECT MAX(selling_price) AS highest_price
FROM MenuItem;

-- 23. Find the lowest menu item price
SELECT MIN(selling_price) AS lowest_price
FROM MenuItem;

-- 24. Calculate total purchase amount
SELECT SUM(total_amount) AS total_purchase_amount
FROM Purchase;

-- 25. Calculate total order revenue
SELECT SUM(total_amount) AS total_order_revenue
FROM CustomerOrder;

-- 26. Display feedback ratings
SELECT feedback_id, customer_id, rating, comments
FROM Feedback
ORDER BY rating DESC;

-- 27. Find feedback with ratings below 3
SELECT *
FROM Feedback
WHERE rating < 3;

-- 28. Display food waste records
SELECT *
FROM FoodWaste;

-- 29. Calculate total prepared and wasted quantity
SELECT
    SUM(prepared_quantity) AS total_prepared,
    SUM(wasted_quantity) AS total_wasted
FROM FoodWaste;

-- 30. Display distinct customer types
SELECT DISTINCT customer_type
FROM Customer;
