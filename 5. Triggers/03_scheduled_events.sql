USE MessMind;

-- =====================================================================
-- MESSMIND SCHEDULED EVENTS (MySQL Event Scheduler)
-- ---------------------------------------------------------------------
-- The event scheduler must be ON. Check with:   SHOW VARIABLES LIKE 'event_scheduler';
-- Turn it on (needs an administrator account):  SET GLOBAL event_scheduler = ON;
-- To keep it on after a restart add  event_scheduler=ON  under [mysqld] in my.ini / my.cnf.
-- Run after 3. Procedures/04_operations_procedures.sql.
-- =====================================================================

DROP EVENT IF EXISTS ev_generate_notifications;
DROP EVENT IF EXISTS ev_cleanup_login_attempts;
DROP EVENT IF EXISTS ev_cleanup_read_notifications;

DELIMITER $$

-- 1. Refresh live notifications every 10 minutes, even when nobody has the app open
CREATE EVENT ev_generate_notifications
ON SCHEDULE EVERY 10 MINUTE
STARTS CURRENT_TIMESTAMP
COMMENT 'Creates new MessMind notifications from live operational data'
DO
BEGIN
    CALL sp_generate_notifications();
END$$

-- 2. Keep only 30 days of login attempts
CREATE EVENT ev_cleanup_login_attempts
ON SCHEDULE EVERY 1 DAY
STARTS TIMESTAMP(CURRENT_DATE + INTERVAL 1 DAY, '02:00:00')
COMMENT 'Removes login attempts older than 30 days'
DO
BEGIN
    DELETE FROM LoginAttempt WHERE attempted_at < NOW() - INTERVAL 30 DAY;
END$$

-- 3. Remove notifications that were read more than 90 days ago
CREATE EVENT ev_cleanup_read_notifications
ON SCHEDULE EVERY 1 DAY
STARTS TIMESTAMP(CURRENT_DATE + INTERVAL 1 DAY, '02:15:00')
COMMENT 'Removes read notifications older than 90 days'
DO
BEGIN
    DELETE FROM Notification WHERE is_read = TRUE AND read_at < NOW() - INTERVAL 90 DAY;
END$$

DELIMITER ;

-- CHECK
SELECT EVENT_NAME, STATUS, INTERVAL_VALUE, INTERVAL_FIELD, LAST_EXECUTED
FROM information_schema.EVENTS
WHERE EVENT_SCHEMA = 'MessMind';
