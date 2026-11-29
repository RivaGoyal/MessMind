"""
MessMind - Dashboard, analytics dashboard, management report and Waste-to-Money calculator.

Routes are registered on the shared Flask app from core.py, so every
endpoint keeps its original name (url_for works exactly as before).
"""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from flask import redirect, render_template, request, url_for

from core import (app, safe_error, validate_email, validate_phone,
                  validate_text, validation_response)
from db import get_db_connection

# ==========================================
# DASHBOARD
# ==========================================

@app.route("/")
def home():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # EXISTING DASHBOARD STATISTICS
        cursor.execute("SELECT COUNT(*) AS total FROM Organization")
        total_organizations = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM Customer")
        total_customers = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM CustomerOrder")
        total_orders = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM MenuItem")
        total_menu_items = cursor.fetchone()["total"]

        stats = {
            "organizations": total_organizations,
            "customers": total_customers,
            "orders": total_orders,
            "menu_items": total_menu_items
        }

        # TODAY'S BUSINESS PERFORMANCE
        cursor.execute("""
            SELECT
                COUNT(*) AS today_orders,
                COALESCE(SUM(total_amount), 0) AS today_revenue
            FROM CustomerOrder
            WHERE DATE(order_datetime) = CURDATE()
            AND COALESCE(order_status, '') <> 'CANCELLED'
        """)

        performance = cursor.fetchone()

        # LAST 30 DAYS BUSINESS PERFORMANCE
        cursor.execute("""
            WITH RECURSIVE dates AS (
                SELECT CURDATE() - INTERVAL 29 DAY AS order_date

                UNION ALL

                SELECT order_date + INTERVAL 1 DAY
                FROM dates
                WHERE order_date < CURDATE()
            )
            SELECT
                dates.order_date,
                COUNT(o.order_id) AS total_orders,
                COALESCE(SUM(o.total_amount), 0) AS total_revenue
            FROM dates
            LEFT JOIN CustomerOrder o
                ON DATE(o.order_datetime) = dates.order_date
                AND COALESCE(o.order_status, '') <> 'CANCELLED'
            GROUP BY dates.order_date
            ORDER BY dates.order_date
        """)

        weekly_performance = cursor.fetchall()

        # LOW STOCK INGREDIENTS
        cursor.execute("""
            SELECT
                ingredient_name,
                stock_quantity,
                reorder_level,
                unit
            FROM Ingredient
            WHERE stock_quantity <= reorder_level
            ORDER BY stock_quantity ASC
            LIMIT 5
        """)

        low_stock_items = cursor.fetchall()

        # TOP SELLING FOOD ITEMS
        cursor.execute("""
            SELECT
                mi.item_name,
                COALESCE(SUM(oi.quantity), 0) AS total_sold
            FROM OrderItem oi
            INNER JOIN MenuItem mi
                ON oi.item_id = mi.item_id
            INNER JOIN CustomerOrder co
                ON oi.order_id = co.order_id
            WHERE COALESCE(co.order_status, '') <> 'CANCELLED'
            GROUP BY mi.item_id, mi.item_name
            ORDER BY total_sold DESC
            LIMIT 5
        """)

        top_items = cursor.fetchall()

        # FOOD WASTE INTELLIGENCE
        cursor.execute("""
            SELECT
                COALESCE(SUM(prepared_quantity), 0) AS total_prepared,
                COALESCE(SUM(wasted_quantity), 0) AS total_wasted
            FROM FoodWaste
        """)

        waste_data = cursor.fetchone()

        # IDENTIFY FOOD ITEMS WITH THE HIGHEST WASTE
        cursor.execute("""
            SELECT
                mi.item_name,
                SUM(fw.prepared_quantity) AS total_prepared,
                SUM(fw.wasted_quantity) AS total_wasted,
                ROUND(
                    SUM(fw.wasted_quantity) /
                    NULLIF(SUM(fw.prepared_quantity), 0) * 100,
                    2
                ) AS waste_percentage
            FROM FoodWaste fw
            INNER JOIN MenuItem mi
                ON fw.item_id = mi.item_id
            GROUP BY mi.item_id, mi.item_name
            HAVING SUM(fw.prepared_quantity) > 0
            ORDER BY total_wasted DESC
            LIMIT 5
        """)

        waste_hotspots = cursor.fetchall()

        total_prepared = float(waste_data["total_prepared"])
        total_wasted = float(waste_data["total_wasted"])

        waste_percentage = (
            (total_wasted / total_prepared) * 100
            if total_prepared > 0 else 0
        )

        # EMPLOYEE ATTENDANCE TODAY
        cursor.execute("""
            SELECT
                COUNT(*) AS total_marked,
                COALESCE(SUM(
                    CASE WHEN attendance_status = 'PRESENT'
                    THEN 1 ELSE 0 END
                ), 0) AS present_count,
                COALESCE(SUM(
                    CASE WHEN attendance_status = 'ABSENT'
                    THEN 1 ELSE 0 END
                ), 0) AS absent_count
            FROM StaffAttendance
            WHERE attendance_date = CURDATE()
        """)

        employee_stats = cursor.fetchone()

        # AUTOMATIC ACTIONABLE ALERTS
        alerts = []

        if low_stock_items:
            alerts.append(
                f"{len(low_stock_items)} ingredient(s) need stock attention."
            )

        if waste_percentage >= 20:
            alerts.append(
                "Food waste is above 20%. Review meal preparation quantities."
            )

        if employee_stats["absent_count"] > 0:
            alerts.append(
                f'{employee_stats["absent_count"]} employee(s) marked absent today.'
            )

        if not alerts:
            alerts.append(
                "No major operational alerts. Keep monitoring your operations."
            )

        return render_template(
            "index.html",
            stats=stats,
            performance=performance,
            weekly_performance=weekly_performance,
            low_stock_items=low_stock_items,
            top_items=top_items,
            total_prepared=total_prepared,
            total_wasted=total_wasted,
            waste_percentage=round(waste_percentage, 2),
            waste_hotspots=waste_hotspots,
            employee_stats=employee_stats,
            alerts=alerts
        )

    except Exception as error:
        print("Dashboard Error:", error)
        return "Unable to load dashboard data. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# ANALYTICS & REPORTS
