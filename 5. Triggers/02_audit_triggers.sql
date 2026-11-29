USE MessMind;

-- =====================================================================
-- MESSMIND AUDIT TRIGGERS
-- ---------------------------------------------------------------------
-- Every INSERT, UPDATE and DELETE on the main business tables is written
-- to AuditLog with the old and new row as JSON.
--
-- changed_by: the web application runs  SET @app_user = '<username>'  on
-- every connection, so the log shows the MessMind user. Changes made
-- directly in MySQL Workbench show the MySQL account (CURRENT_USER()).
--
-- Notes
-- * Ingredient UPDATE is logged only when master data changes (name, unit,
--   reorder level) or when stock is changed by hand. Stock movements made
--   by the order and purchase triggers are already recorded in OrderItem
--   and PurchaseItem, so they are not duplicated here.
-- * AppUser never logs password hashes.
-- * UPDATE rows are written only when at least one column really changed.
-- Run after 1. Database/05_smart_features.sql.
-- =====================================================================

DROP TRIGGER IF EXISTS trg_audit_organization_insert;
DROP TRIGGER IF EXISTS trg_audit_organization_update;
DROP TRIGGER IF EXISTS trg_audit_organization_delete;
DROP TRIGGER IF EXISTS trg_audit_outlet_insert;
DROP TRIGGER IF EXISTS trg_audit_outlet_update;
DROP TRIGGER IF EXISTS trg_audit_outlet_delete;
DROP TRIGGER IF EXISTS trg_audit_customer_insert;
DROP TRIGGER IF EXISTS trg_audit_customer_update;
DROP TRIGGER IF EXISTS trg_audit_customer_delete;
DROP TRIGGER IF EXISTS trg_audit_staff_insert;
DROP TRIGGER IF EXISTS trg_audit_staff_update;
DROP TRIGGER IF EXISTS trg_audit_staff_delete;
DROP TRIGGER IF EXISTS trg_audit_menuitem_insert;
DROP TRIGGER IF EXISTS trg_audit_menuitem_update;
DROP TRIGGER IF EXISTS trg_audit_menuitem_delete;
DROP TRIGGER IF EXISTS trg_audit_menu_insert;
DROP TRIGGER IF EXISTS trg_audit_menu_update;
DROP TRIGGER IF EXISTS trg_audit_menu_delete;
DROP TRIGGER IF EXISTS trg_audit_ingredient_insert;
DROP TRIGGER IF EXISTS trg_audit_ingredient_update;
DROP TRIGGER IF EXISTS trg_audit_ingredient_delete;
DROP TRIGGER IF EXISTS trg_audit_supplier_insert;
DROP TRIGGER IF EXISTS trg_audit_supplier_update;
DROP TRIGGER IF EXISTS trg_audit_supplier_delete;
DROP TRIGGER IF EXISTS trg_audit_purchase_insert;
DROP TRIGGER IF EXISTS trg_audit_purchase_update;
DROP TRIGGER IF EXISTS trg_audit_purchase_delete;
DROP TRIGGER IF EXISTS trg_audit_customerorder_insert;
DROP TRIGGER IF EXISTS trg_audit_customerorder_update;
DROP TRIGGER IF EXISTS trg_audit_customerorder_delete;
DROP TRIGGER IF EXISTS trg_audit_foodwaste_insert;
DROP TRIGGER IF EXISTS trg_audit_foodwaste_update;
DROP TRIGGER IF EXISTS trg_audit_foodwaste_delete;
DROP TRIGGER IF EXISTS trg_audit_feedback_insert;
DROP TRIGGER IF EXISTS trg_audit_feedback_update;
DROP TRIGGER IF EXISTS trg_audit_feedback_delete;
DROP TRIGGER IF EXISTS trg_audit_staffattendance_insert;
DROP TRIGGER IF EXISTS trg_audit_staffattendance_update;
DROP TRIGGER IF EXISTS trg_audit_staffattendance_delete;
DROP TRIGGER IF EXISTS trg_audit_mealsession_insert;
DROP TRIGGER IF EXISTS trg_audit_mealsession_update;
DROP TRIGGER IF EXISTS trg_audit_mealsession_delete;
DROP TRIGGER IF EXISTS trg_audit_appuser_insert;
DROP TRIGGER IF EXISTS trg_audit_appuser_update;
DROP TRIGGER IF EXISTS trg_audit_appuser_delete;

DELIMITER $$

