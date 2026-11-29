-- =====================================================================
-- MessMind - Self registration (accounts created by the users themselves)
-- =====================================================================
-- * Customers create their own portal password with their phone number.
-- * Staff / managers request an account; an ADMIN approves or rejects it.
-- Safe to run again (columns are added only when missing).
-- =====================================================================

USE MessMind;

DROP PROCEDURE IF EXISTS sp_add_column_if_missing;

DELIMITER $$

CREATE PROCEDURE sp_add_column_if_missing(
    IN p_table VARCHAR(64),
    IN p_column VARCHAR(64),
    IN p_definition VARCHAR(500)
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = p_table AND COLUMN_NAME = p_column
    ) THEN
        SET @ddl = CONCAT('ALTER TABLE `', p_table, '` ADD COLUMN `', p_column, '` ', p_definition);
        PREPARE stmt FROM @ddl;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END IF;
END$$

DELIMITER ;

-- PENDING  = signed up, waiting for an admin (cannot sign in yet)
-- APPROVED = normal account (every account created by an admin is APPROVED)
CALL sp_add_column_if_missing('AppUser', 'approval_status',
     "VARCHAR(20) NOT NULL DEFAULT 'APPROVED'");
CALL sp_add_column_if_missing('AppUser', 'self_registered',
     'BOOLEAN NOT NULL DEFAULT FALSE');

DROP PROCEDURE IF EXISTS sp_add_column_if_missing;

-- CHECK constraint (added once)
SET @has_check = (
    SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'AppUser'
      AND CONSTRAINT_NAME = 'chk_app_approval'
);
SET @ddl = IF(@has_check = 0,
    "ALTER TABLE AppUser ADD CONSTRAINT chk_app_approval CHECK (approval_status IN ('PENDING', 'APPROVED'))",
    'DO 0');
PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
