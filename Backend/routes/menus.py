"""
MessMind - Outlet meal types, menus, menu items and meal sessions.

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

# Keep the old URL safe for any previously opened bookmark.

@app.route("/meal-types")
def meal_types():
    return redirect(url_for("outlets"))


# ==========================================
# OUTLET-WISE MEAL TYPE MANAGEMENT
# ==========================================

@app.route("/outlets/<int:outlet_id>/meal-types")
def outlet_meal_types(outlet_id):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT outlet_id, outlet_name, city
            FROM Outlet
            WHERE outlet_id = %s
        """, (outlet_id,))
        outlet = cursor.fetchone()

        if not outlet:
            return "Outlet not found.", 404

        cursor.execute("""
            SELECT meal_type_id, outlet_id, meal_name, description
            FROM MealType
            WHERE outlet_id = %s
            ORDER BY meal_name
        """, (outlet_id,))
        meal_types = cursor.fetchall()

        cursor.execute("""
            SELECT meal_type_id, COUNT(*) AS session_count
            FROM MealSession
            WHERE outlet_id = %s
            GROUP BY meal_type_id
        """, (outlet_id,))
        session_counts = {
            row["meal_type_id"]: row["session_count"]
            for row in cursor.fetchall()
        }

        for meal in meal_types:
            meal["session_count"] = session_counts.get(
                meal["meal_type_id"], 0
            )

        return render_template(
            "outlet_meal_types.html",
            outlet=outlet,
            meal_types=meal_types
        )

    except Exception as error:
        print("Outlet Meal Types Page Error:", error)
        return "Unable to load meal types. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/outlets/<int:outlet_id>/meal-types/add", methods=["POST"])