CREATE TRIGGER trg_audit_organization_insert
AFTER INSERT ON Organization
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Organization', NEW.organization_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('organization_id', NEW.organization_id, 'organization_name', NEW.organization_name, 'organization_type', NEW.organization_type, 'email', NEW.email, 'phone', NEW.phone, 'address', NEW.address, 'created_at', NEW.created_at));
END$$

CREATE TRIGGER trg_audit_organization_update
AFTER UPDATE ON Organization
FOR EACH ROW
BEGIN
    IF NOT (OLD.organization_id <=> NEW.organization_id) OR NOT (OLD.organization_name <=> NEW.organization_name) OR NOT (OLD.organization_type <=> NEW.organization_type) OR NOT (OLD.email <=> NEW.email) OR NOT (OLD.phone <=> NEW.phone) OR NOT (OLD.address <=> NEW.address) OR NOT (OLD.created_at <=> NEW.created_at) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Organization', NEW.organization_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('organization_id', OLD.organization_id, 'organization_name', OLD.organization_name, 'organization_type', OLD.organization_type, 'email', OLD.email, 'phone', OLD.phone, 'address', OLD.address, 'created_at', OLD.created_at),
                JSON_OBJECT('organization_id', NEW.organization_id, 'organization_name', NEW.organization_name, 'organization_type', NEW.organization_type, 'email', NEW.email, 'phone', NEW.phone, 'address', NEW.address, 'created_at', NEW.created_at));
    END IF;
END$$

CREATE TRIGGER trg_audit_organization_delete
AFTER DELETE ON Organization
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Organization', OLD.organization_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('organization_id', OLD.organization_id, 'organization_name', OLD.organization_name, 'organization_type', OLD.organization_type, 'email', OLD.email, 'phone', OLD.phone, 'address', OLD.address, 'created_at', OLD.created_at),
            NULL);
END$$

CREATE TRIGGER trg_audit_outlet_insert
AFTER INSERT ON Outlet
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Outlet', NEW.outlet_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('outlet_id', NEW.outlet_id, 'organization_id', NEW.organization_id, 'outlet_name', NEW.outlet_name, 'address', NEW.address, 'city', NEW.city, 'contact_number', NEW.contact_number, 'created_at', NEW.created_at));
END$$

CREATE TRIGGER trg_audit_outlet_update
AFTER UPDATE ON Outlet
FOR EACH ROW
BEGIN
    IF NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.organization_id <=> NEW.organization_id) OR NOT (OLD.outlet_name <=> NEW.outlet_name) OR NOT (OLD.address <=> NEW.address) OR NOT (OLD.city <=> NEW.city) OR NOT (OLD.contact_number <=> NEW.contact_number) OR NOT (OLD.created_at <=> NEW.created_at) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Outlet', NEW.outlet_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('outlet_id', OLD.outlet_id, 'organization_id', OLD.organization_id, 'outlet_name', OLD.outlet_name, 'address', OLD.address, 'city', OLD.city, 'contact_number', OLD.contact_number, 'created_at', OLD.created_at),
                JSON_OBJECT('outlet_id', NEW.outlet_id, 'organization_id', NEW.organization_id, 'outlet_name', NEW.outlet_name, 'address', NEW.address, 'city', NEW.city, 'contact_number', NEW.contact_number, 'created_at', NEW.created_at));
    END IF;
END$$

CREATE TRIGGER trg_audit_outlet_delete
AFTER DELETE ON Outlet
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Outlet', OLD.outlet_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('outlet_id', OLD.outlet_id, 'organization_id', OLD.organization_id, 'outlet_name', OLD.outlet_name, 'address', OLD.address, 'city', OLD.city, 'contact_number', OLD.contact_number, 'created_at', OLD.created_at),
            NULL);
END$$

CREATE TRIGGER trg_audit_customer_insert
AFTER INSERT ON Customer
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Customer', NEW.customer_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('customer_id', NEW.customer_id, 'outlet_id', NEW.outlet_id, 'customer_name', NEW.customer_name, 'customer_type', NEW.customer_type, 'email', NEW.email, 'phone', NEW.phone, 'created_at', NEW.created_at));
END$$

