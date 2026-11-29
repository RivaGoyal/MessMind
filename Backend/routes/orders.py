"""
MessMind - Customer orders.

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
# CUSTOMER ORDERS
# ==========================================


@app.route("/orders")
def orders():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch all outlets
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        # Get selected outlet
        selected_outlet_id = request.args.get("outlet_id", type=int)

        selected_outlet = next(
            (outlet for outlet in outlets
             if outlet["outlet_id"] == selected_outlet_id),
            None
        )

        orders = []
        customers = []
        sessions = []
        menu_items = []
        q = search_term()
        status_filter = (request.args.get("status") or "").upper()
        if status_filter not in ("PLACED", "PREPARING", "COMPLETED", "CANCELLED"):
            status_filter = ""
        pagination = paginate(0, 1)
        order_stats = {"revenue": 0}

        if selected_outlet:

            # Search and status filters (server-side, paginated)
            conditions = ["co.outlet_id = %s"]
            params = [selected_outlet_id]
            if q:
                conditions.append("(CAST(co.order_id AS CHAR) = %s OR c.customer_name LIKE %s "
                                  "OR co.order_type LIKE %s OR co.order_status LIKE %s)")
                params += [q.lstrip("#"), f"%{q}%", f"%{q}%", f"%{q}%"]
            if status_filter:
                conditions.append("co.order_status = %s")
                params.append(status_filter)
            where = " AND ".join(conditions)

            cursor.execute(f"""
                SELECT COUNT(*) AS total, COALESCE(SUM(co.total_amount), 0) AS revenue
                FROM CustomerOrder co
                LEFT JOIN Customer c ON co.customer_id = c.customer_id
                WHERE {where}
            """, tuple(params))
            stats = cursor.fetchone()
            order_stats = {"revenue": stats["revenue"]}
            pagination = paginate(stats["total"], request.args.get("page", 1, type=int))

            # Fetch orders for selected outlet
            cursor.execute(f"""
                SELECT
                    co.order_id,
                    co.outlet_id,
                    o.outlet_name,
                    co.customer_id,
                    c.customer_name,
                    co.session_id,
                    ms.service_date,
                    co.order_datetime,
                    co.order_type,
                    co.order_status,
                    co.total_amount,
                    (
                        SELECT COALESCE(SUM(oi.quantity), 0)
                        FROM OrderItem oi
                        WHERE oi.order_id = co.order_id
                    ) AS total_items,
                    ps.payment_status,
                    ps.payment_method,
                    EXISTS (SELECT 1 FROM Notification n
                            WHERE n.source_key = CONCAT('APPORDER:', co.order_id)) AS from_app
                FROM CustomerOrder co
                INNER JOIN Outlet o
                    ON co.outlet_id = o.outlet_id
                LEFT JOIN vw_order_payment_status ps
                    ON ps.order_id = co.order_id
                LEFT JOIN Customer c
                    ON co.customer_id = c.customer_id
                LEFT JOIN MealSession ms
                    ON co.session_id = ms.session_id
                WHERE {where}
                ORDER BY co.order_id DESC
                LIMIT %s OFFSET %s
            """, tuple(params) + (pagination["size"], pagination["offset"]))

            orders = cursor.fetchall()

            # Fetch customers belonging to selected outlet
            cursor.execute("""
                SELECT customer_id, customer_name, outlet_id
                FROM Customer
                WHERE outlet_id = %s
                ORDER BY customer_name
            """, (selected_outlet_id,))

            customers = cursor.fetchall()

            # Fetch meal sessions belonging to selected outlet
            cursor.execute("""
                SELECT session_id, service_date, outlet_id
                FROM MealSession
                WHERE outlet_id = %s
                ORDER BY service_date DESC
            """, (selected_outlet_id,))

            sessions = cursor.fetchall()

            # Fetch available menu items from ALL outlets
            cursor.execute("""
                SELECT item_id, item_name, selling_price, outlet_id
                FROM MenuItem
                WHERE is_available = 1
                ORDER BY item_name
            """)

            menu_items = cursor.fetchall()

        return render_template(
            "orders.html",
            orders=orders,
            outlets=outlets,
            customers=customers,
            sessions=sessions,
            menu_items=menu_items,
            selected_outlet=selected_outlet,
            selected_outlet_id=selected_outlet_id,
            pagination=pagination,
            order_stats=order_stats,
            q=q,
            status_filter=status_filter
        )

    except Exception as error:
        print("Orders Page Error:", error)
        return safe_error("Error loading customer orders", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()




# ==========================================
# ADD CUSTOMER ORDER
# ==========================================



@app.route("/orders/add", methods=["POST"])
def add_order():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get form data
        outlet_id = request.form.get("outlet_id", "").strip()

        customer_id = request.form.get("customer_id") or None
        session_id = request.form.get("session_id") or None

        order_type = request.form.get("order_type", "").strip()
        order_status = request.form.get("order_status", "").strip()

        item_ids = request.form.getlist("item_id[]")
        quantities = request.form.getlist("quantity[]")
        unit_prices = request.form.getlist("unit_price[]")

        # Validate required fields
        if not outlet_id:
            return "Please select an outlet.", 400

        if not order_type or not order_status:
            return "Order type and order status are required.", 400

        outlet_id = int(outlet_id)

        customer_id = int(customer_id) if customer_id else None
        session_id = int(session_id) if session_id else None

        if not item_ids or not (
            len(item_ids) == len(quantities) == len(unit_prices)
        ):
            return "Please add at least one valid order item.", 400

        # Validate selected outlet
        cursor.execute("""
            SELECT outlet_id
            FROM Outlet
            WHERE outlet_id = %s
        """, (outlet_id,))

        if not cursor.fetchone():
            return "Selected outlet does not exist.", 400

        # Validate customer belongs to selected outlet
        if customer_id:
            cursor.execute("""
                SELECT customer_id
                FROM Customer
                WHERE customer_id = %s
                  AND outlet_id = %s
            """, (customer_id, outlet_id))

            if not cursor.fetchone():
                return "Selected customer does not belong to this outlet.", 400

        # Validate meal session belongs to selected outlet
        if session_id:
            cursor.execute("""
                SELECT session_id
                FROM MealSession
                WHERE session_id = %s
                  AND outlet_id = %s
            """, (session_id, outlet_id))

            if not cursor.fetchone():
                return "Selected meal session does not belong to this outlet.", 400

        # The validation queries above opened an implicit read transaction.
        # Close it first, otherwise start_transaction() raises
        # "Transaction already in progress" (bug in the original version).
        if connection.in_transaction:
            connection.commit()

        connection.start_transaction()

        total_amount = 0
        order_items = []

        # Validate menu items from ANY outlet and calculate total
        for item_id, quantity, unit_price in zip(
            item_ids, quantities, unit_prices
        ):

            if not item_id or not quantity or not unit_price:
                raise ValueError("Please complete all order item fields.")

            item_id = int(item_id)
            quantity = int(quantity)
            unit_price = float(unit_price)

            if quantity <= 0:
                raise ValueError("Quantity must be greater than zero.")

            if unit_price < 0:
                raise ValueError("Unit price cannot be negative.")

            # Check item exists and is available, regardless of outlet
            cursor.execute("""
                SELECT item_id
                FROM MenuItem
                WHERE item_id = %s
                  AND is_available = 1
            """, (item_id,))

            if not cursor.fetchone():
                raise ValueError(
                    "An item does not exist or is currently unavailable."
                )

            total_amount += quantity * unit_price

            order_items.append(
                (item_id, quantity, unit_price)
            )

        total_amount = round(total_amount, 2)

        # Insert main order under selected outlet
        cursor.execute("""
            INSERT INTO CustomerOrder
            (
                outlet_id,
                customer_id,
                session_id,
                order_type,
                order_status,
                total_amount
            )
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            outlet_id,
            customer_id,
            session_id,
            order_type,
            order_status,
            total_amount
        ))

        order_id = cursor.lastrowid

        # Insert order items
        for item_id, quantity, unit_price in order_items:

            cursor.execute("""
                INSERT INTO OrderItem
                (order_id, item_id, quantity, unit_price)
                VALUES (%s, %s, %s, %s)
            """, (
                order_id,
                item_id,
                quantity,
                unit_price
            ))

        connection.commit()

        print("Order created successfully:", order_id)

        return redirect(
            url_for("orders", outlet_id=outlet_id)
        )

    except Exception as error:

        if connection:
            connection.rollback()

        print("Add Order Error:", error)

        return safe_error("Error creating order", error)

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# VIEW CUSTOMER ORDER
# ==========================================

