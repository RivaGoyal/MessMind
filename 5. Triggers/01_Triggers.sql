USE MessMind;

DROP TRIGGER IF EXISTS trg_check_ingredient_stock;
DROP TRIGGER IF EXISTS trg_deduct_ingredient_stock;
DROP TRIGGER IF EXISTS trg_update_stock_after_purchase;

DELIMITER $$

-- 1. Check ingredient availability before placing an order item
CREATE TRIGGER trg_check_ingredient_stock
BEFORE INSERT ON OrderItem
FOR EACH ROW
BEGIN
    DECLARE v_insufficient INT DEFAULT 0;

    SELECT COUNT(*)
    INTO v_insufficient
    FROM MenuItemIngredient mii
    JOIN Ingredient i
        ON mii.ingredient_id = i.ingredient_id
    WHERE mii.item_id = NEW.item_id
      AND i.stock_quantity <
          (mii.quantity_required * NEW.quantity);

    IF v_insufficient > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Insufficient ingredient stock!';
    END IF;
END$$

-- 2. Deduct ingredient stock after an order item is inserted
CREATE TRIGGER trg_deduct_ingredient_stock
AFTER INSERT ON OrderItem
FOR EACH ROW
BEGIN
    UPDATE Ingredient i
    JOIN MenuItemIngredient mii
        ON i.ingredient_id = mii.ingredient_id
    SET i.stock_quantity =
        i.stock_quantity - (mii.quantity_required * NEW.quantity)
    WHERE mii.item_id = NEW.item_id;
END$$

-- 3. Increase ingredient stock when a purchase is received
CREATE TRIGGER trg_update_stock_after_purchase
AFTER UPDATE ON Purchase
FOR EACH ROW
BEGIN
    IF NEW.purchase_status = 'RECEIVED'
       AND OLD.purchase_status <> 'RECEIVED' THEN

        UPDATE Ingredient i
        JOIN (
            SELECT
                pi.ingredient_id,
                SUM(pi.quantity) AS received_quantity
            FROM PurchaseItem pi
            WHERE pi.purchase_id = NEW.purchase_id
            GROUP BY pi.ingredient_id
        ) p
        ON i.ingredient_id = p.ingredient_id

        SET i.stock_quantity =
            i.stock_quantity + p.received_quantity;

    END IF;
END$$

DELIMITER ;

-- CHECK CREATED TRIGGERS
SHOW TRIGGERS;