CREATE TRIGGER trg_audit_customer_update
AFTER UPDATE ON Customer
FOR EACH ROW
BEGIN
    IF NOT (OLD.customer_id <=> NEW.customer_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.customer_name <=> NEW.customer_name) OR NOT (OLD.customer_type <=> NEW.customer_type) OR NOT (OLD.email <=> NEW.email) OR NOT (OLD.phone <=> NEW.phone) OR NOT (OLD.created_at <=> NEW.created_at) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Customer', NEW.customer_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('customer_id', OLD.customer_id, 'outlet_id', OLD.outlet_id, 'customer_name', OLD.customer_name, 'customer_type', OLD.customer_type, 'email', OLD.email, 'phone', OLD.phone, 'created_at', OLD.created_at),
                JSON_OBJECT('customer_id', NEW.customer_id, 'outlet_id', NEW.outlet_id, 'customer_name', NEW.customer_name, 'customer_type', NEW.customer_type, 'email', NEW.email, 'phone', NEW.phone, 'created_at', NEW.created_at));
    END IF;
END$$

CREATE TRIGGER trg_audit_customer_delete
AFTER DELETE ON Customer
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Customer', OLD.customer_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('customer_id', OLD.customer_id, 'outlet_id', OLD.outlet_id, 'customer_name', OLD.customer_name, 'customer_type', OLD.customer_type, 'email', OLD.email, 'phone', OLD.phone, 'created_at', OLD.created_at),
            NULL);
END$$

CREATE TRIGGER trg_audit_staff_insert
AFTER INSERT ON Staff
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Staff', NEW.staff_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('staff_id', NEW.staff_id, 'outlet_id', NEW.outlet_id, 'staff_name', NEW.staff_name, 'designation', NEW.designation, 'phone', NEW.phone, 'email', NEW.email, 'joining_date', NEW.joining_date));
END$$

CREATE TRIGGER trg_audit_staff_update
AFTER UPDATE ON Staff
FOR EACH ROW
BEGIN
    IF NOT (OLD.staff_id <=> NEW.staff_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.staff_name <=> NEW.staff_name) OR NOT (OLD.designation <=> NEW.designation) OR NOT (OLD.phone <=> NEW.phone) OR NOT (OLD.email <=> NEW.email) OR NOT (OLD.joining_date <=> NEW.joining_date) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Staff', NEW.staff_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('staff_id', OLD.staff_id, 'outlet_id', OLD.outlet_id, 'staff_name', OLD.staff_name, 'designation', OLD.designation, 'phone', OLD.phone, 'email', OLD.email, 'joining_date', OLD.joining_date),
                JSON_OBJECT('staff_id', NEW.staff_id, 'outlet_id', NEW.outlet_id, 'staff_name', NEW.staff_name, 'designation', NEW.designation, 'phone', NEW.phone, 'email', NEW.email, 'joining_date', NEW.joining_date));
    END IF;
END$$

CREATE TRIGGER trg_audit_staff_delete
AFTER DELETE ON Staff
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Staff', OLD.staff_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('staff_id', OLD.staff_id, 'outlet_id', OLD.outlet_id, 'staff_name', OLD.staff_name, 'designation', OLD.designation, 'phone', OLD.phone, 'email', OLD.email, 'joining_date', OLD.joining_date),
            NULL);
END$$

CREATE TRIGGER trg_audit_menuitem_insert
AFTER INSERT ON MenuItem
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('MenuItem', NEW.item_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('item_id', NEW.item_id, 'outlet_id', NEW.outlet_id, 'item_name', NEW.item_name, 'category', NEW.category, 'description', NEW.description, 'selling_price', NEW.selling_price, 'is_available', NEW.is_available));
END$$

CREATE TRIGGER trg_audit_menuitem_update
AFTER UPDATE ON MenuItem
FOR EACH ROW
BEGIN
    IF NOT (OLD.item_id <=> NEW.item_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.item_name <=> NEW.item_name) OR NOT (OLD.category <=> NEW.category) OR NOT (OLD.description <=> NEW.description) OR NOT (OLD.selling_price <=> NEW.selling_price) OR NOT (OLD.is_available <=> NEW.is_available) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('MenuItem', NEW.item_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('item_id', OLD.item_id, 'outlet_id', OLD.outlet_id, 'item_name', OLD.item_name, 'category', OLD.category, 'description', OLD.description, 'selling_price', OLD.selling_price, 'is_available', OLD.is_available),
                JSON_OBJECT('item_id', NEW.item_id, 'outlet_id', NEW.outlet_id, 'item_name', NEW.item_name, 'category', NEW.category, 'description', NEW.description, 'selling_price', NEW.selling_price, 'is_available', NEW.is_available));
    END IF;
END$$

CREATE TRIGGER trg_audit_menuitem_delete
AFTER DELETE ON MenuItem
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('MenuItem', OLD.item_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('item_id', OLD.item_id, 'outlet_id', OLD.outlet_id, 'item_name', OLD.item_name, 'category', OLD.category, 'description', OLD.description, 'selling_price', OLD.selling_price, 'is_available', OLD.is_available),
            NULL);
