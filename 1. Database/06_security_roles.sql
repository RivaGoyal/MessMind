-- =====================================================================
-- MESSMIND DATABASE SECURITY - ROLES AND PRIVILEGES (DCL)
-- ---------------------------------------------------------------------
-- Run this file as root (or another account with CREATE ROLE / GRANT).
-- It is OPTIONAL for running the web application, but it shows how
-- access is controlled inside MySQL itself (least privilege).
--
-- Four database roles mirror the four application roles:
--   messmind_admin     full control of the MessMind schema
--   messmind_manager   read and change business data, run all procedures
--   messmind_staff     read data, record daily operations only
--   messmind_readonly  read data and run reports (e.g. for an auditor)
--
-- The application account 'messmind_app' gets the admin role because the
-- web application creates its support tables on first use.
-- CHANGE THE PASSWORDS BELOW before using this on a real server.
-- =====================================================================

-- 1. ROLES
CREATE ROLE IF NOT EXISTS 'messmind_admin', 'messmind_manager', 'messmind_staff', 'messmind_readonly';

-- 2. PRIVILEGES
-- Administrator: everything on the MessMind schema
GRANT ALL PRIVILEGES ON MessMind.* TO 'messmind_admin';

-- Manager: data changes and procedures, but no schema changes (no CREATE / DROP / ALTER)
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE, CREATE TEMPORARY TABLES, SHOW VIEW
    ON MessMind.* TO 'messmind_manager';

-- Staff: read everything, but only record daily operations
GRANT SELECT, EXECUTE, CREATE TEMPORARY TABLES ON MessMind.* TO 'messmind_staff';
GRANT INSERT, UPDATE ON MessMind.CustomerOrder        TO 'messmind_staff';
GRANT INSERT, UPDATE ON MessMind.OrderItem            TO 'messmind_staff';
GRANT INSERT, UPDATE ON MessMind.MealAttendance       TO 'messmind_staff';
GRANT INSERT, UPDATE ON MessMind.StaffAttendance      TO 'messmind_staff';
GRANT INSERT, UPDATE ON MessMind.FoodWaste            TO 'messmind_staff';
GRANT INSERT         ON MessMind.Feedback             TO 'messmind_staff';
GRANT INSERT         ON MessMind.Customer             TO 'messmind_staff';
GRANT INSERT, DELETE ON MessMind.ChecklistCompletion  TO 'messmind_staff';
GRANT UPDATE         ON MessMind.Notification         TO 'messmind_staff';
-- Stock is changed by the order triggers, which run with the trigger definer's rights.

-- Read-only: reports and analytics, no changes
GRANT SELECT, EXECUTE, CREATE TEMPORARY TABLES, SHOW VIEW ON MessMind.* TO 'messmind_readonly';
-- Sensitive tables are hidden from read-only users
REVOKE SELECT ON MessMind.* FROM 'messmind_readonly';
GRANT SELECT ON MessMind.Organization TO 'messmind_readonly';
GRANT SELECT ON MessMind.Outlet TO 'messmind_readonly';
GRANT SELECT ON MessMind.MenuItem TO 'messmind_readonly';
GRANT SELECT ON MessMind.Menu TO 'messmind_readonly';
GRANT SELECT ON MessMind.MealSession TO 'messmind_readonly';
GRANT SELECT ON MessMind.MealType TO 'messmind_readonly';
GRANT SELECT ON MessMind.FoodWaste TO 'messmind_readonly';
GRANT SELECT ON MessMind.Ingredient TO 'messmind_readonly';
GRANT SELECT ON MessMind.Purchase TO 'messmind_readonly';
GRANT SELECT ON MessMind.PurchaseItem TO 'messmind_readonly';
GRANT SELECT ON MessMind.Supplier TO 'messmind_readonly';
GRANT SELECT ON MessMind.CustomerOrder TO 'messmind_readonly';
GRANT SELECT ON MessMind.OrderItem TO 'messmind_readonly';
GRANT SELECT ON MessMind.vw_daily_outlet_sales TO 'messmind_readonly';
GRANT SELECT ON MessMind.vw_supplier_performance TO 'messmind_readonly';
GRANT SELECT ON MessMind.vw_ingredient_stock_status TO 'messmind_readonly';
GRANT SELECT ON MessMind.vw_menu_item_cost TO 'messmind_readonly';

-- 3. DATABASE ACCOUNTS (change the passwords!)
CREATE USER IF NOT EXISTS 'messmind_app'@'localhost' IDENTIFIED BY 'Change_Me_App_123!';
CREATE USER IF NOT EXISTS 'messmind_report'@'localhost' IDENTIFIED BY 'Change_Me_Report_123!';

GRANT 'messmind_admin' TO 'messmind_app'@'localhost';
GRANT 'messmind_readonly' TO 'messmind_report'@'localhost';

SET DEFAULT ROLE 'messmind_admin' TO 'messmind_app'@'localhost';
SET DEFAULT ROLE 'messmind_readonly' TO 'messmind_report'@'localhost';

-- 4. CHECK
SHOW GRANTS FOR 'messmind_staff';
SHOW GRANTS FOR 'messmind_app'@'localhost' USING 'messmind_admin';

-- To use the dedicated account, set in .env:
--   DB_USER=messmind_app
--   DB_PASSWORD=<the password you chose>