@app.route("/orders/view/<int:order_id>")
def view_order(order_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch main order details
        cursor.execute("""
            SELECT
                co.*,
                o.outlet_name,
                c.customer_name
            FROM CustomerOrder co
            JOIN Outlet o
                ON co.outlet_id = o.outlet_id
            LEFT JOIN Customer c
                ON co.customer_id = c.customer_id
            WHERE co.order_id = %s
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            return "Customer order not found.", 404

        # Fetch individual order items
        cursor.execute("""
            SELECT
                oi.item_id,
                mi.item_name,
                oi.quantity,
                oi.unit_price,
                (oi.quantity * oi.unit_price) AS subtotal
            FROM OrderItem oi
            JOIN MenuItem mi
                ON oi.item_id = mi.item_id
            WHERE oi.order_id = %s
        """, (order_id,))

        items = cursor.fetchall()

        return render_template(
            "view_order.html",
            order=order,
            items=items
        )

    except Exception as error:
        return safe_error("Error viewing customer order", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT CUSTOMER ORDER
# ==========================================

@app.route("/orders/edit/<int:order_id>", methods=["GET", "POST"])
def edit_order(order_id):

    from decimal import Decimal

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch existing order
        cursor.execute("""
            SELECT *
            FROM CustomerOrder
            WHERE order_id = %s
        """, (order_id,))

        order = cursor.fetchone()

        if not order:
            return "Customer order not found.", 404

        if request.method == "POST":

            outlet_id = int(request.form["outlet_id"])

            customer_id = request.form.get("customer_id") or None
            session_id = request.form.get("session_id") or None

            customer_id = int(customer_id) if customer_id else None
            session_id = int(session_id) if session_id else None

            order_type = request.form["order_type"]
            order_status = request.form["order_status"]

            item_ids = request.form.getlist("item_id[]")
            quantities = request.form.getlist("quantity[]")
            unit_prices = request.form.getlist("unit_price[]")

            if not item_ids or not (
                len(item_ids) == len(quantities) == len(unit_prices)
            ):
                return "Please add at least one valid order item.", 400

            order_items = []
            total_amount = Decimal("0.00")
            seen_items = set()

            # Validate customer
            if customer_id:
                cursor.execute("""
                    SELECT customer_id
                    FROM Customer
                    WHERE customer_id = %s AND outlet_id = %s
                """, (customer_id, outlet_id))

                if not cursor.fetchone():
                    return "Selected customer does not belong to this outlet.", 400

            # Validate meal session
            if session_id:
                cursor.execute("""
                    SELECT session_id
                    FROM MealSession
                    WHERE session_id = %s AND outlet_id = %s
                """, (session_id, outlet_id))

                if not cursor.fetchone():
                    return "Selected meal session does not belong to this outlet.", 400

            # Validate order items
            for item_id, quantity, unit_price in zip(
                item_ids, quantities, unit_prices
            ):

                item_id = int(item_id)
                quantity = int(quantity)
                unit_price = Decimal(unit_price)

                if item_id in seen_items:
                    raise ValueError("The same menu item cannot be added twice.")

                seen_items.add(item_id)

                if quantity <= 0 or unit_price < 0:
                    raise ValueError("Quantity and price must be valid.")

                cursor.execute("""
                    SELECT item_id
                    FROM MenuItem
                    WHERE item_id = %s
                    AND outlet_id = %s
                    AND is_available = 1
                """, (item_id, outlet_id))

                if not cursor.fetchone():
                    raise ValueError("An item is unavailable or belongs to another outlet.")

                total_amount += quantity * unit_price

                order_items.append((item_id, quantity, unit_price))



            # Restore stock consumed by old order items
            cursor.execute("""
                UPDATE Ingredient i
                JOIN MenuItemIngredient mii
                    ON i.ingredient_id = mii.ingredient_id
                JOIN OrderItem oi
                    ON mii.item_id = oi.item_id
                SET i.stock_quantity =
                    i.stock_quantity + (mii.quantity_required * oi.quantity)
                WHERE oi.order_id = %s
            """, (order_id,))

            # Remove old order items
            cursor.execute("""
                DELETE FROM OrderItem
                WHERE order_id = %s
            """, (order_id,))

            # Update main order
            cursor.execute("""
                UPDATE CustomerOrder
                SET outlet_id = %s,
                    customer_id = %s,
                    session_id = %s,
                    order_type = %s,
                    order_status = %s,
                    total_amount = %s
                WHERE order_id = %s
            """, (
                outlet_id,
                customer_id,
                session_id,
                order_type,
                order_status,
                total_amount,
                order_id
            ))

            # Insert updated order items
            for item_id, quantity, unit_price in order_items:

                cursor.execute("""
                    INSERT INTO OrderItem
                    (order_id, item_id, quantity, unit_price)
                    VALUES (%s, %s, %s, %s)
                """, (
                    order_id,
                    item_id,
                    quantity,
                    unit_price
                ))

            connection.commit()

            return redirect(url_for("view_order", order_id=order_id))

        # Fetch existing order items
        cursor.execute("""
            SELECT
                oi.item_id,
                mi.item_name,
                oi.quantity,
                oi.unit_price
            FROM OrderItem oi
            JOIN MenuItem mi
                ON oi.item_id = mi.item_id
            WHERE oi.order_id = %s
        """, (order_id,))

        items = cursor.fetchall()

        # Fetch dropdown data
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)
        outlets = cursor.fetchall()

        cursor.execute("""
            SELECT customer_id, customer_name, outlet_id
            FROM Customer
            ORDER BY customer_name
        """)
        customers = cursor.fetchall()

        cursor.execute("""
            SELECT session_id, service_date, outlet_id
            FROM MealSession
            ORDER BY service_date DESC
        """)
        sessions = cursor.fetchall()

        cursor.execute("""
            SELECT item_id, item_name, selling_price, outlet_id
            FROM MenuItem
            WHERE is_available = 1
            ORDER BY item_name
        """)
        menu_items = cursor.fetchall()

        return render_template(
            "edit_order.html",
            order=order,
            items=items,
            outlets=outlets,
            customers=customers,
            sessions=sessions,
            menu_items=menu_items
        )

    except Exception as error:

        if connection:
            connection.rollback()

        return safe_error("Error editing customer order", error)

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# DELETE CUSTOMER ORDER
# ==========================================

@app.route("/orders/delete/<int:order_id>", methods=["POST"])
def delete_order(order_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()


        # Check whether feedback is linked to this order
        cursor.execute("""
            SELECT COUNT(*)
            FROM Feedback
            WHERE order_id = %s
        """, (order_id,))

        linked_feedback = cursor.fetchone()[0]

        if linked_feedback:
            connection.rollback()
            return "Cannot delete this order because feedback is linked to it.", 400

        # Restore ingredient stock consumed by this order
        cursor.execute("""
            UPDATE Ingredient i
            JOIN MenuItemIngredient mii
                ON i.ingredient_id = mii.ingredient_id
            JOIN OrderItem oi
                ON mii.item_id = oi.item_id
            SET i.stock_quantity =
                i.stock_quantity + (mii.quantity_required * oi.quantity)
            WHERE oi.order_id = %s
        """, (order_id,))

        # Delete individual order items
        cursor.execute("""
            DELETE FROM OrderItem
            WHERE order_id = %s
        """, (order_id,))

        # Delete main customer order
        cursor.execute("""
            DELETE FROM CustomerOrder
            WHERE order_id = %s
        """, (order_id,))

        connection.commit()

        return redirect(url_for("orders"))

    except Exception as error:

        if connection:
            connection.rollback()

        return safe_error("Error deleting customer order", error)

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