END$$

CREATE TRIGGER trg_audit_menu_insert
AFTER INSERT ON Menu
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Menu', NEW.menu_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('menu_id', NEW.menu_id, 'outlet_id', NEW.outlet_id, 'menu_name', NEW.menu_name, 'valid_from', NEW.valid_from, 'valid_to', NEW.valid_to, 'menu_status', NEW.menu_status));
END$$

CREATE TRIGGER trg_audit_menu_update
AFTER UPDATE ON Menu
FOR EACH ROW
BEGIN
    IF NOT (OLD.menu_id <=> NEW.menu_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.menu_name <=> NEW.menu_name) OR NOT (OLD.valid_from <=> NEW.valid_from) OR NOT (OLD.valid_to <=> NEW.valid_to) OR NOT (OLD.menu_status <=> NEW.menu_status) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Menu', NEW.menu_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('menu_id', OLD.menu_id, 'outlet_id', OLD.outlet_id, 'menu_name', OLD.menu_name, 'valid_from', OLD.valid_from, 'valid_to', OLD.valid_to, 'menu_status', OLD.menu_status),
                JSON_OBJECT('menu_id', NEW.menu_id, 'outlet_id', NEW.outlet_id, 'menu_name', NEW.menu_name, 'valid_from', NEW.valid_from, 'valid_to', NEW.valid_to, 'menu_status', NEW.menu_status));
    END IF;
END$$

CREATE TRIGGER trg_audit_menu_delete
AFTER DELETE ON Menu
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Menu', OLD.menu_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('menu_id', OLD.menu_id, 'outlet_id', OLD.outlet_id, 'menu_name', OLD.menu_name, 'valid_from', OLD.valid_from, 'valid_to', OLD.valid_to, 'menu_status', OLD.menu_status),
            NULL);
END$$

CREATE TRIGGER trg_audit_ingredient_insert
AFTER INSERT ON Ingredient
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Ingredient', NEW.ingredient_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('ingredient_id', NEW.ingredient_id, 'outlet_id', NEW.outlet_id, 'ingredient_name', NEW.ingredient_name, 'unit', NEW.unit, 'stock_quantity', NEW.stock_quantity, 'reorder_level', NEW.reorder_level));
END$$

CREATE TRIGGER trg_audit_ingredient_update
AFTER UPDATE ON Ingredient
FOR EACH ROW
BEGIN
    IF NOT (OLD.ingredient_name <=> NEW.ingredient_name) OR NOT (OLD.unit <=> NEW.unit) OR NOT (OLD.reorder_level <=> NEW.reorder_level) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR (NOT (OLD.stock_quantity <=> NEW.stock_quantity) AND @app_stock_edit = 1) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Ingredient', NEW.ingredient_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('ingredient_id', OLD.ingredient_id, 'outlet_id', OLD.outlet_id, 'ingredient_name', OLD.ingredient_name, 'unit', OLD.unit, 'stock_quantity', OLD.stock_quantity, 'reorder_level', OLD.reorder_level),
                JSON_OBJECT('ingredient_id', NEW.ingredient_id, 'outlet_id', NEW.outlet_id, 'ingredient_name', NEW.ingredient_name, 'unit', NEW.unit, 'stock_quantity', NEW.stock_quantity, 'reorder_level', NEW.reorder_level));
    END IF;
END$$

CREATE TRIGGER trg_audit_ingredient_delete
AFTER DELETE ON Ingredient
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Ingredient', OLD.ingredient_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('ingredient_id', OLD.ingredient_id, 'outlet_id', OLD.outlet_id, 'ingredient_name', OLD.ingredient_name, 'unit', OLD.unit, 'stock_quantity', OLD.stock_quantity, 'reorder_level', OLD.reorder_level),
            NULL);
END$$

CREATE TRIGGER trg_audit_supplier_insert
AFTER INSERT ON Supplier
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Supplier', NEW.supplier_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('supplier_id', NEW.supplier_id, 'outlet_id', NEW.outlet_id, 'supplier_name', NEW.supplier_name, 'contact_person', NEW.contact_person, 'phone', NEW.phone, 'email', NEW.email, 'address', NEW.address));
END$$

