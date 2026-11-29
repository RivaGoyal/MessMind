USE MessMind;

-- =====================================================================
-- MESSMIND ANALYTICS FUNCTIONS
-- Reusable scoring rules used by the analytics views and procedures.
-- Run after 1. Database/05_smart_features.sql.
-- =====================================================================

DROP FUNCTION IF EXISTS fn_pct;
DROP FUNCTION IF EXISTS fn_clamp;
DROP FUNCTION IF EXISTS fn_grade;
DROP FUNCTION IF EXISTS fn_waste_score;
DROP FUNCTION IF EXISTS fn_attendance_credit;
DROP FUNCTION IF EXISTS fn_text_sentiment;
DROP FUNCTION IF EXISTS fn_feedback_sentiment;
DROP FUNCTION IF EXISTS fn_sentiment_label;
DROP FUNCTION IF EXISTS fn_supplier_score;
DROP FUNCTION IF EXISTS fn_forecast_confidence;

DELIMITER $$

-- 1. Safe percentage: part / whole * 100, returns 0 when whole is 0 or NULL
CREATE FUNCTION fn_pct(p_part DECIMAL(18,4), p_whole DECIMAL(18,4))
RETURNS DECIMAL(9,2)
DETERMINISTIC
NO SQL
BEGIN
    IF p_whole IS NULL OR p_whole = 0 THEN
        RETURN 0;
    END IF;
    RETURN ROUND(IFNULL(p_part, 0) / p_whole * 100, 2);
END$$


-- 2. Keep a value between a lower and an upper limit
CREATE FUNCTION fn_clamp(p_value DECIMAL(18,4), p_low DECIMAL(18,4), p_high DECIMAL(18,4))
RETURNS DECIMAL(18,4)
DETERMINISTIC
NO SQL
BEGIN
    RETURN GREATEST(p_low, LEAST(p_high, p_value));
END$$


-- 3. Letter grade for any 0-100 score
CREATE FUNCTION fn_grade(p_score DECIMAL(6,2))
RETURNS VARCHAR(3)
DETERMINISTIC
NO SQL
BEGIN
    RETURN CASE
        WHEN p_score IS NULL THEN 'N/A'
        WHEN p_score >= 85 THEN 'A'
        WHEN p_score >= 70 THEN 'B'
        WHEN p_score >= 55 THEN 'C'
        WHEN p_score >= 40 THEN 'D'
        ELSE 'E'
    END;
END$$


-- 4. Waste Reduction Score (0 - 100)
--    80% efficiency : 100 at 0% waste, 0 at 40% waste or more
--    20% trend      : 50 when unchanged, +/- 5 points per percentage point
--                     of improvement / deterioration vs previous period
CREATE FUNCTION fn_waste_score(p_current_pct DECIMAL(7,2), p_previous_pct DECIMAL(7,2))
RETURNS DECIMAL(5,1)
DETERMINISTIC
NO SQL
BEGIN
    DECLARE v_efficiency DECIMAL(7,2);
    DECLARE v_trend DECIMAL(7,2);

    IF p_current_pct IS NULL THEN
        RETURN NULL;
    END IF;

    SET v_efficiency = fn_clamp(100 - p_current_pct * 2.5, 0, 100);
    SET v_trend = IF(p_previous_pct IS NULL, 50,
                     fn_clamp(50 + (p_previous_pct - p_current_pct) * 5, 0, 100));

    RETURN ROUND(v_efficiency * 0.8 + v_trend * 0.2, 1);
END$$


-- 5. Attendance credit: PRESENT / LATE = 1, HALF_DAY = 0.5, others = 0
CREATE FUNCTION fn_attendance_credit(p_status VARCHAR(20))
RETURNS DECIMAL(3,1)
DETERMINISTIC
NO SQL
BEGIN
    RETURN CASE UPPER(IFNULL(p_status, ''))
        WHEN 'PRESENT' THEN 1
        WHEN 'LATE' THEN 1
        WHEN 'HALF_DAY' THEN 0.5
        ELSE 0
    END;
END$$