# ==========================================

@app.route("/analytics")
def analytics():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 1. Last 30 Days Performance
        cursor.execute("""
            WITH RECURSIVE dates AS (
                SELECT CURDATE() - INTERVAL 29 DAY AS order_date
                UNION ALL
                SELECT order_date + INTERVAL 1 DAY
                FROM dates
                WHERE order_date < CURDATE()
            )
            SELECT
                dates.order_date,
                COUNT(o.order_id) AS total_orders,
                COALESCE(SUM(o.total_amount), 0) AS total_revenue
            FROM dates
            LEFT JOIN CustomerOrder o
                ON DATE(o.order_datetime) = dates.order_date
                AND COALESCE(o.order_status, '') <> 'CANCELLED'
            GROUP BY dates.order_date
            ORDER BY dates.order_date
        """)

        weekly_performance = cursor.fetchall()

        # 2. Top-Selling Items
        cursor.execute("""
            SELECT
                mi.item_name,
                SUM(oi.quantity) AS total_quantity
            FROM OrderItem oi
            JOIN MenuItem mi
                ON oi.item_id = mi.item_id
            JOIN CustomerOrder co
                ON oi.order_id = co.order_id
            WHERE COALESCE(co.order_status, '') <> 'CANCELLED'
            GROUP BY mi.item_id, mi.item_name
            ORDER BY total_quantity DESC
            LIMIT 5
        """)

        top_selling_items = cursor.fetchall()
        
        # 3. Order Status Breakdown
        cursor.execute("""
            SELECT
                COALESCE(NULLIF(order_status, ''), 'UNKNOWN') AS order_status,
                COUNT(*) AS total_orders
            FROM CustomerOrder
            GROUP BY COALESCE(NULLIF(order_status, ''), 'UNKNOWN')
            ORDER BY total_orders DESC
        """)

        order_status_data = cursor.fetchall()
        
        
        # 4. Revenue by Meal Session
        cursor.execute("""
            SELECT
                mt.meal_name,
                COUNT(co.order_id) AS total_orders,
                COALESCE(SUM(co.total_amount), 0) AS total_revenue
            FROM MealType mt
            LEFT JOIN MealSession ms
                ON mt.meal_type_id = ms.meal_type_id
            LEFT JOIN CustomerOrder co
                ON ms.session_id = co.session_id
                AND COALESCE(co.order_status, '') <> 'CANCELLED'
            GROUP BY mt.meal_name
            ORDER BY total_revenue DESC
        """)

        meal_session_revenue = cursor.fetchall()

        return render_template(
            "analytics.html",
            weekly_performance=weekly_performance,
            top_selling_items=top_selling_items,
            order_status_data=order_status_data,
            meal_session_revenue=meal_session_revenue
        )

    except Exception as error:
        print("Analytics Error:", error)
        return "Unable to load analytics. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/reports")