CREATE TRIGGER trg_audit_supplier_update
AFTER UPDATE ON Supplier
FOR EACH ROW
BEGIN
    IF NOT (OLD.supplier_id <=> NEW.supplier_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.supplier_name <=> NEW.supplier_name) OR NOT (OLD.contact_person <=> NEW.contact_person) OR NOT (OLD.phone <=> NEW.phone) OR NOT (OLD.email <=> NEW.email) OR NOT (OLD.address <=> NEW.address) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Supplier', NEW.supplier_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('supplier_id', OLD.supplier_id, 'outlet_id', OLD.outlet_id, 'supplier_name', OLD.supplier_name, 'contact_person', OLD.contact_person, 'phone', OLD.phone, 'email', OLD.email, 'address', OLD.address),
                JSON_OBJECT('supplier_id', NEW.supplier_id, 'outlet_id', NEW.outlet_id, 'supplier_name', NEW.supplier_name, 'contact_person', NEW.contact_person, 'phone', NEW.phone, 'email', NEW.email, 'address', NEW.address));
    END IF;
END$$

CREATE TRIGGER trg_audit_supplier_delete
AFTER DELETE ON Supplier
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Supplier', OLD.supplier_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('supplier_id', OLD.supplier_id, 'outlet_id', OLD.outlet_id, 'supplier_name', OLD.supplier_name, 'contact_person', OLD.contact_person, 'phone', OLD.phone, 'email', OLD.email, 'address', OLD.address),
            NULL);
END$$

CREATE TRIGGER trg_audit_purchase_insert
AFTER INSERT ON Purchase
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Purchase', NEW.purchase_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('purchase_id', NEW.purchase_id, 'outlet_id', NEW.outlet_id, 'supplier_id', NEW.supplier_id, 'purchase_date', NEW.purchase_date, 'total_amount', NEW.total_amount, 'purchase_status', NEW.purchase_status));
END$$

CREATE TRIGGER trg_audit_purchase_update
AFTER UPDATE ON Purchase
FOR EACH ROW
FOLLOWS trg_update_stock_after_purchase
BEGIN
    IF NOT (OLD.purchase_id <=> NEW.purchase_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.supplier_id <=> NEW.supplier_id) OR NOT (OLD.purchase_date <=> NEW.purchase_date) OR NOT (OLD.total_amount <=> NEW.total_amount) OR NOT (OLD.purchase_status <=> NEW.purchase_status) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Purchase', NEW.purchase_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('purchase_id', OLD.purchase_id, 'outlet_id', OLD.outlet_id, 'supplier_id', OLD.supplier_id, 'purchase_date', OLD.purchase_date, 'total_amount', OLD.total_amount, 'purchase_status', OLD.purchase_status),
                JSON_OBJECT('purchase_id', NEW.purchase_id, 'outlet_id', NEW.outlet_id, 'supplier_id', NEW.supplier_id, 'purchase_date', NEW.purchase_date, 'total_amount', NEW.total_amount, 'purchase_status', NEW.purchase_status));
    END IF;
END$$

CREATE TRIGGER trg_audit_purchase_delete
AFTER DELETE ON Purchase
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Purchase', OLD.purchase_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('purchase_id', OLD.purchase_id, 'outlet_id', OLD.outlet_id, 'supplier_id', OLD.supplier_id, 'purchase_date', OLD.purchase_date, 'total_amount', OLD.total_amount, 'purchase_status', OLD.purchase_status),
            NULL);
END$$

CREATE TRIGGER trg_audit_customerorder_insert
AFTER INSERT ON CustomerOrder
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('CustomerOrder', NEW.order_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('order_id', NEW.order_id, 'outlet_id', NEW.outlet_id, 'customer_id', NEW.customer_id, 'session_id', NEW.session_id, 'order_datetime', NEW.order_datetime, 'order_type', NEW.order_type, 'order_status', NEW.order_status, 'total_amount', NEW.total_amount));
END$$

CREATE TRIGGER trg_audit_customerorder_update
AFTER UPDATE ON CustomerOrder
FOR EACH ROW
BEGIN
    IF NOT (OLD.order_id <=> NEW.order_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.customer_id <=> NEW.customer_id) OR NOT (OLD.session_id <=> NEW.session_id) OR NOT (OLD.order_datetime <=> NEW.order_datetime) OR NOT (OLD.order_type <=> NEW.order_type) OR NOT (OLD.order_status <=> NEW.order_status) OR NOT (OLD.total_amount <=> NEW.total_amount) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('CustomerOrder', NEW.order_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('order_id', OLD.order_id, 'outlet_id', OLD.outlet_id, 'customer_id', OLD.customer_id, 'session_id', OLD.session_id, 'order_datetime', OLD.order_datetime, 'order_type', OLD.order_type, 'order_status', OLD.order_status, 'total_amount', OLD.total_amount),
                JSON_OBJECT('order_id', NEW.order_id, 'outlet_id', NEW.outlet_id, 'customer_id', NEW.customer_id, 'session_id', NEW.session_id, 'order_datetime', NEW.order_datetime, 'order_type', NEW.order_type, 'order_status', NEW.order_status, 'total_amount', NEW.total_amount));
    END IF;
