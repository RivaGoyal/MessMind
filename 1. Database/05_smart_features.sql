USE MessMind;

-- =====================================================================
-- MESSMIND SMART FEATURES - SUPPORTING TABLES
-- ---------------------------------------------------------------------
-- Run this file after 01-04. It only CREATES new tables (IF NOT EXISTS)
-- and seed rows (INSERT IGNORE). It never alters or drops any existing
-- table or data, so it is safe to run more than once.
--
-- The Flask application also creates these tables automatically on first
-- use, so running this file manually is optional.
--
-- No foreign keys are added to existing tables on purpose, so existing
-- delete rules for outlets, customers and orders keep working unchanged.
-- =====================================================================


-- 20. STAFF ATTENDANCE
-- Already used by the existing application. Included here so a fresh
-- installation has every table the app needs. Skipped if it exists.
CREATE TABLE IF NOT EXISTS StaffAttendance (
    attendance_id INT AUTO_INCREMENT PRIMARY KEY,
    staff_id INT NOT NULL,
    attendance_date DATE NOT NULL,
    shift_name VARCHAR(50) NOT NULL,
    attendance_status VARCHAR(20) NOT NULL DEFAULT 'PRESENT',
    check_in TIME NULL,
    check_out TIME NULL,
    remarks VARCHAR(255) NULL,
    UNIQUE KEY uq_staff_date_shift (staff_id, attendance_date, shift_name)
);


-- 21. NOTIFICATION (Live Notification Center)
-- Persistent notifications with read / unread status and full history.
-- source_key stops the same alert being created twice.
CREATE TABLE IF NOT EXISTS Notification (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NULL,
    category VARCHAR(40) NOT NULL,
    severity VARCHAR(20) NOT NULL DEFAULT 'INFO',
    title VARCHAR(150) NOT NULL,
    message VARCHAR(500) NOT NULL,
    link VARCHAR(255) NULL,
    source_key VARCHAR(191) NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    read_at DATETIME NULL,
    UNIQUE KEY uq_notification_source (source_key),
    KEY idx_notification_read (is_read, created_at)
);


