"""
MessMind - Smart inventory, suppliers, feedback, food waste intelligence and Smart Menu Advisor.

Routes are registered on the shared Flask app from core.py, so every
endpoint keeps its original name (url_for works exactly as before).
"""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from flask import redirect, render_template, request, url_for

from core import (app, paginate, safe_error, search_term, validate_email, validate_phone,
                  validate_text, validation_response)
from db import get_db_connection

# ==========================================
# INVENTORY INTELLIGENCE
# ==========================================

@app.route("/inventory")
def inventory():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                i.ingredient_id,
                i.ingredient_name,
                i.unit,
                i.stock_quantity,
                i.reorder_level,
                o.outlet_name,
                CASE
                    WHEN i.stock_quantity <= i.reorder_level
                    THEN 'LOW STOCK'
                    ELSE 'HEALTHY'
                END AS stock_status
            FROM Ingredient i
            INNER JOIN Outlet o
                ON i.outlet_id = o.outlet_id
            ORDER BY
                CASE
                    WHEN i.stock_quantity <= i.reorder_level
                    THEN 0 ELSE 1
                END,
                i.ingredient_name
        """)

        ingredients = cursor.fetchall()

        total_ingredients = len(ingredients)

        low_stock_count = sum(
            1 for item in ingredients
            if float(item["stock_quantity"]) <= float(item["reorder_level"])
        )

        inventory_stats = {
            "total": total_ingredients,
            "low_stock": low_stock_count,
            "healthy": total_ingredients - low_stock_count
        }

        return render_template(
            "inventory.html",
            ingredients=ingredients,
            inventory_stats=inventory_stats
        )

    except Exception as error:
        print("Inventory Page Error:", error)
        return "Unable to load inventory. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

@app.route("/suppliers")
def suppliers():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT s.*, o.outlet_name
            FROM Supplier s
            JOIN Outlet o ON s.outlet_id = o.outlet_id
            ORDER BY s.supplier_id DESC
        """)

        supplier_list = cursor.fetchall()

        cursor.execute("SELECT outlet_id, outlet_name FROM Outlet")
        outlets = cursor.fetchall()

        return render_template(
            "suppliers.html",
            suppliers=supplier_list,
            outlets=outlets
        )

    except Exception as e:
        print("Supplier Error:", e)
        return safe_error("Error loading suppliers", e)

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route("/suppliers/add", methods=["POST"])
def add_supplier():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        supplier_name = request.form.get("supplier_name")
        outlet_id = request.form.get("outlet_id")
        contact_person = request.form.get("contact_person")
        phone = request.form.get("phone")
        email = request.form.get("email")
        address = request.form.get("address")

        cursor.execute("""
            INSERT INTO Supplier
            (outlet_id, supplier_name, contact_person, phone, email, address)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (outlet_id, supplier_name, contact_person,
            phone, email, address))

        connection.commit()
        return redirect(url_for("suppliers"))

    except Exception as e:
        if connection:
            connection.rollback()
        return safe_error("Error adding supplier", e)

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()   

@app.route("/suppliers/edit/<int:supplier_id>", methods=["GET", "POST"])
def edit_supplier(supplier_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            supplier_name = request.form.get("supplier_name")
            outlet_id = request.form.get("outlet_id")
            contact_person = request.form.get("contact_person")
            phone = request.form.get("phone")
            email = request.form.get("email")
            address = request.form.get("address")

            cursor.execute("""
                UPDATE Supplier
                SET supplier_name = %s,
                    outlet_id = %s,
                    contact_person = %s,
                    phone = %s,
                    email = %s,
                    address = %s
                WHERE supplier_id = %s
            """, (supplier_name, outlet_id, contact_person,
                phone, email, address, supplier_id))

            connection.commit()
            return redirect(url_for("suppliers"))

        cursor.execute(
            "SELECT * FROM Supplier WHERE supplier_id = %s",
            (supplier_id,)
        )
        supplier = cursor.fetchone()

        if not supplier:
            return "Supplier not found", 404

        cursor.execute("SELECT outlet_id, outlet_name FROM Outlet")
        outlets = cursor.fetchall()

        return render_template(
            "edit_supplier.html",
            supplier=supplier,
            outlets=outlets
        )

    except Exception as e:
        if connection:
            connection.rollback()
        return safe_error("Error editing supplier", e)

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
            
@app.route("/suppliers/delete/<int:supplier_id>", methods=["POST"])
def delete_supplier(supplier_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM Purchase
            WHERE supplier_id = %s
        """, (supplier_id,))

        purchase_count = cursor.fetchone()[0]

        if purchase_count > 0:
            return "Cannot delete supplier because purchase records are linked to it."

        cursor.execute(
            "DELETE FROM Supplier WHERE supplier_id = %s",
            (supplier_id,)
        )

        connection.commit()
        return redirect(url_for("suppliers"))

    except Exception as e:
        if connection:
            connection.rollback()
        return safe_error("Error deleting supplier", e)

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route("/feedback")
def feedback():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Overall feedback summary
        cursor.execute("""
            SELECT
                COUNT(*) AS total_feedback,
                ROUND(AVG(rating), 1) AS average_rating,
                SUM(CASE WHEN rating = 5 THEN 1 ELSE 0 END) AS five_star,
                SUM(CASE WHEN rating = 4 THEN 1 ELSE 0 END) AS four_star,
                SUM(CASE WHEN rating = 3 THEN 1 ELSE 0 END) AS three_star,
                SUM(CASE WHEN rating = 2 THEN 1 ELSE 0 END) AS two_star,
                SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END) AS one_star
            FROM Feedback
        """)

        summary = cursor.fetchone()

        # Recent feedback details (server-side search, rating filter and pagination)
        q = search_term()
        rating_filter = request.args.get("rating", type=int)
        if rating_filter not in (1, 2, 3, 4, 5):
            rating_filter = None

        conditions, params = [], []
        if q:
            conditions.append("(c.customer_name LIKE %s OR m.item_name LIKE %s OR f.comments LIKE %s)")
            params += [f"%{q}%", f"%{q}%", f"%{q}%"]
        if rating_filter:
            conditions.append("f.rating = %s")
            params.append(rating_filter)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        cursor.execute(f"""
            SELECT COUNT(*) AS total
            FROM Feedback f
            JOIN Customer c ON f.customer_id = c.customer_id
            LEFT JOIN MenuItem m ON f.item_id = m.item_id
            {where}
        """, tuple(params))
        pagination = paginate(cursor.fetchone()["total"], request.args.get("page", 1, type=int))

        cursor.execute(f"""
            SELECT
                f.feedback_id,
                c.customer_name,
                m.item_name,
                ms.service_date,
                f.order_id,
                f.rating,
                f.comments,
                f.feedback_date
            FROM Feedback f
            JOIN Customer c
                ON f.customer_id = c.customer_id
            LEFT JOIN MenuItem m
                ON f.item_id = m.item_id
            LEFT JOIN MealSession ms
                ON f.session_id = ms.session_id
            {where}
            ORDER BY f.feedback_date DESC, f.feedback_id DESC
            LIMIT %s OFFSET %s
        """, tuple(params) + (pagination["size"], pagination["offset"]))

        feedback_list = cursor.fetchall()

        return render_template(
            "feedback.html",
            summary=summary,
            feedback_list=feedback_list,
            pagination=pagination,
            q=q,
            rating_filter=rating_filter
        )

    except Exception as e:
        print("Feedback Error:", e)
        return safe_error("Error loading feedback", e)

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
            