END$$

CREATE TRIGGER trg_audit_customerorder_delete
AFTER DELETE ON CustomerOrder
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('CustomerOrder', OLD.order_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('order_id', OLD.order_id, 'outlet_id', OLD.outlet_id, 'customer_id', OLD.customer_id, 'session_id', OLD.session_id, 'order_datetime', OLD.order_datetime, 'order_type', OLD.order_type, 'order_status', OLD.order_status, 'total_amount', OLD.total_amount),
            NULL);
END$$

CREATE TRIGGER trg_audit_foodwaste_insert
AFTER INSERT ON FoodWaste
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('FoodWaste', NEW.waste_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('waste_id', NEW.waste_id, 'session_id', NEW.session_id, 'item_id', NEW.item_id, 'prepared_quantity', NEW.prepared_quantity, 'consumed_quantity', NEW.consumed_quantity, 'wasted_quantity', NEW.wasted_quantity, 'unit', NEW.unit, 'recorded_at', NEW.recorded_at));
END$$

CREATE TRIGGER trg_audit_foodwaste_update
AFTER UPDATE ON FoodWaste
FOR EACH ROW
BEGIN
    IF NOT (OLD.waste_id <=> NEW.waste_id) OR NOT (OLD.session_id <=> NEW.session_id) OR NOT (OLD.item_id <=> NEW.item_id) OR NOT (OLD.prepared_quantity <=> NEW.prepared_quantity) OR NOT (OLD.consumed_quantity <=> NEW.consumed_quantity) OR NOT (OLD.wasted_quantity <=> NEW.wasted_quantity) OR NOT (OLD.unit <=> NEW.unit) OR NOT (OLD.recorded_at <=> NEW.recorded_at) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('FoodWaste', NEW.waste_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('waste_id', OLD.waste_id, 'session_id', OLD.session_id, 'item_id', OLD.item_id, 'prepared_quantity', OLD.prepared_quantity, 'consumed_quantity', OLD.consumed_quantity, 'wasted_quantity', OLD.wasted_quantity, 'unit', OLD.unit, 'recorded_at', OLD.recorded_at),
                JSON_OBJECT('waste_id', NEW.waste_id, 'session_id', NEW.session_id, 'item_id', NEW.item_id, 'prepared_quantity', NEW.prepared_quantity, 'consumed_quantity', NEW.consumed_quantity, 'wasted_quantity', NEW.wasted_quantity, 'unit', NEW.unit, 'recorded_at', NEW.recorded_at));
    END IF;
END$$

CREATE TRIGGER trg_audit_foodwaste_delete
AFTER DELETE ON FoodWaste
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('FoodWaste', OLD.waste_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('waste_id', OLD.waste_id, 'session_id', OLD.session_id, 'item_id', OLD.item_id, 'prepared_quantity', OLD.prepared_quantity, 'consumed_quantity', OLD.consumed_quantity, 'wasted_quantity', OLD.wasted_quantity, 'unit', OLD.unit, 'recorded_at', OLD.recorded_at),
            NULL);
END$$

CREATE TRIGGER trg_audit_feedback_insert
AFTER INSERT ON Feedback
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Feedback', NEW.feedback_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('feedback_id', NEW.feedback_id, 'customer_id', NEW.customer_id, 'session_id', NEW.session_id, 'order_id', NEW.order_id, 'item_id', NEW.item_id, 'rating', NEW.rating, 'comments', NEW.comments, 'feedback_date', NEW.feedback_date));
END$$

CREATE TRIGGER trg_audit_feedback_update
AFTER UPDATE ON Feedback
FOR EACH ROW
BEGIN
    IF NOT (OLD.feedback_id <=> NEW.feedback_id) OR NOT (OLD.customer_id <=> NEW.customer_id) OR NOT (OLD.session_id <=> NEW.session_id) OR NOT (OLD.order_id <=> NEW.order_id) OR NOT (OLD.item_id <=> NEW.item_id) OR NOT (OLD.rating <=> NEW.rating) OR NOT (OLD.comments <=> NEW.comments) OR NOT (OLD.feedback_date <=> NEW.feedback_date) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('Feedback', NEW.feedback_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('feedback_id', OLD.feedback_id, 'customer_id', OLD.customer_id, 'session_id', OLD.session_id, 'order_id', OLD.order_id, 'item_id', OLD.item_id, 'rating', OLD.rating, 'comments', OLD.comments, 'feedback_date', OLD.feedback_date),
                JSON_OBJECT('feedback_id', NEW.feedback_id, 'customer_id', NEW.customer_id, 'session_id', NEW.session_id, 'order_id', NEW.order_id, 'item_id', NEW.item_id, 'rating', NEW.rating, 'comments', NEW.comments, 'feedback_date', NEW.feedback_date));
    END IF;
