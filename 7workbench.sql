SELECT ingredient_name, stock_quantity
FROM Ingredient
WHERE outlet_id = 4
AND ingredient_name IN ('Coffee Powder', 'Milk');