-- 22. CHECKLIST TASK (Smart Operational Checklist - standard tasks)
-- outlet_id NULL means the task applies to every outlet.
CREATE TABLE IF NOT EXISTS ChecklistTask (
    task_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NULL,
    task_title VARCHAR(200) NOT NULL,
    category VARCHAR(50) NOT NULL DEFAULT 'GENERAL',
    shift VARCHAR(30) NOT NULL DEFAULT 'OPENING',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 23. CHECKLIST COMPLETION (completion tracking per outlet and day)
-- task_key is 'STD:<task_id>' for standard tasks or 'AUTO:<rule>:<id>'
-- for tasks generated automatically from live data.
CREATE TABLE IF NOT EXISTS ChecklistCompletion (
    completion_id INT AUTO_INCREMENT PRIMARY KEY,
    outlet_id INT NOT NULL,
    checklist_date DATE NOT NULL,
    task_key VARCHAR(100) NOT NULL,
    task_title VARCHAR(255) NOT NULL,
    completed_by VARCHAR(100) NULL,
    notes VARCHAR(255) NULL,
    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_checklist_completion (outlet_id, checklist_date, task_key)
);


-- DEFAULT STANDARD CHECKLIST TASKS (inserted only when the table is empty)
INSERT INTO ChecklistTask (outlet_id, task_title, category, shift)
SELECT * FROM (
    SELECT NULL AS outlet_id, 'Check refrigerator and freezer temperatures' AS task_title, 'FOOD SAFETY' AS category, 'OPENING' AS shift
    UNION ALL SELECT NULL, 'Verify kitchen and dining area cleanliness', 'HYGIENE', 'OPENING'
    UNION ALL SELECT NULL, 'Confirm staff attendance for all shifts', 'STAFF', 'OPENING'
    UNION ALL SELECT NULL, 'Review today''s meal sessions and menus', 'PLANNING', 'OPENING'
    UNION ALL SELECT NULL, 'Check stock of key ingredients before service', 'INVENTORY', 'OPENING'
    UNION ALL SELECT NULL, 'Inspect food quality and serving temperature', 'FOOD SAFETY', 'SERVICE'
    UNION ALL SELECT NULL, 'Monitor order queue and service speed', 'SERVICE', 'SERVICE'
    UNION ALL SELECT NULL, 'Record prepared, consumed and wasted quantities', 'WASTE', 'CLOSING'
    UNION ALL SELECT NULL, 'Store leftover food safely and label it', 'FOOD SAFETY', 'CLOSING'
    UNION ALL SELECT NULL, 'Clean and sanitise cooking equipment', 'HYGIENE', 'CLOSING'
    UNION ALL SELECT NULL, 'Review customer feedback received today', 'FEEDBACK', 'CLOSING'
) AS defaults
WHERE NOT EXISTS (SELECT 1 FROM ChecklistTask);


-- =====================================================================
-- 24. APP USER (login and role-based access control)
-- Roles: ADMIN (everything), MANAGER (operations + analytics),
--        STAFF (daily operations), CUSTOMER (self-service portal only)
-- Passwords are stored only as salted PBKDF2-SHA256 hashes.
-- =====================================================================
CREATE TABLE IF NOT EXISTS AppUser (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    role VARCHAR(20) NOT NULL,
    outlet_id INT NULL,
    customer_id INT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    last_login DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_app_username (username),
    UNIQUE KEY uq_app_customer (customer_id),
    CONSTRAINT chk_app_role CHECK (role IN ('ADMIN', 'MANAGER', 'STAFF', 'CUSTOMER')),
    CONSTRAINT chk_app_customer_link CHECK (
        (role = 'CUSTOMER' AND customer_id IS NOT NULL) OR
        (role <> 'CUSTOMER' AND customer_id IS NULL)
    )
);

-- Default administrator. Username: admin  Password: Admin@123
-- The password must be changed at first login.
INSERT IGNORE INTO AppUser
(user_id, username, password_hash, full_name, role, must_change_password)
VALUES
(1, 'admin',
 'pbkdf2:sha256:1000000$OYY6kfZqLB8QgzH7$41aa1b9d3c8f77ae2aaa8f535cf97018e4aa43292532659405c439675c2dd9f8',
 'System Administrator', 'ADMIN', TRUE);


-- 25. LOGIN ATTEMPT (brute-force protection: 5 failures in 15 minutes locks the account)
CREATE TABLE IF NOT EXISTS LoginAttempt (
    attempt_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    ip_address VARCHAR(45) NULL,
    was_successful BOOLEAN NOT NULL,
    attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    KEY idx_login_attempt (username, attempted_at)
);


-- 26. AUDIT LOG (filled automatically by triggers in 5. Triggers/02_audit_triggers.sql)
CREATE TABLE IF NOT EXISTS AuditLog (
    audit_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    table_name VARCHAR(64) NOT NULL,
    record_id VARCHAR(64) NOT NULL,
    action VARCHAR(10) NOT NULL,
    changed_by VARCHAR(100) NOT NULL,
    old_data JSON NULL,
    new_data JSON NULL,
    changed_at TIMESTAMP(3) DEFAULT CURRENT_TIMESTAMP(3),
    KEY idx_audit_table (table_name, changed_at),
    KEY idx_audit_time (changed_at),
    CONSTRAINT chk_audit_action CHECK (action IN ('INSERT', 'UPDATE', 'DELETE'))
);


-- 27. SENTIMENT KEYWORD (lexicon used by fn_text_sentiment)
-- polarity: 1 = positive, -1 = negative, 0 = negation word ("not", "never")
CREATE TABLE IF NOT EXISTS SentimentKeyword (
    keyword VARCHAR(40) PRIMARY KEY,
    polarity TINYINT NOT NULL,
    CONSTRAINT chk_sentiment_polarity CHECK (polarity IN (-1, 0, 1))
);

INSERT IGNORE INTO SentimentKeyword (keyword, polarity) VALUES
('good',1),('great',1),('excellent',1),('tasty',1),('delicious',1),('loved',1),('love',1),('nice',1),
('fresh',1),('hot',1),('amazing',1),('awesome',1),('perfect',1),('best',1),('fantastic',1),('clean',1),
('friendly',1),('quick',1),('fast',1),('yummy',1),('satisfied',1),('wonderful',1),('enjoyed',1),
('polite',1),('fair',1),('affordable',1),('generous',1),('superb',1),('happy',1),
('bad',-1),('poor',-1),('cold',-1),('stale',-1),('oily',-1),('salty',-1),('spicy',-1),('bland',-1),
('late',-1),('slow',-1),('dirty',-1),('rude',-1),('worst',-1),('terrible',-1),('awful',-1),('small',-1),
('less',-1),('overpriced',-1),('expensive',-1),('raw',-1),('burnt',-1),('undercooked',-1),('hair',-1),
('smell',-1),('smelly',-1),('waited',-1),('wait',-1),('delay',-1),('delayed',-1),('tasteless',-1),
('unhygienic',-1),('disappointed',-1),('disappointing',-1),('hard',-1),('soggy',-1),('insufficient',-1),
('costly',-1),('average',-1),('okay',-1),('ok',-1),
('not',0),('no',0),('never',0),('hardly',0),('isnt',0),('wasnt',0),('didnt',0),('dont',0),('nothing',0);


-- 28. FEEDBACK THEME and THEME KEYWORD (complaint theme detection and suggested actions)
CREATE TABLE IF NOT EXISTS FeedbackTheme (
    theme_id INT PRIMARY KEY,
    theme_name VARCHAR(60) NOT NULL,
    suggested_action VARCHAR(255) NOT NULL,
    UNIQUE KEY uq_theme_name (theme_name)
);

CREATE TABLE IF NOT EXISTS ThemeKeyword (
    theme_id INT NOT NULL,
    keyword VARCHAR(40) NOT NULL,
    PRIMARY KEY (theme_id, keyword),
    CONSTRAINT fk_theme_keyword_theme FOREIGN KEY (theme_id) REFERENCES FeedbackTheme (theme_id)
);

INSERT IGNORE INTO FeedbackTheme (theme_id, theme_name, suggested_action) VALUES
(1, 'Taste & flavour', 'Review recipes and seasoning with the head cook.'),
(2, 'Food temperature', 'Check holding and serving temperatures; serve closer to preparation time.'),
(3, 'Freshness & quality', 'Audit ingredient freshness and cooking times.'),
(4, 'Portion size', 'Standardise portion sizes and review serving tools.'),
(5, 'Price & value', 'Review item pricing against portion size and competitors.'),
(6, 'Service speed', 'Add serving staff at peak hours and pre-prepare popular items.'),
(7, 'Hygiene', 'Run an immediate hygiene inspection of kitchen and dining areas.'),
(8, 'Staff behaviour', 'Brief staff on customer service and follow up on complaints.');

INSERT IGNORE INTO ThemeKeyword (theme_id, keyword) VALUES
(1,'taste'),(1,'tasty'),(1,'tasteless'),(1,'bland'),(1,'flavour'),(1,'flavor'),(1,'salty'),(1,'spicy'),(1,'delicious'),(1,'yummy'),(1,'sweet'),
(2,'cold'),(2,'hot'),(2,'warm'),(2,'temperature'),(2,'lukewarm'),(2,'hotter'),
(3,'fresh'),(3,'stale'),(3,'raw'),(3,'burnt'),(3,'undercooked'),(3,'quality'),(3,'soggy'),(3,'hard'),(3,'oily'),
(4,'portion'),(4,'quantity'),(4,'small'),(4,'less'),(4,'insufficient'),(4,'generous'),(4,'more'),
(5,'price'),(5,'overpriced'),(5,'expensive'),(5,'costly'),(5,'value'),(5,'cheap'),(5,'affordable'),(5,'money'),
(6,'slow'),(6,'late'),(6,'wait'),(6,'waited'),(6,'delay'),(6,'delayed'),(6,'quick'),(6,'fast'),(6,'time'),
(7,'dirty'),(7,'clean'),(7,'hygiene'),(7,'unhygienic'),(7,'hair'),(7,'smell'),(7,'smelly'),(7,'fly'),
(8,'staff'),(8,'rude'),(8,'polite'),(8,'friendly'),(8,'behaviour'),(8,'behavior'),(8,'service'),(8,'waiter');