END$$

CREATE TRIGGER trg_audit_feedback_delete
AFTER DELETE ON Feedback
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('Feedback', OLD.feedback_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('feedback_id', OLD.feedback_id, 'customer_id', OLD.customer_id, 'session_id', OLD.session_id, 'order_id', OLD.order_id, 'item_id', OLD.item_id, 'rating', OLD.rating, 'comments', OLD.comments, 'feedback_date', OLD.feedback_date),
            NULL);
END$$

CREATE TRIGGER trg_audit_staffattendance_insert
AFTER INSERT ON StaffAttendance
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('StaffAttendance', NEW.attendance_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('attendance_id', NEW.attendance_id, 'staff_id', NEW.staff_id, 'attendance_date', NEW.attendance_date, 'shift_name', NEW.shift_name, 'attendance_status', NEW.attendance_status, 'check_in', NEW.check_in, 'check_out', NEW.check_out, 'remarks', NEW.remarks));
END$$

CREATE TRIGGER trg_audit_staffattendance_update
AFTER UPDATE ON StaffAttendance
FOR EACH ROW
BEGIN
    IF NOT (OLD.attendance_id <=> NEW.attendance_id) OR NOT (OLD.staff_id <=> NEW.staff_id) OR NOT (OLD.attendance_date <=> NEW.attendance_date) OR NOT (OLD.shift_name <=> NEW.shift_name) OR NOT (OLD.attendance_status <=> NEW.attendance_status) OR NOT (OLD.check_in <=> NEW.check_in) OR NOT (OLD.check_out <=> NEW.check_out) OR NOT (OLD.remarks <=> NEW.remarks) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('StaffAttendance', NEW.attendance_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('attendance_id', OLD.attendance_id, 'staff_id', OLD.staff_id, 'attendance_date', OLD.attendance_date, 'shift_name', OLD.shift_name, 'attendance_status', OLD.attendance_status, 'check_in', OLD.check_in, 'check_out', OLD.check_out, 'remarks', OLD.remarks),
                JSON_OBJECT('attendance_id', NEW.attendance_id, 'staff_id', NEW.staff_id, 'attendance_date', NEW.attendance_date, 'shift_name', NEW.shift_name, 'attendance_status', NEW.attendance_status, 'check_in', NEW.check_in, 'check_out', NEW.check_out, 'remarks', NEW.remarks));
    END IF;
END$$

CREATE TRIGGER trg_audit_staffattendance_delete
AFTER DELETE ON StaffAttendance
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('StaffAttendance', OLD.attendance_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('attendance_id', OLD.attendance_id, 'staff_id', OLD.staff_id, 'attendance_date', OLD.attendance_date, 'shift_name', OLD.shift_name, 'attendance_status', OLD.attendance_status, 'check_in', OLD.check_in, 'check_out', OLD.check_out, 'remarks', OLD.remarks),
            NULL);
END$$

CREATE TRIGGER trg_audit_mealsession_insert
AFTER INSERT ON MealSession
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('MealSession', NEW.session_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('session_id', NEW.session_id, 'outlet_id', NEW.outlet_id, 'meal_type_id', NEW.meal_type_id, 'menu_id', NEW.menu_id, 'service_date', NEW.service_date, 'start_time', NEW.start_time, 'end_time', NEW.end_time, 'session_status', NEW.session_status));
END$$

CREATE TRIGGER trg_audit_mealsession_update
AFTER UPDATE ON MealSession
FOR EACH ROW
BEGIN
    IF NOT (OLD.session_id <=> NEW.session_id) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.meal_type_id <=> NEW.meal_type_id) OR NOT (OLD.menu_id <=> NEW.menu_id) OR NOT (OLD.service_date <=> NEW.service_date) OR NOT (OLD.start_time <=> NEW.start_time) OR NOT (OLD.end_time <=> NEW.end_time) OR NOT (OLD.session_status <=> NEW.session_status) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('MealSession', NEW.session_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('session_id', OLD.session_id, 'outlet_id', OLD.outlet_id, 'meal_type_id', OLD.meal_type_id, 'menu_id', OLD.menu_id, 'service_date', OLD.service_date, 'start_time', OLD.start_time, 'end_time', OLD.end_time, 'session_status', OLD.session_status),
                JSON_OBJECT('session_id', NEW.session_id, 'outlet_id', NEW.outlet_id, 'meal_type_id', NEW.meal_type_id, 'menu_id', NEW.menu_id, 'service_date', NEW.service_date, 'start_time', NEW.start_time, 'end_time', NEW.end_time, 'session_status', NEW.session_status));
    END IF;