# ==========================================
# FOOD WASTE INTELLIGENCE
# ==========================================

@app.route("/food-waste")
def food_waste():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # OVERALL WASTE SUMMARY
        cursor.execute("""
            SELECT
                COALESCE(SUM(prepared_quantity), 0) AS prepared,
                COALESCE(SUM(consumed_quantity), 0) AS consumed,
                COALESCE(SUM(wasted_quantity), 0) AS wasted
            FROM FoodWaste
        """)

        summary = cursor.fetchone()

        prepared = float(summary["prepared"])
        consumed = float(summary["consumed"])
        wasted = float(summary["wasted"])

        waste_percentage = (
            round((wasted / prepared) * 100, 2)
            if prepared > 0 else 0
        )

        # ITEM-WISE WASTE ANALYSIS
        cursor.execute("""
            SELECT
                mi.item_name,
                fw.unit,
                SUM(fw.prepared_quantity) AS prepared,
                SUM(fw.consumed_quantity) AS consumed,
                SUM(fw.wasted_quantity) AS wasted,
                ROUND(
                    SUM(fw.wasted_quantity) /
                    NULLIF(SUM(fw.prepared_quantity), 0) * 100,
                    2
                ) AS waste_percentage
            FROM FoodWaste fw
            INNER JOIN MenuItem mi
                ON fw.item_id = mi.item_id
            GROUP BY mi.item_id, mi.item_name, fw.unit
            ORDER BY wasted DESC
        """)

        waste_analysis = cursor.fetchall()

        # RECENT WASTE RECORDS
        cursor.execute("""
            SELECT
                fw.waste_id,
                mi.item_name,
                o.outlet_name,
                ms.service_date,
                fw.prepared_quantity,
                fw.consumed_quantity,
                fw.wasted_quantity,
                fw.unit,
                fw.recorded_at
            FROM FoodWaste fw
            LEFT JOIN MenuItem mi
                ON fw.item_id = mi.item_id
            LEFT JOIN MealSession ms
                ON fw.session_id = ms.session_id
            LEFT JOIN Outlet o
                ON ms.outlet_id = o.outlet_id
            ORDER BY fw.recorded_at DESC
            LIMIT 50
        """)

        waste_records = cursor.fetchall()

        # AUTOMATIC WASTE RECOMMENDATIONS
        recommendations = []

        for item in waste_analysis:
            percentage = float(item["waste_percentage"] or 0)

            if percentage >= 20:
                recommendations.append(
                    f'{item["item_name"]}: {percentage}% waste. '
                    "Consider reducing preparation quantity."
                )

        if not recommendations:
            recommendations.append(
                "No high-waste food items identified. "
                "Continue monitoring preparation and consumption."
            )

        return render_template(
            "food_waste.html",
            summary=summary,
            prepared=prepared,
            consumed=consumed,
            wasted=wasted,
            waste_percentage=waste_percentage,
            waste_analysis=waste_analysis,
            waste_records=waste_records,
            recommendations=recommendations
        )

    except Exception as error:
        print("Food Waste Page Error:", error)
        return "Unable to load food waste data. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# MESSMIND SMART MENU ADVISOR
