USE MessMind;

START TRANSACTION;

-- 1. ORGANIZATIONS (already inserted earlier; do not create duplicates)
INSERT IGNORE INTO Organization
(organization_id, organization_name, organization_type, email, phone, address)
VALUES
(1, 'Campus Food Services', 'HOSTEL_MESS', 'campus@example.com', '9876500001', 'Patiala, Punjab'),
(2, 'Grand Palace Hospitality', 'HOTEL', 'grand@example.com', '9876500002', 'Chandigarh'),
(3, 'Food Junction', 'RESTAURANT', 'food@example.com', '9876500003', 'Ludhiana, Punjab'),
(4, 'Brew and Bites', 'CAFE', 'brew@example.com', '9876500004', 'Mohali, Punjab');

-- 2. OUTLETS
INSERT IGNORE INTO Outlet
(outlet_id, organization_id, outlet_name, address, city, contact_number)
VALUES
(1, 1, 'Thapar Hostel Mess', 'University Campus', 'Patiala', '9876510001'),
(2, 2, 'Grand Palace Dining', 'Hotel Main Building', 'Chandigarh', '9876510002'),
(3, 3, 'Food Junction Main Branch', 'Market Road', 'Ludhiana', '9876510003'),
(4, 4, 'Brew and Bites Cafe', 'Phase 7', 'Mohali', '9876510004');

-- 3. CUSTOMERS
INSERT IGNORE INTO Customer
(customer_id, outlet_id, customer_name, customer_type, email, phone)
VALUES
(1, 1, 'Aarav Sharma', 'STUDENT', 'aarav@example.com', '9810000001'),
(2, 1, 'Riya Verma', 'STUDENT', 'riya@example.com', '9810000002'),
(3, 2, 'Kabir Mehta', 'GUEST', 'kabir@example.com', '9810000003'),
(4, 2, 'Ananya Singh', 'GUEST', 'ananya@example.com', '9810000004'),
(5, 3, 'Rahul Kapoor', 'REGULAR', 'rahul@example.com', '9810000005'),
(6, 3, 'Simran Kaur', 'REGULAR', 'simran@example.com', '9810000006'),
(7, 4, 'Arjun Malhotra', 'REGULAR', 'arjun@example.com', '9810000007'),
(8, 4, 'Mehak Gill', 'REGULAR', 'mehak@example.com', '9810000008');

-- 4. STAFF
INSERT IGNORE INTO Staff
(staff_id, outlet_id, staff_name, designation, phone, email, joining_date)
VALUES
(1, 1, 'Ramesh Kumar', 'Head Cook', '9820000001', 'ramesh@example.com', '2025-01-10'),
(2, 2, 'Suresh Sharma', 'Chef', '9820000002', 'suresh@example.com', '2024-06-15'),
(3, 3, 'Amit Verma', 'Manager', '9820000003', 'amit@example.com', '2025-03-01'),
(4, 4, 'Neha Arora', 'Barista', '9820000004', 'neha@example.com', '2025-04-01');

-- 5. MEAL TYPES
INSERT IGNORE INTO MealType
(meal_type_id, outlet_id, meal_name, description)
VALUES
(1, 1, 'Breakfast', 'Morning hostel meal'),
(2, 1, 'Lunch', 'Afternoon hostel meal'),
(3, 2, 'Breakfast', 'Hotel breakfast'),
(4, 2, 'Dinner', 'Hotel dinner'),
(5, 3, 'Lunch', 'Restaurant lunch'),
(6, 3, 'Dinner', 'Restaurant dinner'),
(7, 4, 'Breakfast', 'Cafe breakfast'),
(8, 4, 'Evening Snacks', 'Cafe snacks and beverages');

-- 6. MENUS
INSERT IGNORE INTO Menu
(menu_id, outlet_id, menu_name, valid_from, valid_to, menu_status)
VALUES
(1, 1, 'Hostel Weekly Menu', '2026-11-01', '2026-11-07', 'ACTIVE'),
(2, 2, 'Hotel Food Menu', '2026-11-01', '2026-11-30', 'ACTIVE'),
(3, 3, 'Restaurant Special Menu', '2026-11-01', '2026-11-30', 'ACTIVE'),
(4, 4, 'Cafe Menu', '2026-11-01', '2026-11-30', 'ACTIVE');