-- 6. Keyword sentiment of a comment in the range -1 .. 1 (NULL when no keyword found)
--    Uses the SentimentKeyword lexicon. A negation word ("not", "never" ...) within
--    the three previous words flips the polarity: "not good" is negative.
CREATE FUNCTION fn_text_sentiment(p_text TEXT)
RETURNS DECIMAL(5,2)
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_text TEXT;
    DECLARE v_word VARCHAR(100);
    DECLARE v_polarity INT;
    DECLARE v_score INT DEFAULT 0;
    DECLARE v_hits INT DEFAULT 0;
    DECLARE v_neg_distance INT DEFAULT 99;

    IF p_text IS NULL OR TRIM(p_text) = '' THEN
        RETURN NULL;
    END IF;

    -- lower case, remove apostrophes ("isn't" -> "isnt"), turn other symbols into spaces
    SET v_text = LOWER(REPLACE(p_text, '''', ''));
    SET v_text = TRIM(REGEXP_REPLACE(v_text, '[^a-z]+', ' '));

    WHILE v_text <> '' DO
        SET v_word = SUBSTRING_INDEX(v_text, ' ', 1);
        SET v_text = TRIM(SUBSTRING(v_text, CHAR_LENGTH(v_word) + 1));
        SET v_polarity = NULL;

        SELECT polarity INTO v_polarity
        FROM SentimentKeyword
        WHERE keyword = v_word;

        IF v_polarity = 0 THEN
            SET v_neg_distance = 0;
        ELSEIF v_polarity IS NOT NULL THEN
            SET v_score = v_score + IF(v_neg_distance <= 3, -v_polarity, v_polarity);
            SET v_hits = v_hits + 1;
        END IF;

        SET v_neg_distance = v_neg_distance + 1;
    END WHILE;

    IF v_hits = 0 THEN
        RETURN NULL;
    END IF;

    RETURN ROUND(v_score / v_hits, 2);
END$$


-- 7. Combined sentiment of a review: 60% star rating + 40% comment text
CREATE FUNCTION fn_feedback_sentiment(p_rating INT, p_text TEXT)
RETURNS DECIMAL(5,2)
NOT DETERMINISTIC
READS SQL DATA
BEGIN
    DECLARE v_rating_score DECIMAL(5,2);
    DECLARE v_text_score DECIMAL(5,2);

    SET v_rating_score = (p_rating - 3) / 2;
    SET v_text_score = fn_text_sentiment(p_text);

    IF v_text_score IS NULL THEN
        RETURN ROUND(v_rating_score, 2);
    END IF;

    RETURN ROUND(v_rating_score * 0.6 + v_text_score * 0.4, 2);
END$$


-- 8. Sentiment label from a combined score
CREATE FUNCTION fn_sentiment_label(p_score DECIMAL(5,2))
RETURNS VARCHAR(10)
DETERMINISTIC
NO SQL
BEGIN
    RETURN CASE
        WHEN p_score >= 0.25 THEN 'Positive'
        WHEN p_score <= -0.15 THEN 'Negative'
        ELSE 'Neutral'
    END;
END$$


-- 9. Supplier Reliability Score (0 - 100)
--    50% fulfilment, 30% price stability, 20% timeliness.
--    Suppliers with fewer than 5 purchases are pulled towards a neutral 60.
CREATE FUNCTION fn_supplier_score(
    p_total INT,
    p_received INT,
    p_cancelled INT,
    p_overdue INT,
    p_price_variation DECIMAL(7,2)
)
RETURNS DECIMAL(5,1)
DETERMINISTIC
NO SQL
BEGIN
    DECLARE v_fulfilment DECIMAL(7,2);
    DECLARE v_stability DECIMAL(7,2);
    DECLARE v_timeliness DECIMAL(7,2);
    DECLARE v_confidence DECIMAL(5,2);
    DECLARE v_raw DECIMAL(7,2);

    IF p_total IS NULL OR p_total = 0 THEN
        RETURN NULL;
    END IF;

    SET v_fulfilment = IF(p_received + p_cancelled > 0,
                          p_received / (p_received + p_cancelled) * 100, 50);
    SET v_stability = IF(p_price_variation IS NULL, 75,
                         fn_clamp(100 - p_price_variation * 4, 0, 100));
    SET v_timeliness = fn_clamp(100 - p_overdue / p_total * 100, 0, 100);
    SET v_confidence = LEAST(1, p_total / 5);
    SET v_raw = v_fulfilment * 0.5 + v_stability * 0.3 + v_timeliness * 0.2;

    RETURN ROUND(v_raw * v_confidence + 60 * (1 - v_confidence), 1);
END$$


-- 10. Forecast confidence from sample size and coefficient of variation
CREATE FUNCTION fn_forecast_confidence(p_samples INT, p_cv DECIMAL(9,4))
RETURNS VARCHAR(10)
DETERMINISTIC
NO SQL
BEGIN
    RETURN CASE
        WHEN p_samples >= 6 AND p_cv < 0.25 THEN 'High'
        WHEN p_samples >= 3 AND p_cv < 0.5 THEN 'Medium'
        ELSE 'Low'
    END;
END$$

DELIMITER ;

-- QUICK CHECKS
SELECT fn_pct(25, 200) AS pct_12_5,
       fn_grade(91) AS grade_a,
       fn_waste_score(10, 12) AS waste_score,
       fn_text_sentiment('The food was not good and very cold') AS text_sentiment,
       fn_sentiment_label(fn_feedback_sentiment(5, 'Delicious and hot')) AS label;