END$$

CREATE TRIGGER trg_audit_mealsession_delete
AFTER DELETE ON MealSession
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('MealSession', OLD.session_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('session_id', OLD.session_id, 'outlet_id', OLD.outlet_id, 'meal_type_id', OLD.meal_type_id, 'menu_id', OLD.menu_id, 'service_date', OLD.service_date, 'start_time', OLD.start_time, 'end_time', OLD.end_time, 'session_status', OLD.session_status),
            NULL);
END$$

CREATE TRIGGER trg_audit_appuser_insert
AFTER INSERT ON AppUser
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('AppUser', NEW.user_id, 'INSERT', COALESCE(@app_user, CURRENT_USER()),
            NULL,
            JSON_OBJECT('user_id', NEW.user_id, 'username', NEW.username, 'full_name', NEW.full_name, 'role', NEW.role, 'outlet_id', NEW.outlet_id, 'customer_id', NEW.customer_id, 'is_active', NEW.is_active, 'must_change_password', NEW.must_change_password, 'last_login', NEW.last_login, 'created_at', NEW.created_at));
END$$

CREATE TRIGGER trg_audit_appuser_update
AFTER UPDATE ON AppUser
FOR EACH ROW
BEGIN
    IF NOT (OLD.user_id <=> NEW.user_id) OR NOT (OLD.username <=> NEW.username) OR NOT (OLD.full_name <=> NEW.full_name) OR NOT (OLD.role <=> NEW.role) OR NOT (OLD.outlet_id <=> NEW.outlet_id) OR NOT (OLD.customer_id <=> NEW.customer_id) OR NOT (OLD.is_active <=> NEW.is_active) OR NOT (OLD.must_change_password <=> NEW.must_change_password) OR NOT (OLD.last_login <=> NEW.last_login) OR NOT (OLD.created_at <=> NEW.created_at) THEN
        INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
        VALUES ('AppUser', NEW.user_id, 'UPDATE', COALESCE(@app_user, CURRENT_USER()),
                JSON_OBJECT('user_id', OLD.user_id, 'username', OLD.username, 'full_name', OLD.full_name, 'role', OLD.role, 'outlet_id', OLD.outlet_id, 'customer_id', OLD.customer_id, 'is_active', OLD.is_active, 'must_change_password', OLD.must_change_password, 'last_login', OLD.last_login, 'created_at', OLD.created_at),
                JSON_OBJECT('user_id', NEW.user_id, 'username', NEW.username, 'full_name', NEW.full_name, 'role', NEW.role, 'outlet_id', NEW.outlet_id, 'customer_id', NEW.customer_id, 'is_active', NEW.is_active, 'must_change_password', NEW.must_change_password, 'last_login', NEW.last_login, 'created_at', NEW.created_at));
    END IF;
END$$

CREATE TRIGGER trg_audit_appuser_delete
AFTER DELETE ON AppUser
FOR EACH ROW
BEGIN
    INSERT INTO AuditLog (table_name, record_id, action, changed_by, old_data, new_data)
    VALUES ('AppUser', OLD.user_id, 'DELETE', COALESCE(@app_user, CURRENT_USER()),
            JSON_OBJECT('user_id', OLD.user_id, 'username', OLD.username, 'full_name', OLD.full_name, 'role', OLD.role, 'outlet_id', OLD.outlet_id, 'customer_id', OLD.customer_id, 'is_active', OLD.is_active, 'must_change_password', OLD.must_change_password, 'last_login', OLD.last_login, 'created_at', OLD.created_at),
            NULL);
END$$

DELIMITER ;

-- CHECK
SELECT TRIGGER_NAME, EVENT_MANIPULATION, EVENT_OBJECT_TABLE FROM information_schema.TRIGGERS
WHERE TRIGGER_SCHEMA = 'MessMind' AND TRIGGER_NAME LIKE 'trg_audit_%' ORDER BY EVENT_OBJECT_TABLE;
