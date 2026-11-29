-- =====================================================================
-- MessMind - Account self-registration and approval procedures
-- =====================================================================
-- Passwords are hashed by the application (PBKDF2) and only the hash is
-- passed in. All rules (who may register, duplicates, approval) live here.
--
--   sp_register_customer_account   customer creates a portal password
--   sp_request_staff_account       staff / manager asks for an account
--   sp_approve_account             admin approves a pending account
--   sp_reject_account              admin rejects (deletes) a pending account
--   vw_pending_accounts            pending sign-ups for the admin
-- =====================================================================

USE MessMind;

DROP FUNCTION IF EXISTS fn_phone_digits;
DROP FUNCTION IF EXISTS fn_name_key;
DROP PROCEDURE IF EXISTS sp_register_customer_account;
DROP PROCEDURE IF EXISTS sp_request_staff_account;
DROP PROCEDURE IF EXISTS sp_approve_account;
DROP PROCEDURE IF EXISTS sp_reject_account;
DROP VIEW IF EXISTS vw_pending_accounts;

DELIMITER $$

-- Last 10 digits of a phone number ("+91 98765-43210" -> "9876543210")
CREATE FUNCTION fn_phone_digits(p_phone VARCHAR(30))
RETURNS VARCHAR(20)
DETERMINISTIC
NO SQL
BEGIN
    DECLARE v_digits VARCHAR(30);
    SET v_digits = REGEXP_REPLACE(IFNULL(p_phone, ''), '[^0-9]', '');
    RETURN IF(CHAR_LENGTH(v_digits) > 10, RIGHT(v_digits, 10), v_digits);
END$$


-- Name in comparable form: lower case, letters only ("Kabir  Sharma." -> "kabirsharma")
CREATE FUNCTION fn_name_key(p_name VARCHAR(150))
RETURNS VARCHAR(150)
DETERMINISTIC
NO SQL
BEGIN
    RETURN REGEXP_REPLACE(LOWER(IFNULL(p_name, '')), '[^a-z]', '');
END$$


-- ---------------------------------------------------------------------
-- Customer sign-up for the self-service portal.
--   * Phone already registered by the mess  -> the name must match our
--     record; the account is ACTIVE immediately.
--   * Phone not known                       -> a new customer is created
--     for the chosen outlet; the account is ACTIVE immediately too
--     (customers never need approval - only staff accounts do).
-- Returns: status ('ACTIVE' / 'PENDING'), username (the phone number).
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_register_customer_account(
    IN p_phone VARCHAR(30),
    IN p_full_name VARCHAR(150),
    IN p_password_hash VARCHAR(255),
    IN p_outlet_id INT
)
BEGIN
    DECLARE v_phone VARCHAR(20);
    DECLARE v_customer_id INT DEFAULT NULL;
    DECLARE v_customer_name VARCHAR(150);
    DECLARE v_outlet_id INT;
    DECLARE v_status VARCHAR(10);

    SET v_phone = fn_phone_digits(p_phone);
    SET p_full_name = TRIM(p_full_name);

    IF CHAR_LENGTH(v_phone) <> 10 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Enter a valid 10-digit mobile number.';
    END IF;
    IF CHAR_LENGTH(p_full_name) < 2 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Enter your full name.';
    END IF;
    IF EXISTS (SELECT 1 FROM AppUser WHERE username = v_phone) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
            'An account already exists for this mobile number. Sign in, or ask the mess to reset your password.';
    END IF;

    -- Customer already known to the mess (and not yet linked to an account)?
    SELECT c.customer_id, c.customer_name, c.outlet_id
      INTO v_customer_id, v_customer_name, v_outlet_id
    FROM Customer c
    WHERE fn_phone_digits(c.phone) = v_phone
      AND NOT EXISTS (SELECT 1 FROM AppUser u WHERE u.customer_id = c.customer_id)
    ORDER BY c.customer_id
    LIMIT 1;

    START TRANSACTION;

    IF v_customer_id IS NOT NULL THEN
        -- Known customer: the name typed must match the mess record
        -- (full name, or at least the first name).
        IF fn_name_key(p_full_name) <> fn_name_key(v_customer_name)
           AND fn_name_key(SUBSTRING_INDEX(p_full_name, ' ', 1))
               <> fn_name_key(SUBSTRING_INDEX(TRIM(v_customer_name), ' ', 1)) THEN
            ROLLBACK;
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
                'The name does not match the mess records for this mobile number.';
        END IF;

        INSERT INTO AppUser (username, password_hash, full_name, role, outlet_id, customer_id,
                             is_active, must_change_password, approval_status, self_registered)
        VALUES (v_phone, p_password_hash, v_customer_name, 'CUSTOMER', v_outlet_id, v_customer_id,
                TRUE, FALSE, 'APPROVED', TRUE);
        SET v_status = 'ACTIVE';
    ELSE
        IF p_outlet_id IS NULL OR NOT EXISTS (SELECT 1 FROM Outlet WHERE outlet_id = p_outlet_id) THEN
            ROLLBACK;
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
                'This mobile number is new to us. Select your mess / outlet to create your account.';
        END IF;

        INSERT INTO Customer (outlet_id, customer_name, customer_type, phone)
        VALUES (p_outlet_id, p_full_name, 'REGULAR', v_phone);
        SET v_customer_id = LAST_INSERT_ID();

        INSERT INTO AppUser (username, password_hash, full_name, role, outlet_id, customer_id,
                             is_active, must_change_password, approval_status, self_registered)
        VALUES (v_phone, p_password_hash, p_full_name, 'CUSTOMER', p_outlet_id, v_customer_id,
                TRUE, FALSE, 'APPROVED', TRUE);

        -- Information only - no approval needed for customers
        INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
        VALUES (p_outlet_id, 'ACCOUNTS', 'INFO',
                CONCAT('New customer joined: ', p_full_name),
                CONCAT('Mobile ', v_phone, ' created a customer app account.'),
                '/customers', CONCAT('CUSTJOIN:', LAST_INSERT_ID()));
        SET v_status = 'ACTIVE';
    END IF;

    COMMIT;
    SELECT v_status AS status, v_phone AS username;