# ==========================================

@app.route("/menu-advisor")
def menu_advisor():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                mi.item_id,
                mi.item_name,
                mi.selling_price,

                COALESCE(s.total_sold, 0) AS total_sold,

                COALESCE(w.total_prepared, 0) AS total_prepared,
                COALESCE(w.total_wasted, 0) AS total_wasted,
                COALESCE(w.waste_records, 0) AS waste_records,

                AVG(NULLIF(COALESCE(s.total_sold, 0), 0)) OVER ()
                    AS average_sales

            FROM MenuItem mi

            LEFT JOIN (
                SELECT
                    oi.item_id,
                    SUM(oi.quantity) AS total_sold
                FROM OrderItem oi
                INNER JOIN CustomerOrder co
                    ON oi.order_id = co.order_id
                WHERE UPPER(COALESCE(co.order_status, ''))
                    <> 'CANCELLED'
                GROUP BY oi.item_id
            ) s ON mi.item_id = s.item_id

            LEFT JOIN (
                SELECT
                    item_id,
                    SUM(prepared_quantity) AS total_prepared,
                    SUM(wasted_quantity) AS total_wasted,
                    COUNT(*) AS waste_records
                FROM FoodWaste
                GROUP BY item_id
            ) w ON mi.item_id = w.item_id

            ORDER BY total_sold DESC
        """)

        menu_items = cursor.fetchall()

        # GENERATE SMART RECOMMENDATIONS
        high_sales_count = 0
        high_waste_count = 0
        missing_waste_count = 0

        for item in menu_items:

            sold = float(item["total_sold"] or 0)
            average = float(item["average_sales"] or 0)
            waste_records = int(item["waste_records"] or 0)

            prepared = float(item["total_prepared"] or 0)
            wasted = float(item["total_wasted"] or 0)

            waste_percentage = (
                (wasted / prepared) * 100
                if prepared > 0 else 0
            )

            item["waste_percentage"] = round(
                waste_percentage, 2
            )

            high_sales = average > 0 and sold >= average

            if high_sales:
                high_sales_count += 1

            if waste_records == 0:

                missing_waste_count += 1

                item["recommendation"] = "COLLECT DATA"
                item["action"] = (
                    "Sales information is available, but food waste "
                    "records are missing. Record waste before changing "
                    "preparation quantities."
                )
                item["badge_color"] = "secondary"

            elif waste_percentage >= 20:

                high_waste_count += 1

                if high_sales:
                    item["recommendation"] = "OPTIMIZE PREPARATION"
                    item["action"] = (
                        "Popular item with high waste. Adjust preparation "
                        "quantities and portion sizes."
                    )
                else:
                    item["recommendation"] = "REVIEW MENU ITEM"
                    item["action"] = (
                        "Low sales and high waste. Consider reducing "
                        "preparation or reviewing this item's menu position."
                    )

                item["badge_color"] = "danger"

            elif high_sales:

                item["recommendation"] = "KEEP & PROMOTE"
                item["action"] = (
                    "Strong sales with controlled waste. Retain this item "
                    "and consider promoting it."
                )
                item["badge_color"] = "success"

            else:

                item["recommendation"] = "PROMOTE & MONITOR"
                item["action"] = (
                    "Sales are below the menu average and waste is "
                    "controlled. Try promotions and monitor demand."
                )
                item["badge_color"] = "warning"

        advisor_stats = {
            "total": len(menu_items),
            "high_sales": high_sales_count,
            "high_waste": high_waste_count,
            "missing_data": missing_waste_count
        }

        return render_template(
            "menu_advisor.html",
            menu_items=menu_items,
            advisor_stats=advisor_stats
        )

    except Exception as error:
        print("Menu Advisor Error:", error)
        return "Unable to load menu advisor. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
