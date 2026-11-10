USE MessMind;
-- 1. Outlet -> Organization
-- ALTER TABLE Outlet
-- ADD CONSTRAINT fk_outlet_organization
-- FOREIGN KEY (organization_id)
-- REFERENCES Organization(organization_id)
-- ON UPDATE CASCADE
-- ON DELETE RESTRICT;

-- 2. Customer -> Outlet
ALTER TABLE Customer
ADD CONSTRAINT fk_customer_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 3. Staff -> Outlet
ALTER TABLE Staff
ADD CONSTRAINT fk_staff_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 4. MealType -> Outlet
ALTER TABLE MealType
ADD CONSTRAINT fk_mealtype_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 5. Menu -> Outlet
ALTER TABLE Menu
ADD CONSTRAINT fk_menu_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 6. MenuItem -> Outlet
ALTER TABLE MenuItem
ADD CONSTRAINT fk_menuitem_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 7. MenuDetails -> Menu
ALTER TABLE MenuDetails
ADD CONSTRAINT fk_menudetails_menu
FOREIGN KEY (menu_id)
REFERENCES Menu(menu_id)
ON UPDATE CASCADE
ON DELETE CASCADE;

-- 8. MenuDetails -> MenuItem
ALTER TABLE MenuDetails
ADD CONSTRAINT fk_menudetails_item
FOREIGN KEY (item_id)
REFERENCES MenuItem(item_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 9. Ingredient -> Outlet
ALTER TABLE Ingredient
ADD CONSTRAINT fk_ingredient_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 10. MenuItemIngredient -> MenuItem
ALTER TABLE MenuItemIngredient
ADD CONSTRAINT fk_recipe_item
FOREIGN KEY (item_id)
REFERENCES MenuItem(item_id)
ON UPDATE CASCADE
ON DELETE CASCADE;

-- 11. MenuItemIngredient -> Ingredient
ALTER TABLE MenuItemIngredient
ADD CONSTRAINT fk_recipe_ingredient
FOREIGN KEY (ingredient_id)
REFERENCES Ingredient(ingredient_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 12. Supplier -> Outlet
ALTER TABLE Supplier
ADD CONSTRAINT fk_supplier_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 13. Purchase -> Outlet
ALTER TABLE Purchase
ADD CONSTRAINT fk_purchase_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 14. Purchase -> Supplier
ALTER TABLE Purchase
ADD CONSTRAINT fk_purchase_supplier
FOREIGN KEY (supplier_id)
REFERENCES Supplier(supplier_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 15. PurchaseItem -> Purchase
ALTER TABLE PurchaseItem
ADD CONSTRAINT fk_purchaseitem_purchase
FOREIGN KEY (purchase_id)
REFERENCES Purchase(purchase_id)
ON UPDATE CASCADE
ON DELETE CASCADE;

-- 16. PurchaseItem -> Ingredient
ALTER TABLE PurchaseItem
ADD CONSTRAINT fk_purchaseitem_ingredient
FOREIGN KEY (ingredient_id)
REFERENCES Ingredient(ingredient_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 17. MealSession -> Outlet
ALTER TABLE MealSession
ADD CONSTRAINT fk_mealsession_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 18. MealSession -> MealType
ALTER TABLE MealSession
ADD CONSTRAINT fk_mealsession_mealtype
FOREIGN KEY (meal_type_id)
REFERENCES MealType(meal_type_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 19. MealSession -> Menu
ALTER TABLE MealSession
ADD CONSTRAINT fk_mealsession_menu
FOREIGN KEY (menu_id)
REFERENCES Menu(menu_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 20. CustomerOrder -> Outlet
ALTER TABLE CustomerOrder
ADD CONSTRAINT fk_order_outlet
FOREIGN KEY (outlet_id)
REFERENCES Outlet(outlet_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 21. CustomerOrder -> Customer
ALTER TABLE CustomerOrder
ADD CONSTRAINT fk_order_customer
FOREIGN KEY (customer_id)
REFERENCES Customer(customer_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 22. CustomerOrder -> MealSession
ALTER TABLE CustomerOrder
ADD CONSTRAINT fk_order_session
FOREIGN KEY (session_id)
REFERENCES MealSession(session_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 23. OrderItem -> CustomerOrder
ALTER TABLE OrderItem
ADD CONSTRAINT fk_orderitem_order
FOREIGN KEY (order_id)
REFERENCES CustomerOrder(order_id)
ON UPDATE CASCADE
ON DELETE CASCADE;

-- 24. OrderItem -> MenuItem
ALTER TABLE OrderItem
ADD CONSTRAINT fk_orderitem_item
FOREIGN KEY (item_id)
REFERENCES MenuItem(item_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 25. MealAttendance -> MealSession
ALTER TABLE MealAttendance
ADD CONSTRAINT fk_attendance_session
FOREIGN KEY (session_id)
REFERENCES MealSession(session_id)
ON UPDATE CASCADE
ON DELETE CASCADE;

-- 26. MealAttendance -> Customer
ALTER TABLE MealAttendance
ADD CONSTRAINT fk_attendance_customer
FOREIGN KEY (customer_id)
REFERENCES Customer(customer_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 27. FoodWaste -> MealSession
ALTER TABLE FoodWaste
ADD CONSTRAINT fk_waste_session
FOREIGN KEY (session_id)
REFERENCES MealSession(session_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 28. FoodWaste -> MenuItem
ALTER TABLE FoodWaste
ADD CONSTRAINT fk_waste_item
FOREIGN KEY (item_id)
REFERENCES MenuItem(item_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 29. Feedback -> Customer
ALTER TABLE Feedback
ADD CONSTRAINT fk_feedback_customer
FOREIGN KEY (customer_id)
REFERENCES Customer(customer_id)
ON UPDATE CASCADE
ON DELETE RESTRICT;

-- 30. Feedback -> MealSession
ALTER TABLE Feedback
ADD CONSTRAINT fk_feedback_session
FOREIGN KEY (session_id)
REFERENCES MealSession(session_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 31. Feedback -> CustomerOrder
ALTER TABLE Feedback
ADD CONSTRAINT fk_feedback_order
FOREIGN KEY (order_id)
REFERENCES CustomerOrder(order_id)
ON UPDATE CASCADE
ON DELETE SET NULL;

-- 32. Feedback -> MenuItem
ALTER TABLE Feedback
ADD CONSTRAINT fk_feedback_item
FOREIGN KEY (item_id)
REFERENCES MenuItem(item_id)
ON UPDATE CASCADE
ON DELETE SET NULL;


-- =========================================
-- UNIQUE CONSTRAINTS
-- =========================================

ALTER TABLE Outlet
ADD CONSTRAINT uq_outlet_name
UNIQUE (organization_id, outlet_name);

ALTER TABLE MealType
ADD CONSTRAINT uq_mealtype_name
UNIQUE (outlet_id, meal_name);

ALTER TABLE MenuItem
ADD CONSTRAINT uq_menuitem_name
UNIQUE (outlet_id, item_name);


-- =========================================
-- CHECK CONSTRAINTS
-- =========================================

ALTER TABLE MenuItem
ADD CONSTRAINT chk_item_price
CHECK (selling_price >= 0);

ALTER TABLE Ingredient
ADD CONSTRAINT chk_stock_quantity
CHECK (stock_quantity >= 0);

ALTER TABLE Ingredient
ADD CONSTRAINT chk_reorder_level
CHECK (reorder_level >= 0);

ALTER TABLE MenuItemIngredient
ADD CONSTRAINT chk_recipe_quantity
CHECK (quantity_required > 0);

ALTER TABLE PurchaseItem
ADD CONSTRAINT chk_purchase_quantity
CHECK (quantity > 0);

ALTER TABLE PurchaseItem
ADD CONSTRAINT chk_purchase_unit_price
CHECK (unit_price >= 0);

ALTER TABLE Purchase
ADD CONSTRAINT chk_purchase_total
CHECK (total_amount >= 0);

ALTER TABLE OrderItem
ADD CONSTRAINT chk_order_quantity
CHECK (quantity > 0);

ALTER TABLE OrderItem
ADD CONSTRAINT chk_order_unit_price
CHECK (unit_price >= 0);

ALTER TABLE CustomerOrder
ADD CONSTRAINT chk_order_total
CHECK (total_amount >= 0);

ALTER TABLE FoodWaste
ADD CONSTRAINT chk_prepared_quantity
CHECK (prepared_quantity >= 0);

ALTER TABLE FoodWaste
ADD CONSTRAINT chk_consumed_quantity
CHECK (consumed_quantity >= 0);

ALTER TABLE FoodWaste
ADD CONSTRAINT chk_wasted_quantity
CHECK (wasted_quantity >= 0);

ALTER TABLE FoodWaste
ADD CONSTRAINT chk_waste_total
CHECK (prepared_quantity = consumed_quantity + wasted_quantity);

ALTER TABLE Feedback
ADD CONSTRAINT chk_feedback_rating
CHECK (rating BETWEEN 1 AND 5);