def reports():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 1. Business Overview
        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM Organization) AS total_organizations,
                (SELECT COUNT(*) FROM Outlet) AS total_outlets,
                (SELECT COUNT(*) FROM Customer) AS total_customers,
                (SELECT COUNT(*) FROM Staff) AS total_staff
        """)
        business_overview = cursor.fetchone()

        # 2. Sales Summary: Last 30 Days
        cursor.execute("""
            SELECT
                COUNT(*) AS total_orders,
                COALESCE(SUM(total_amount), 0) AS total_revenue,
                COALESCE(AVG(total_amount), 0) AS average_order_value
            FROM CustomerOrder
            WHERE order_datetime >= CURDATE() - INTERVAL 29 DAY
            AND order_datetime < CURDATE() + INTERVAL 1 DAY
            AND COALESCE(order_status, '') <> 'CANCELLED'
        """)
        sales_summary = cursor.fetchone()

        # 3. Top-Selling Items
        cursor.execute("""
            SELECT
                mi.item_name,
                SUM(oi.quantity) AS total_quantity
            FROM OrderItem oi
            JOIN MenuItem mi ON oi.item_id = mi.item_id
            JOIN CustomerOrder co ON oi.order_id = co.order_id
            WHERE COALESCE(co.order_status, '') <> 'CANCELLED'
            AND co.order_datetime >= CURDATE() - INTERVAL 29 DAY
            AND co.order_datetime < CURDATE() + INTERVAL 1 DAY
            GROUP BY mi.item_id, mi.item_name
            ORDER BY total_quantity DESC
            LIMIT 5
        """)
        top_items = cursor.fetchall()

        # 4. Meal Performance
        cursor.execute("""
            SELECT
                mt.meal_name,
                COUNT(co.order_id) AS total_orders,
                COALESCE(SUM(co.total_amount), 0) AS total_revenue
            FROM MealType mt
            LEFT JOIN MealSession ms
                ON mt.meal_type_id = ms.meal_type_id
            LEFT JOIN CustomerOrder co
                ON ms.session_id = co.session_id
                AND COALESCE(co.order_status, '') <> 'CANCELLED'
                AND co.order_datetime >= CURDATE() - INTERVAL 29 DAY
                AND co.order_datetime < CURDATE() + INTERVAL 1 DAY
            GROUP BY mt.meal_name
            ORDER BY total_revenue DESC
        """)
        meal_performance = cursor.fetchall()

        # 5. Order Status Summary
        cursor.execute("""
            SELECT
                COALESCE(NULLIF(order_status, ''), 'UNKNOWN') AS order_status,
                COUNT(*) AS total_orders
            FROM CustomerOrder
            WHERE order_datetime >= CURDATE() - INTERVAL 29 DAY
            AND order_datetime < CURDATE() + INTERVAL 1 DAY
            GROUP BY COALESCE(NULLIF(order_status, ''), 'UNKNOWN')
            ORDER BY total_orders DESC
        """)
        order_status_summary = cursor.fetchall()

        return render_template(
            "reports.html",
            business_overview=business_overview,
            sales_summary=sales_summary,
            top_items=top_items,
            meal_performance=meal_performance,
            order_status_summary=order_status_summary
        )

    except Exception as error:
        print("Reports Error:", error)
        return "Unable to generate management report. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/waste-calculator")
def waste_calculator():

    connection = None
    cursor = None

    try:
        # 1. Date filters: future dates are not allowed
        today = date.today()

        start_date = request.args.get(
            "start_date",
            (today - timedelta(days=29)).isoformat()
        )

        end_date = request.args.get(
            "end_date",
            today.isoformat()
        )

        try:
            start_date_obj = date.fromisoformat(start_date)
            end_date_obj = date.fromisoformat(end_date)

            # Prevent future dates
            if start_date_obj > today:
                start_date_obj = today

            if end_date_obj > today:
                end_date_obj = today

            # Ensure start date is not after end date
            if start_date_obj > end_date_obj:
                start_date_obj = end_date_obj

            start_date = start_date_obj.isoformat()
            end_date = end_date_obj.isoformat()

        except ValueError:
            start_date_obj = today - timedelta(days=29)
            end_date_obj = today

            start_date = start_date_obj.isoformat()
            end_date = end_date_obj.isoformat()

        # 2. Get selected outlet ID
        outlet_id = request.args.get("outlet_id", "").strip()

        if not outlet_id.isdigit():
            outlet_id = ""

        # 3. Database connection
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # 4. Fetch outlet names for dropdown
        cursor.execute("""
            SELECT
                outlet_id,
                outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        # Validate selected outlet against actual outlets
        valid_outlet_ids = {
            str(outlet["outlet_id"]) for outlet in outlets
        }

        if outlet_id not in valid_outlet_ids:
            outlet_id = ""

        # 5. Build outlet filter safely
        outlet_condition = ""
        query_params = [start_date, end_date]

        if outlet_id:
            outlet_condition = " AND ms.outlet_id = %s "
            query_params.append(int(outlet_id))

        # 6. Get waste quantities and latest received purchase prices
        cursor.execute(f"""
            WITH RankedPrices AS (
                SELECT
                    p.outlet_id,
                    pi.ingredient_id,
                    pi.unit_price,
                    p.purchase_date,
                    ROW_NUMBER() OVER (
                        PARTITION BY p.outlet_id, pi.ingredient_id
                        ORDER BY p.purchase_date DESC, p.purchase_id DESC
                    ) AS price_rank
                FROM PurchaseItem pi
                JOIN Purchase p
                    ON pi.purchase_id = p.purchase_id
                WHERE UPPER(TRIM(p.purchase_status)) = 'RECEIVED'
            )

            SELECT
                fw.waste_id,
                fw.recorded_at,
                fw.item_id,
                fw.wasted_quantity,
                fw.unit AS waste_unit,

                ms.outlet_id,

                mi.item_name,

                i.ingredient_id,
                i.ingredient_name,
                i.unit AS ingredient_unit,

                mii.quantity_required,

                rp.unit_price

            FROM FoodWaste fw

            JOIN MealSession ms
                ON fw.session_id = ms.session_id

            LEFT JOIN MenuItem mi
                ON fw.item_id = mi.item_id
                AND mi.outlet_id = ms.outlet_id

            LEFT JOIN MenuItemIngredient mii
                ON mi.item_id = mii.item_id

            LEFT JOIN Ingredient i
                ON mii.ingredient_id = i.ingredient_id
                AND i.outlet_id = ms.outlet_id

            LEFT JOIN RankedPrices rp
                ON rp.ingredient_id = i.ingredient_id
                AND rp.outlet_id = ms.outlet_id
                AND rp.price_rank = 1

            WHERE fw.recorded_at >= %s
                AND fw.recorded_at < DATE_ADD(%s, INTERVAL 1 DAY)
                {outlet_condition}

            ORDER BY fw.recorded_at DESC, mi.item_name
        """, tuple(query_params))

        waste_records = cursor.fetchall()

        # 7. Prepare calculations
        waste_entries = {}
        item_waste = defaultdict(dict)
        item_cost = defaultdict(Decimal)

        ingredient_data = defaultdict(
            lambda: {
                "quantity": Decimal("0"),
                "cost": Decimal("0")
            }
        )

        unpriced_ingredients = set()
        unmapped_waste = set()

        total_estimated_loss = Decimal("0")

        for row in waste_records:

            waste_id = row["waste_id"]

            wasted_quantity = Decimal(
                str(row["wasted_quantity"] or 0)
            )

            waste_entries[waste_id] = {
                "item_name": row["item_name"] or "Unmapped item",
                "wasted_quantity": wasted_quantity,
                "unit": row["waste_unit"] or "N/A"
            }

            # No matching menu item or recipe
            if not row["item_name"] or not row["ingredient_id"]:
                unmapped_waste.add(waste_id)
                continue

            item_name = row["item_name"]
            waste_unit = row["waste_unit"] or "N/A"

            # Store each waste entry only once per menu item
            item_waste[(item_name, waste_unit)][waste_id] = wasted_quantity

            # Calculate ingredient quantity wasted
            quantity_required = Decimal(
                str(row["quantity_required"] or 0)
            )

            ingredient_wasted = wasted_quantity * quantity_required

            ingredient_name = row["ingredient_name"]
            ingredient_unit = row["ingredient_unit"] or "N/A"

            ingredient_key = (ingredient_name, ingredient_unit)

            ingredient_data[ingredient_key]["quantity"] += ingredient_wasted

            # Missing purchase price
            if row["unit_price"] is None:

                unpriced_ingredients.add(
                    (waste_id, row["ingredient_id"])
                )

                continue

            # Calculate estimated financial loss
            unit_price = Decimal(str(row["unit_price"]))

            estimated_cost = ingredient_wasted * unit_price

            total_estimated_loss += estimated_cost
            item_cost[(item_name, waste_unit)] += estimated_cost

            ingredient_data[ingredient_key]["cost"] += estimated_cost

        # 8. Menu item breakdown
        item_breakdown = []

        for key, quantities in item_waste.items():

            item_name, unit = key

            item_breakdown.append({
                "item_name": item_name,
                "wasted_quantity": sum(quantities.values()),
                "unit": unit,
                "estimated_cost": item_cost[key]
            })

        item_breakdown.sort(
            key=lambda item: item["estimated_cost"],
            reverse=True
        )

        # 9. Ingredient breakdown
        ingredient_breakdown = []

        for key, values in ingredient_data.items():

            ingredient_name, unit = key

            ingredient_breakdown.append({
                "ingredient_name": ingredient_name,
                "wasted_quantity": values["quantity"],
                "unit": unit,
                "estimated_cost": values["cost"]
            })

        ingredient_breakdown.sort(
            key=lambda item: item["estimated_cost"],
            reverse=True
        )

        # 10. Summary values
        total_waste_entries = len(waste_entries)
        unmapped_waste_count = len(unmapped_waste)
        unpriced_ingredient_count = len(unpriced_ingredients)

        # 11. Chart data
        chart_labels = [
            item["item_name"]
            for item in item_breakdown
        ]

        chart_values = [
            float(item["estimated_cost"])
            for item in item_breakdown
        ]

        return render_template(
            "waste_calculator.html",

            total_estimated_loss=total_estimated_loss,
            total_waste_entries=total_waste_entries,

            unmapped_waste_count=unmapped_waste_count,
            unpriced_ingredient_count=unpriced_ingredient_count,

            item_breakdown=item_breakdown,
            ingredient_breakdown=ingredient_breakdown,

            chart_labels=chart_labels,
            chart_values=chart_values,

            start_date=start_date,
            end_date=end_date,
            today=today.isoformat(),

            outlets=outlets,
            selected_outlet=outlet_id
        )

    except Exception as error:
        print("Waste Calculator Error:", error)
        return "Unable to load Waste-to-Money Calculator. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
