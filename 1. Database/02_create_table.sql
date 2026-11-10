USE MessMind;
-- 1. ORGANIZATION
CREATE TABLE IF NOT EXISTS Organization 
(
    organization_id INT AUTO_INCREMENT PRIMARY KEY,
    organization_name VARCHAR(150) NOT NULL,
    organization_type VARCHAR(30) NOT NULL,
    email VARCHAR(100),
    phone VARCHAR(20),
    address VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- 2. OUTLET / BRANCH
CREATE TABLE IF NOT EXISTS Outlet (
    outlet_id INT AUTO_INCREMENT PRIMARY KEY,
    organization_id INT NOT NULL,
    outlet_name VARCHAR(150) NOT NULL,
    address VARCHAR(255),
    city VARCHAR(100),
    contact_number VARCHAR(20),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- 3. CUSTOMER
CREATE TABLE IF NOT EXISTS Customer (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    customer_name VARCHAR(150) NOT NULL,
    customer_type VARCHAR(30) DEFAULT 'REGULAR',
    email VARCHAR(100),
    phone VARCHAR(20),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- 4. STAFF
CREATE TABLE IF NOT EXISTS Staff (
    staff_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    staff_name VARCHAR(150) NOT NULL,
    designation VARCHAR(100),
    phone VARCHAR(20),
    email VARCHAR(100),
    joining_date DATE
);
-- 5. MEAL TYPE
CREATE TABLE IF NOT EXISTS MealType (
    meal_type_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    meal_name VARCHAR(50) NOT NULL,
    description VARCHAR(255)
);
-- 6. MENU
CREATE TABLE IF NOT EXISTS Menu (
    menu_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    menu_name VARCHAR(150) NOT NULL,
    valid_from DATE,
    valid_to DATE,
    menu_status VARCHAR(20) DEFAULT 'ACTIVE'
);
-- 7. MENU ITEM
CREATE TABLE IF NOT EXISTS MenuItem (
    item_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    item_name VARCHAR(150) NOT NULL,
    category VARCHAR(80),
    description VARCHAR(255),
    selling_price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    is_available BOOLEAN DEFAULT TRUE
);
-- 8. MENU DETAILS
CREATE TABLE IF NOT EXISTS MenuDetails (
    menu_id INT NOT NULL,
    item_id INT NOT NULL,
    PRIMARY KEY (menu_id, item_id)
);
-- 9. INGREDIENT
CREATE TABLE IF NOT EXISTS Ingredient (
    ingredient_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    ingredient_name VARCHAR(150) NOT NULL,
    unit VARCHAR(30) NOT NULL,
    stock_quantity DECIMAL(12,3) DEFAULT 0,
    reorder_level DECIMAL(12,3) DEFAULT 0
);
-- 10. MENU ITEM INGREDIENT / RECIPE
CREATE TABLE IF NOT EXISTS MenuItemIngredient (
    item_id INT NOT NULL,
    ingredient_id INT NOT NULL,
    quantity_required DECIMAL(12,3) NOT NULL,
    PRIMARY KEY (item_id, ingredient_id)
);
-- 11. SUPPLIER
CREATE TABLE IF NOT EXISTS Supplier (
    supplier_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    supplier_name VARCHAR(150) NOT NULL,
    contact_person VARCHAR(100),
    phone VARCHAR(20),
    email VARCHAR(100),
    address VARCHAR(255)
);
-- 12. PURCHASE
CREATE TABLE IF NOT EXISTS Purchase (
    purchase_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    supplier_id INT NOT NULL,
    purchase_date DATE NOT NULL,
    total_amount DECIMAL(12,2) DEFAULT 0,
    purchase_status VARCHAR(30) DEFAULT 'PENDING'
);
-- 13. PURCHASE ITEM
CREATE TABLE IF NOT EXISTS PurchaseItem (
    purchase_id INT NOT NULL,
    ingredient_id INT NOT NULL,
    quantity DECIMAL(12,3) NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (purchase_id, ingredient_id)
);
-- 14. MEAL SESSION
CREATE TABLE IF NOT EXISTS MealSession (
    session_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    meal_type_id INT NOT NULL,
    menu_id INT,
    service_date DATE NOT NULL,
    start_time TIME,
    end_time TIME,
    session_status VARCHAR(20) DEFAULT 'SCHEDULED'
);
-- 15. CUSTOMER ORDER
CREATE TABLE IF NOT EXISTS CustomerOrder (
    order_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    customer_id INT,
    session_id INT,
    order_datetime DATETIME DEFAULT CURRENT_TIMESTAMP,
    order_type VARCHAR(30) DEFAULT 'DINE_IN',
    order_status VARCHAR(30) DEFAULT 'PLACED',
    total_amount DECIMAL(12,2) DEFAULT 0
);
-- 16. ORDER ITEM
CREATE TABLE IF NOT EXISTS OrderItem (
    order_id INT NOT NULL,
    item_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, item_id)
);
-- 17. MEAL ATTENDANCE
CREATE TABLE IF NOT EXISTS MealAttendance (
    session_id INT NOT NULL,
    customer_id INT NOT NULL,
    attendance_status VARCHAR(20) DEFAULT 'PRESENT',
    attendance_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id, customer_id)
);
-- 18. FOOD WASTE
CREATE TABLE IF NOT EXISTS FoodWaste (
    waste_id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    item_id INT,
    prepared_quantity DECIMAL(12,3) NOT NULL,
    consumed_quantity DECIMAL(12,3) NOT NULL,
    wasted_quantity DECIMAL(12,3) NOT NULL,
    unit VARCHAR(30) NOT NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
-- 19. FEEDBACK
CREATE TABLE IF NOT EXISTS Feedback (
    feedback_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    session_id INT,
    order_id INT,
    item_id INT,
    rating INT NOT NULL,
    comments TEXT,
    feedback_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);