END$$


-- ---------------------------------------------------------------------
-- Staff / manager asks for an account (always waits for an admin).
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_request_staff_account(
    IN p_username VARCHAR(50),
    IN p_full_name VARCHAR(150),
    IN p_password_hash VARCHAR(255),
    IN p_role VARCHAR(20),
    IN p_outlet_id INT
)
BEGIN
    DECLARE v_user_id INT;

    SET p_username = TRIM(p_username);
    SET p_full_name = TRIM(p_full_name);
    SET p_role = UPPER(TRIM(p_role));

    IF NOT REGEXP_LIKE(p_username, '^[A-Za-z0-9._-]{3,50}$') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
            'Username must be 3-50 characters: letters, numbers, dot, dash or underscore.';
    END IF;
    IF CHAR_LENGTH(p_full_name) < 2 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Enter your full name.';
    END IF;
    IF p_role NOT IN ('STAFF', 'MANAGER') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'You can request a Staff or Manager account.';
    END IF;
    IF p_outlet_id IS NULL OR NOT EXISTS (SELECT 1 FROM Outlet WHERE outlet_id = p_outlet_id) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select the outlet you work at.';
    END IF;
    IF EXISTS (SELECT 1 FROM AppUser WHERE username = p_username) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This username is already taken. Choose another one.';
    END IF;

    INSERT INTO AppUser (username, password_hash, full_name, role, outlet_id, customer_id,
                         is_active, must_change_password, approval_status, self_registered)
    VALUES (p_username, p_password_hash, p_full_name, p_role, p_outlet_id, NULL,
            FALSE, FALSE, 'PENDING', TRUE);
    SET v_user_id = LAST_INSERT_ID();

    INSERT IGNORE INTO Notification (outlet_id, category, severity, title, message, link, source_key)
    VALUES (p_outlet_id, 'ACCOUNTS', 'WARNING',
            CONCAT('Account request: ', p_full_name, ' (', p_role, ')'),
            CONCAT('Username "', p_username, '" is waiting for approval on the Users page.'),
            '/admin/users', CONCAT('SIGNUP:', v_user_id));

    SELECT 'PENDING' AS status, p_username AS username;
END$$


-- ---------------------------------------------------------------------
-- Admin approves a pending account (role may be changed for staff).
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_approve_account(
    IN p_user_id INT,
    IN p_role VARCHAR(20)
)
BEGIN
    DECLARE v_role VARCHAR(20);
    DECLARE v_status VARCHAR(20);

    SELECT role, approval_status INTO v_role, v_status FROM AppUser WHERE user_id = p_user_id;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'User not found.';
    END IF;
    IF v_status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This account is not waiting for approval.';
    END IF;

    SET p_role = UPPER(NULLIF(TRIM(IFNULL(p_role, '')), ''));
    IF v_role = 'CUSTOMER' OR p_role IS NULL THEN
        SET p_role = v_role;
    ELSEIF p_role NOT IN ('ADMIN', 'MANAGER', 'STAFF') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Select a valid role.';
    END IF;

    UPDATE AppUser
    SET approval_status = 'APPROVED', is_active = TRUE, role = p_role
    WHERE user_id = p_user_id;

    UPDATE Notification SET is_read = TRUE, read_at = NOW()
    WHERE source_key = CONCAT('SIGNUP:', p_user_id);
END$$


-- ---------------------------------------------------------------------
-- Admin rejects a pending account. A customer record created during
-- sign-up is removed too, unless it already has orders or feedback.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_reject_account(IN p_user_id INT)
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_customer_id INT;

    SELECT approval_status, customer_id INTO v_status, v_customer_id
    FROM AppUser WHERE user_id = p_user_id;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'User not found.';
    END IF;
    IF v_status <> 'PENDING' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
            'Only pending sign-ups can be rejected. Deactivate other accounts instead.';
    END IF;

    START TRANSACTION;
    DELETE FROM AppUser WHERE user_id = p_user_id;

    IF v_customer_id IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM CustomerOrder WHERE customer_id = v_customer_id)
       AND NOT EXISTS (SELECT 1 FROM Feedback WHERE customer_id = v_customer_id) THEN
        DELETE FROM Customer WHERE customer_id = v_customer_id;
    END IF;

    DELETE FROM Notification WHERE source_key = CONCAT('SIGNUP:', p_user_id);
    COMMIT;
END$$

DELIMITER ;


-- Pending sign-ups, oldest first (shown at the top of the Users page)
CREATE VIEW vw_pending_accounts AS
SELECT u.user_id, u.username, u.full_name, u.role, u.created_at,
       o.outlet_name, c.phone AS customer_phone
FROM AppUser u
LEFT JOIN Outlet o ON o.outlet_id = u.outlet_id
LEFT JOIN Customer c ON c.customer_id = u.customer_id
WHERE u.approval_status = 'PENDING';