def add_outlet_meal_type(outlet_id):

    meal_name = request.form.get("meal_name", "").strip()
    description = request.form.get("description", "").strip() or None

    error = validate_text(meal_name, "Meal type name", 50)
    if error:
        return validation_response(error)

    if description and len(description) > 255:
        return validation_response(
            "Description must not exceed 255 characters."
        )

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT outlet_id FROM Outlet WHERE outlet_id = %s",
            (outlet_id,)
        )

        if not cursor.fetchone():
            return "Outlet not found.", 404

        cursor.execute("""
            SELECT COUNT(*)
            FROM MealType
            WHERE outlet_id = %s
            AND LOWER(meal_name) = LOWER(%s)
        """, (outlet_id, meal_name))

        if cursor.fetchone()[0] > 0:
            return validation_response(
                "This meal type already exists for the selected outlet."
            )

        cursor.execute("""
            INSERT INTO MealType
            (outlet_id, meal_name, description)
            VALUES (%s, %s, %s)
        """, (outlet_id, meal_name, description))

        connection.commit()

        return redirect(
            url_for("outlet_meal_types", outlet_id=outlet_id)
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Add Outlet Meal Type Error:", error)
        return "Unable to add meal type. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route(
    "/outlets/<int:outlet_id>/meal-types/edit/<int:meal_type_id>",
    methods=["POST"]
)
def edit_outlet_meal_type(outlet_id, meal_type_id):

    meal_name = request.form.get("meal_name", "").strip()
    description = request.form.get("description", "").strip() or None

    error = validate_text(meal_name, "Meal type name", 50)
    if error:
        return validation_response(error)

    if description and len(description) > 255:
        return validation_response(
            "Description must not exceed 255 characters."
        )

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT meal_type_id
            FROM MealType
            WHERE meal_type_id = %s AND outlet_id = %s
        """, (meal_type_id, outlet_id))

        if not cursor.fetchone():
            return "Meal type not found for this outlet.", 404

        cursor.execute("""
            SELECT COUNT(*)
            FROM MealType
            WHERE outlet_id = %s
            AND LOWER(meal_name) = LOWER(%s)
            AND meal_type_id <> %s
        """, (outlet_id, meal_name, meal_type_id))

        if cursor.fetchone()[0] > 0:
            return validation_response(
                "Another meal type with this name already exists for this outlet."
            )

        cursor.execute("""
            UPDATE MealType
            SET meal_name = %s, description = %s
            WHERE meal_type_id = %s AND outlet_id = %s
        """, (meal_name, description, meal_type_id, outlet_id))

        connection.commit()

        return redirect(
            url_for("outlet_meal_types", outlet_id=outlet_id)
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Edit Outlet Meal Type Error:", error)
        return "Unable to update meal type. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route(
    "/outlets/<int:outlet_id>/meal-types/delete/<int:meal_type_id>",
    methods=["POST"]
)
def delete_outlet_meal_type(outlet_id, meal_type_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT meal_type_id
            FROM MealType
            WHERE meal_type_id = %s AND outlet_id = %s
        """, (meal_type_id, outlet_id))

        if not cursor.fetchone():
            return "Meal type not found for this outlet.", 404

        cursor.execute("""
            SELECT COUNT(*)
            FROM MealSession
            WHERE meal_type_id = %s
        """, (meal_type_id,))

        if cursor.fetchone()[0] > 0:
            return validation_response(
                "This meal type cannot be deleted because it is linked to existing meal sessions."
            )

        cursor.execute("""
            DELETE FROM MealType
            WHERE meal_type_id = %s AND outlet_id = %s
        """, (meal_type_id, outlet_id))

        connection.commit()

        return redirect(
            url_for("outlet_meal_types", outlet_id=outlet_id)
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Outlet Meal Type Error:", error)
        return "Unable to delete meal type. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ==========================================
# MENU MANAGEMENT
# ==========================================

@app.route("/menus")
def menus():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                m.menu_id,
                m.menu_name,
                m.valid_from,
                m.valid_to,
                m.menu_status,
                o.outlet_name,
                o.city
            FROM Menu m
            INNER JOIN Outlet o
                ON m.outlet_id = o.outlet_id
            ORDER BY m.menu_id DESC
        """)

        menus = cursor.fetchall()

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "menus.html",
            menus=menus,
            outlets=outlets
        )

    except Exception as error:
        print("Menus Page Error:", error)
        return "Unable to load menus. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ADD MENU

@app.route("/menus/add", methods=["POST"])
def add_menu():

    connection = None
    cursor = None

    try:
        menu_name = request.form.get("menu_name")
        outlet_id = request.form.get("outlet_id")
        valid_from = request.form.get("valid_from")
        valid_to = request.form.get("valid_to")
        menu_status = request.form.get("menu_status")

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO Menu
            (outlet_id, menu_name, valid_from, valid_to, menu_status)
            VALUES (%s, %s, %s, %s, %s)
        """, (outlet_id, menu_name, valid_from, valid_to, menu_status))

        connection.commit()
        return redirect(url_for("menus"))

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error adding menu", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# EDIT MENU

@app.route("/menus/edit/<int:menu_id>", methods=["GET", "POST"])
def edit_menu(menu_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            menu_name = request.form.get("menu_name")
            outlet_id = request.form.get("outlet_id")
            valid_from = request.form.get("valid_from")
            valid_to = request.form.get("valid_to")
            menu_status = request.form.get("menu_status")

            cursor.execute("""
                UPDATE Menu
                SET menu_name = %s,
                    outlet_id = %s,
                    valid_from = %s,
                    valid_to = %s,
                    menu_status = %s
                WHERE menu_id = %s
            """, (
                menu_name, outlet_id, valid_from,
                valid_to, menu_status, menu_id
            ))

            connection.commit()
            return redirect(url_for("menus"))

        cursor.execute("""
            SELECT * FROM Menu
            WHERE menu_id = %s
        """, (menu_id,))

        menu = cursor.fetchone()

        if not menu:
            return "Menu not found.", 404

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "edit_menu.html",
            menu=menu,
            outlets=outlets
        )

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error editing menu", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# DELETE MENU