-- 7. MENU ITEMS
INSERT IGNORE INTO MenuItem
(item_id, outlet_id, item_name, category, description, selling_price, is_available)
VALUES
(1, 1, 'Aloo Paratha', 'Breakfast', 'Stuffed potato paratha', 40.00, TRUE),
(2, 1, 'Dal Rice', 'Lunch', 'Dal with steamed rice', 60.00, TRUE),
(3, 1, 'Paneer Curry', 'Dinner', 'Paneer curry', 90.00, TRUE),
(4, 2, 'Masala Dosa', 'Breakfast', 'South Indian dosa', 150.00, TRUE),
(5, 2, 'Paneer Butter Masala', 'Main Course', 'Creamy paneer curry', 280.00, TRUE),
(6, 2, 'Veg Biryani', 'Main Course', 'Vegetable biryani', 220.00, TRUE),
(7, 3, 'Chole Bhature', 'Main Course', 'Chole with bhature', 140.00, TRUE),
(8, 3, 'Veg Fried Rice', 'Main Course', 'Vegetable fried rice', 160.00, TRUE),
(9, 3, 'Mango Shake', 'Beverage', 'Fresh mango shake', 100.00, TRUE),
(10, 4, 'Cold Coffee', 'Beverage', 'Chilled coffee', 120.00, TRUE),
(11, 4, 'Veg Sandwich', 'Snacks', 'Grilled vegetable sandwich', 110.00, TRUE),
(12, 4, 'Chocolate Brownie', 'Dessert', 'Chocolate brownie', 90.00, TRUE);

-- 8. MENU DETAILS
INSERT IGNORE INTO MenuDetails (menu_id, item_id)
VALUES
(1, 1), (1, 2), (1, 3),
(2, 4), (2, 5), (2, 6),
(3, 7), (3, 8), (3, 9),
(4, 10), (4, 11), (4, 12);

-- 9. INGREDIENTS
INSERT IGNORE INTO Ingredient
(ingredient_id, outlet_id, ingredient_name, unit, stock_quantity, reorder_level)
VALUES
(1, 1, 'Potato', 'KG', 50, 10),
(2, 1, 'Rice', 'KG', 80, 15),
(3, 1, 'Dal', 'KG', 30, 8),
(13, 1, 'Paneer', 'KG', 12, 3),
(4, 2, 'Paneer', 'KG', 25, 5),
(5, 2, 'Tomato', 'KG', 40, 10),
(6, 2, 'Rice', 'KG', 60, 12),
(7, 3, 'Chickpeas', 'KG', 35, 8),
(8, 3, 'Cooking Oil', 'LITRE', 20, 5),
(9, 3, 'Mango', 'KG', 15, 4),
(10, 4, 'Coffee Powder', 'KG', 10, 2),
(11, 4, 'Milk', 'LITRE', 30, 8),
(12, 4, 'Bread', 'PACKET', 20, 5);

-- 10. MENU ITEM INGREDIENTS / RECIPES
INSERT IGNORE INTO MenuItemIngredient
(item_id, ingredient_id, quantity_required)
VALUES
(1, 1, 0.200),
(2, 2, 0.150),
(2, 3, 0.100),
(3, 13, 0.200),
(5, 4, 0.250),
(5, 5, 0.100),
(6, 6, 0.200),
(7, 7, 0.150),
(8, 8, 0.020),
(9, 9, 0.200),
(10, 10, 0.020),
(10, 11, 0.200),
(11, 12, 0.100);

-- 11. SUPPLIERS
INSERT IGNORE INTO Supplier
(supplier_id, outlet_id, supplier_name, contact_person, phone, email, address)
VALUES
(1, 1, 'Fresh Farm Supplies', 'Mohan', '9830000001', 'farm@example.com', 'Patiala'),
(2, 2, 'Hotel Food Distributors', 'Rajesh', '9830000002', 'hotelstock@example.com', 'Chandigarh'),
(3, 3, 'Punjab Grocery Traders', 'Aman', '9830000003', 'grocery@example.com', 'Ludhiana'),
(4, 4, 'Cafe Essentials', 'Karan', '9830000004', 'cafe@example.com', 'Mohali');

-- 12. PURCHASES
INSERT IGNORE INTO Purchase
(purchase_id, outlet_id, supplier_id, purchase_date, total_amount, purchase_status)
VALUES
(1, 1, 1, '2026-11-02', 2600.00, 'RECEIVED'),
(2, 2, 2, '2026-11-02', 4350.00, 'RECEIVED'),
(3, 3, 3, '2026-11-02', 3500.00, 'RECEIVED'),
(4, 4, 4, '2026-11-02', 3000.00, 'RECEIVED');

-- 13. PURCHASE ITEMS
INSERT IGNORE INTO PurchaseItem
(purchase_id, ingredient_id, quantity, unit_price)
VALUES
(1, 1, 20, 30.00),
(1, 2, 50, 40.00),
(2, 4, 15, 250.00),
(2, 5, 20, 30.00),
(3, 7, 20, 100.00),
(3, 8, 10, 150.00),
(4, 10, 5, 400.00),
(4, 11, 20, 50.00);