@app.route("/menus/delete/<int:menu_id>", methods=["POST"])
def delete_menu(menu_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*) FROM MealSession
            WHERE menu_id = %s
        """, (menu_id,))

        linked_sessions = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*) FROM MenuDetails
            WHERE menu_id = %s
        """, (menu_id,))

        linked_details = cursor.fetchone()[0]

        if linked_sessions > 0 or linked_details > 0:
            return "Cannot delete this menu because it is linked to existing records.", 400

        cursor.execute("""
            DELETE FROM Menu
            WHERE menu_id = %s
        """, (menu_id,))

        connection.commit()
        return redirect(url_for("menus"))

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error deleting menu", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# MENU ITEM MANAGEMENT
# ==========================================

@app.route("/menu-items")
def menu_items():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                mi.item_id,
                mi.item_name,
                mi.category,
                mi.description,
                mi.selling_price,
                mi.is_available,
                o.outlet_name,
                o.city
            FROM MenuItem mi
            INNER JOIN Outlet o
                ON mi.outlet_id = o.outlet_id
            ORDER BY mi.item_id DESC
        """)

        items = cursor.fetchall()

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "menu_items.html",
            items=items,
            outlets=outlets
        )

    except Exception as error:
        print("Menu Items Page Error:", error)
        return "Unable to load menu items. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ADD MENU ITEM

def validate_menu_item_form(item_name, outlet_id, category, description, selling_price):
    """Server-side checks for the menu item forms (added: the original relied on MySQL only)."""
    error = validate_text(item_name, "Item name", 150)
    if error:
        return error
    if not (outlet_id or "").strip().isdigit():
        return "Please select a valid outlet."
    error = validate_text(category, "Category", 80, required=False) or \
        validate_text(description, "Description", 255, required=False)
    if error:
        return error
    try:
        price = Decimal(str(selling_price).strip())
    except Exception:
        return "Enter a valid selling price."
    if price < 0 or price > Decimal("99999999.99"):
        return "Selling price must be zero or more."
    return None


@app.route("/menu-items/add", methods=["POST"])
def add_menu_item():

    connection = None
    cursor = None

    try:
        item_name = request.form.get("item_name")
        outlet_id = request.form.get("outlet_id")
        category = request.form.get("category")
        description = request.form.get("description")
        selling_price = request.form.get("selling_price")
        is_available = request.form.get("is_available")

        error_message = validate_menu_item_form(item_name, outlet_id, category, description, selling_price)
        if error_message:
            return validation_response(error_message)

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO MenuItem
            (outlet_id, item_name, category, description,
             selling_price, is_available)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            outlet_id, item_name, category, description,
            selling_price, is_available
        ))

        connection.commit()
        return redirect(url_for("menu_items"))

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error adding menu item", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# EDIT MENU ITEM

@app.route("/menu-items/edit/<int:item_id>", methods=["GET", "POST"])
def edit_menu_item(item_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            item_name = request.form.get("item_name")
            outlet_id = request.form.get("outlet_id")
            category = request.form.get("category")
            description = request.form.get("description")
            selling_price = request.form.get("selling_price")
            is_available = request.form.get("is_available")

            error_message = validate_menu_item_form(item_name, outlet_id, category, description, selling_price)
            if error_message:
                return validation_response(error_message)

            cursor.execute("""
                UPDATE MenuItem
                SET item_name = %s,
                    outlet_id = %s,
                    category = %s,
                    description = %s,
                    selling_price = %s,
                    is_available = %s
                WHERE item_id = %s
            """, (
                item_name, outlet_id, category, description,
                selling_price, is_available, item_id
            ))

            connection.commit()
            return redirect(url_for("menu_items"))

        cursor.execute("""
            SELECT * FROM MenuItem
            WHERE item_id = %s
        """, (item_id,))

        item = cursor.fetchone()

        if not item:
            return "Menu item not found.", 404

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "edit_menu_item.html",
            item=item,
            outlets=outlets
        )

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error editing menu item", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# DELETE MENU ITEM

@app.route("/menu-items/delete/<int:item_id>", methods=["POST"])
def delete_menu_item(item_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM OrderItem
            WHERE item_id = %s
        """, (item_id,))

        linked_orders = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM MenuDetails
            WHERE item_id = %s
        """, (item_id,))

        linked_menus = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM FoodWaste
            WHERE item_id = %s
        """, (item_id,))

        linked_waste = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM Feedback
            WHERE item_id = %s
        """, (item_id,))

        linked_feedback = cursor.fetchone()[0]
        cursor.execute("""
            SELECT COUNT(*)
            FROM MenuItemIngredient
            WHERE item_id = %s
        """, (item_id,))

        linked_ingredients = cursor.fetchone()[0]

        if linked_orders or linked_menus or linked_waste or linked_feedback or linked_ingredients:
            return "Cannot delete this item because it is linked to existing records.", 400

        cursor.execute("""
            DELETE FROM MenuItem
            WHERE item_id = %s
        """, (item_id,))

        connection.commit()
        return redirect(url_for("menu_items"))
    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error deleting menu item", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ==========================================
# MEAL SESSIONS
# ==========================================

# VIEW MEAL SESSIONS

@app.route("/meal-sessions")
def meal_sessions():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                ms.session_id,
                ms.outlet_id,
                ms.meal_type_id,
                ms.menu_id,
                ms.service_date,
                ms.start_time,
                ms.end_time,
                ms.session_status,
                o.outlet_name,
                o.city,
                mt.meal_name,
                m.menu_name
            FROM MealSession ms
            INNER JOIN Outlet o
                ON ms.outlet_id = o.outlet_id
            INNER JOIN MealType mt
                ON ms.meal_type_id = mt.meal_type_id
            LEFT JOIN Menu m
                ON ms.menu_id = m.menu_id
            ORDER BY ms.service_date DESC, ms.session_id DESC
        """)

        sessions = cursor.fetchall()

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        cursor.execute("""
            SELECT meal_type_id, meal_name, outlet_id
            FROM MealType
            ORDER BY meal_name
        """)

        meal_types = cursor.fetchall()

        cursor.execute("""
            SELECT menu_id, menu_name, outlet_id
            FROM Menu
            ORDER BY menu_name
        """)

        menus = cursor.fetchall()

        return render_template(
            "meal_sessions.html",
            sessions=sessions,
            outlets=outlets,
            meal_types=meal_types,
            menus=menus
        )

    except Exception as error:
        print("Meal Sessions Page Error:", error)
        return safe_error("Unable to load meal sessions", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ADD MEAL SESSION

VALID_SESSION_STATUSES = {"SCHEDULED", "ONGOING", "COMPLETED", "CANCELLED"}


def validate_meal_session_form(cursor, outlet_id, meal_type_id, menu_id, service_date,
                               start_time, end_time, session_status):
    """Server-side checks for the meal session forms (added: the original relied on MySQL only)."""
    if not (outlet_id or "").strip().isdigit():
        return "Please select a valid outlet."
    if not (meal_type_id or "").strip().isdigit():
        return "Please select a valid meal type."
    try:
        date.fromisoformat(service_date or "")
    except ValueError:
        return "Enter a valid service date."
    time_pattern = r"(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?"
    for value, label in ((start_time, "start time"), (end_time, "end time")):
        if value and not re.fullmatch(time_pattern, value):
            return f"Enter a valid {label}."
    if start_time and end_time and end_time <= start_time:
        return "End time must be later than start time."
    if session_status and session_status not in VALID_SESSION_STATUSES:
        return "Select a valid session status."

    cursor.execute("SELECT 1 FROM MealType WHERE meal_type_id = %s AND outlet_id = %s",
                   (int(meal_type_id), int(outlet_id)))
    if not cursor.fetchone():
        return "The selected meal type does not belong to this outlet."
    if menu_id:
        if not str(menu_id).isdigit():
            return "Select a valid menu."
        cursor.execute("SELECT 1 FROM Menu WHERE menu_id = %s AND outlet_id = %s", (int(menu_id), int(outlet_id)))
        if not cursor.fetchone():
            return "The selected menu does not belong to this outlet."
    return None


@app.route("/meal-sessions/add", methods=["POST"])
def add_meal_session():

    connection = None
    cursor = None

    try:
        outlet_id = request.form.get("outlet_id")
        meal_type_id = request.form.get("meal_type_id")
        menu_id = request.form.get("menu_id") or None
        service_date = request.form.get("service_date")
        start_time = request.form.get("start_time") or None
        end_time = request.form.get("end_time") or None
        session_status = request.form.get("session_status") or "SCHEDULED"

        connection = get_db_connection()
        cursor = connection.cursor()

        error_message = validate_meal_session_form(cursor, outlet_id, meal_type_id, menu_id, service_date,
                                                   start_time, end_time, session_status)
        if error_message:
            return validation_response(error_message)

        cursor.execute("""
            INSERT INTO MealSession
            (
                outlet_id,
                meal_type_id,
                menu_id,
                service_date,
                start_time,
                end_time,
                session_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            outlet_id,
            meal_type_id,
            menu_id,
            service_date,
            start_time,
            end_time,
            session_status
        ))

        connection.commit()

        return redirect(url_for("meal_sessions"))

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error adding meal session", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# EDIT MEAL SESSION

@app.route("/meal-sessions/edit/<int:session_id>", methods=["GET", "POST"])
def edit_meal_session(session_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            outlet_id = request.form.get("outlet_id")
            meal_type_id = request.form.get("meal_type_id")
            menu_id = request.form.get("menu_id") or None
            service_date = request.form.get("service_date")
            start_time = request.form.get("start_time") or None
            end_time = request.form.get("end_time") or None
            session_status = request.form.get("session_status")

            error_message = validate_meal_session_form(cursor, outlet_id, meal_type_id, menu_id, service_date,
                                                       start_time, end_time, session_status)
            if error_message:
                return validation_response(error_message)

            cursor.execute("""
                UPDATE MealSession
                SET outlet_id = %s,
                    meal_type_id = %s,
                    menu_id = %s,
                    service_date = %s,
                    start_time = %s,
                    end_time = %s,
                    session_status = %s
                WHERE session_id = %s
            """, (
                outlet_id,
                meal_type_id,
                menu_id,
                service_date,
                start_time,
                end_time,
                session_status,
                session_id
            ))

            connection.commit()
            return redirect(url_for("meal_sessions"))

        cursor.execute("""
            SELECT *
            FROM MealSession
            WHERE session_id = %s
        """, (session_id,))

        session = cursor.fetchone()

        if not session:
            return "Meal session not found.", 404

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        cursor.execute("""
            SELECT meal_type_id, meal_name, outlet_id
            FROM MealType
            ORDER BY meal_name
        """)

        meal_types = cursor.fetchall()

        cursor.execute("""
            SELECT menu_id, menu_name, outlet_id
            FROM Menu
            ORDER BY menu_name
        """)

        menus = cursor.fetchall()

        return render_template(
            "edit_meal_session.html",
            session=session,
            outlets=outlets,
            meal_types=meal_types,
            menus=menus
        )

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error editing meal session", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# DELETE MEAL SESSION

@app.route("/meal-sessions/delete/<int:session_id>", methods=["POST"])
def delete_meal_session(session_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM CustomerOrder
            WHERE session_id = %s
        """, (session_id,))

        linked_orders = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM Feedback
            WHERE session_id = %s
        """, (session_id,))

        linked_feedback = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM FoodWaste
            WHERE session_id = %s
        """, (session_id,))

        linked_waste = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(*)
            FROM MealAttendance
            WHERE session_id = %s
        """, (session_id,))

        linked_attendance = cursor.fetchone()[0]

        if linked_orders or linked_feedback or linked_waste or linked_attendance:
            return "Cannot delete this meal session because it is linked to existing records.", 400

        cursor.execute("""
            DELETE FROM MealSession
            WHERE session_id = %s
        """, (session_id,))

        connection.commit()
        return redirect(url_for("meal_sessions"))

    except Exception as error:
        if connection:
            connection.rollback()
        return safe_error("Error deleting meal session", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