-- 14. MEAL SESSIONS
INSERT IGNORE INTO MealSession
(session_id, outlet_id, meal_type_id, menu_id, service_date, start_time, end_time, session_status)
VALUES
(1, 1, 1, 1, '2026-11-03', '07:30:00', '09:30:00', 'COMPLETED'),
(2, 1, 2, 1, '2026-11-03', '12:30:00', '14:30:00', 'SCHEDULED'),
(3, 2, 3, 2, '2026-11-03', '07:00:00', '10:00:00', 'COMPLETED'),
(4, 2, 4, 2, '2026-11-03', '19:00:00', '22:00:00', 'SCHEDULED'),
(5, 3, 5, 3, '2026-11-03', '12:00:00', '15:00:00', 'COMPLETED'),
(6, 3, 6, 3, '2026-11-03', '19:00:00', '22:00:00', 'SCHEDULED'),
(7, 4, 7, 4, '2026-11-03', '08:00:00', '11:00:00', 'COMPLETED'),
(8, 4, 8, 4, '2026-11-03', '16:00:00', '19:00:00', 'SCHEDULED');

-- 15. CUSTOMER ORDERS
INSERT IGNORE INTO CustomerOrder
(order_id, outlet_id, customer_id, session_id, order_datetime, order_type, order_status, total_amount)
VALUES
(1, 1, 1, 1, '2026-11-03 08:00:00', 'DINE_IN', 'COMPLETED', 40.00),
(2, 1, 2, 1, '2026-11-03 08:15:00', 'DINE_IN', 'COMPLETED', 40.00),
(3, 2, 3, 3, '2026-11-03 08:00:00', 'DINE_IN', 'COMPLETED', 150.00),
(4, 3, 5, 5, '2026-11-03 13:00:00', 'DINE_IN', 'COMPLETED', 140.00),
(5, 4, 7, 7, '2026-11-03 09:00:00', 'TAKEAWAY', 'COMPLETED', 120.00);

-- 16. ORDER ITEMS
INSERT IGNORE INTO OrderItem
(order_id, item_id, quantity, unit_price)
VALUES
(1, 1, 1, 40.00),
(2, 1, 1, 40.00),
(3, 4, 1, 150.00),
(4, 7, 1, 140.00),
(5, 10, 1, 120.00);

-- 17. MEAL ATTENDANCE
INSERT IGNORE INTO MealAttendance
(session_id, customer_id, attendance_status, attendance_time)
VALUES
(1, 1, 'PRESENT', '2026-11-03 08:00:00'),
(1, 2, 'PRESENT', '2026-11-03 08:15:00'),
(3, 3, 'PRESENT', '2026-11-03 08:00:00'),
(5, 5, 'PRESENT', '2026-11-03 13:00:00'),
(7, 7, 'PRESENT', '2026-11-03 09:00:00');

-- 18. FOOD WASTE
INSERT IGNORE INTO FoodWaste
(waste_id, session_id, item_id, prepared_quantity, consumed_quantity, wasted_quantity, unit)
VALUES
(1, 1, 1, 20, 17, 3, 'PLATES'),
(2, 3, 4, 30, 27, 3, 'PLATES'),
(3, 5, 7, 25, 20, 5, 'PLATES'),
(4, 7, 10, 20, 18, 2, 'GLASSES');

-- 19. FEEDBACK
INSERT IGNORE INTO Feedback
(feedback_id, customer_id, session_id, order_id, item_id, rating, comments)
VALUES
(1, 1, 1, 1, 1, 4, 'Good breakfast'),
(2, 2, 1, 2, 1, 5, 'Very tasty'),
(3, 3, 3, 3, 4, 5, 'Excellent food'),
(4, 5, 5, 4, 7, 4, 'Good taste and quantity'),
(5, 7, 7, 5, 10, 5, 'Loved the coffee');

COMMIT;

-- 20. VERIFY INSERTED DATA
SELECT * FROM Organization;
SELECT * FROM Outlet;
SELECT * FROM Customer;
SELECT * FROM Staff;
SELECT * FROM MealType;
SELECT * FROM Menu;
SELECT * FROM MenuItem;
SELECT * FROM Ingredient;
SELECT * FROM Supplier;
SELECT * FROM Purchase;
SELECT * FROM MealSession;
SELECT * FROM CustomerOrder;
SELECT * FROM FoodWaste;
SELECT * FROM Feedback;
