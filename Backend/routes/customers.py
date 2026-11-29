"""
MessMind - Customer management.

Routes are registered on the shared Flask app from core.py, so every
endpoint keeps its original name (url_for works exactly as before).
"""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from flask import redirect, render_template, request, url_for

from core import (app, paginate, public_error_message, safe_error, search_term, validate_email, validate_phone,
                  validate_text, validation_response)
from db import get_db_connection

# ==========================================
# CUSTOMER MANAGEMENT
# ==========================================

@app.route("/customers")
def customers():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT outlet_id, outlet_name, city
            FROM Outlet
            ORDER BY outlet_name
        """)
        outlets = cursor.fetchall()

        selected_outlet_id = request.args.get("outlet_id", type=int)

        selected_outlet = next(
            (o for o in outlets if o["outlet_id"] == selected_outlet_id),
            None
        )

        customers = []
        q = search_term()
        pagination = paginate(0, 1)

        if selected_outlet:
            conditions = ["c.outlet_id = %s"]
            params = [selected_outlet_id]
            if q:
                conditions.append("(c.customer_name LIKE %s OR c.email LIKE %s OR c.phone LIKE %s "
                                  "OR c.customer_type LIKE %s OR CAST(c.customer_id AS CHAR) = %s)")
                params += [f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%", q]
            where = " AND ".join(conditions)

            cursor.execute(f"SELECT COUNT(*) AS total FROM Customer c WHERE {where}", tuple(params))
            pagination = paginate(cursor.fetchone()["total"], request.args.get("page", 1, type=int))

            cursor.execute(f"""
                SELECT
                    c.customer_id,
                    c.customer_name,
                    c.customer_type,
                    c.email,
                    c.phone,
                    c.created_at,
                    o.outlet_name,
                    o.city
                FROM Customer c
                INNER JOIN Outlet o
                    ON c.outlet_id = o.outlet_id
                WHERE {where}
                ORDER BY c.customer_id DESC
                LIMIT %s OFFSET %s
            """, tuple(params) + (pagination["size"], pagination["offset"]))

            customers = cursor.fetchall()

        return render_template(
            "customers.html",
            customers=customers,
            outlets=outlets,
            selected_outlet=selected_outlet,
            selected_outlet_id=selected_outlet_id,
            pagination=pagination,
            q=q
        )

    except Exception as error:
        print("Customers Page Error:", error)
        return "Unable to load customers. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ==========================================
# ADD CUSTOMER
# ==========================================

VALID_CUSTOMER_TYPES = {"STUDENT", "STAFF", "GUEST", "REGULAR"}


def validate_customer_fields(customer_name, customer_type, email, phone):
    """Shared validation for creating and editing customers."""

    name_error = validate_text(customer_name, "Customer name", 150)
    if name_error:
        return name_error

    if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", customer_name):
        return "Customer name may contain only letters, spaces, dots, apostrophes and hyphens."

    if not customer_type:
        return "Customer type is required."

    if customer_type not in VALID_CUSTOMER_TYPES:
        return "Select a valid customer type."

    if email:
        if len(email) > 100:
            return "Email must not exceed 100 characters."
        if not validate_email(email):
            return "Enter a valid email address."

    if phone and (not phone.isdigit() or len(phone) != 10):
        return "Phone number must contain exactly 10 digits."

    return None


@app.route("/customers/add", methods=["POST"])
def add_customer():

    connection = None
    cursor = None

    try:
        customer_name = request.form.get("customer_name", "").strip()
        outlet_id = request.form.get("outlet_id", "").strip()
        customer_type = request.form.get("customer_type", "").strip().upper()
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None

        # OUTLET VALIDATION
        if not outlet_id or not outlet_id.isdigit():
            return validation_response("Please select a valid outlet.")

        # CUSTOMER FIELD VALIDATION
        error_message = validate_customer_fields(
            customer_name, customer_type, email, phone
        )

        if error_message:
            return validation_response(error_message)

        connection = get_db_connection()
        cursor = connection.cursor()

        # Check that the outlet exists
        cursor.execute("""
            SELECT outlet_id
            FROM Outlet
            WHERE outlet_id = %s
        """, (int(outlet_id),))

        if not cursor.fetchone():
            return validation_response("Selected outlet does not exist.")

        cursor.execute("""
            INSERT INTO Customer
            (outlet_id, customer_name, customer_type, email, phone)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            int(outlet_id),
            customer_name,
            customer_type,
            email,
            phone
        ))

        connection.commit()

        return redirect(url_for("customers", outlet_id=int(outlet_id)))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Add Customer Error:", error)
        return "Unable to add customer. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.route("/orders/customer/add", methods=["POST"])
def add_order_customer():

    connection = None
    cursor = None

    try:
        customer_name = request.form.get("customer_name", "").strip()
        outlet_id = request.form.get("outlet_id", "").strip()
        customer_type = request.form.get("customer_type", "").strip()
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None

        if not customer_name or not outlet_id or not customer_type:
            return {
                "success": False,
                "message": "Customer name, outlet and customer type are required."
            }, 400

        if phone and (not phone.isdigit() or len(phone) != 10):
            return {
                "success": False,
                "message": "Phone number must contain exactly 10 digits."
            }, 400

        connection = get_db_connection()
        cursor = connection.cursor()

        # Check that the outlet exists
        cursor.execute("""
            SELECT outlet_id
            FROM Outlet
            WHERE outlet_id = %s
        """, (int(outlet_id),))

        if not cursor.fetchone():
            return {
                "success": False,
                "message": "Selected outlet does not exist."
            }, 400

        # Insert new customer
        cursor.execute("""
            INSERT INTO Customer
            (outlet_id, customer_name, customer_type, email, phone)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            int(outlet_id),
            customer_name,
            customer_type,
            email,
            phone
        ))

        customer_id = cursor.lastrowid
        connection.commit()

        return {
            "success": True,
            "message": "Customer added successfully.",
            "customer_id": customer_id,
            "customer_name": customer_name
        }

    except Exception as error:
        if connection:
            connection.rollback()

        print("Add Order Customer Error:", error)

        return {
            "success": False,
            "message": public_error_message(error)
        }, 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT CUSTOMER
# ==========================================

@app.route("/customers/edit/<int:customer_id>", methods=["GET", "POST"])
def edit_customer(customer_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            customer_name = request.form.get("customer_name", "").strip()
            outlet_id = request.form.get("outlet_id", "").strip()
            customer_type = request.form.get("customer_type", "").strip().upper() or None
            email = request.form.get("email", "").strip() or None
            phone = request.form.get("phone", "").strip() or None

            # Validate required fields
            if not customer_name or not outlet_id:
                return "Customer name and outlet are required.", 400

            if not outlet_id.isdigit():
                return validation_response("Please select a valid outlet.")

            # Validate name, email and phone
            name_error = validate_text(customer_name, "Customer name", 150)
            if name_error:
                return validation_response(name_error)

            if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", customer_name):
                return validation_response(
                    "Customer name may contain only letters, spaces, dots, apostrophes and hyphens."
                )

            if customer_type and customer_type not in VALID_CUSTOMER_TYPES:
                return validation_response("Select a valid customer type.")

            if email and (len(email) > 100 or not validate_email(email)):
                return validation_response("Enter a valid email address (maximum 100 characters).")

            if phone and (not phone.isdigit() or len(phone) != 10):
                return validation_response("Phone number must contain exactly 10 digits.")

            cursor.execute("""
                SELECT outlet_id
                FROM Outlet
                WHERE outlet_id = %s
            """, (int(outlet_id),))

            if not cursor.fetchone():
                return validation_response("Selected outlet does not exist.")

            # Check whether customer exists
            cursor.execute("""
                SELECT customer_id
                FROM Customer
                WHERE customer_id = %s
            """, (customer_id,))

            existing_customer = cursor.fetchone()

            if not existing_customer:
                return "Customer not found.", 404

            # Update customer details
            cursor.execute("""
                UPDATE Customer
                SET
                    customer_name = %s,
                    outlet_id = %s,
                    customer_type = %s,
                    email = %s,
                    phone = %s
                WHERE customer_id = %s
            """, (
                customer_name,
                int(outlet_id),
                customer_type,
                email,
                phone,
                customer_id
            ))

            # Save changes permanently
            connection.commit()

            print("Customer updated successfully:", customer_id)

            return redirect(
                url_for("customers", outlet_id=int(outlet_id))
            )

        # GET: Fetch customer details
        cursor.execute("""
            SELECT *
            FROM Customer
            WHERE customer_id = %s
        """, (customer_id,))

        customer = cursor.fetchone()

        if not customer:
            return "Customer not found.", 404

        # Fetch available outlets
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "edit_customer.html",
            customer=customer,
            outlets=outlets
        )

    except Exception as error:

        if connection:
            connection.rollback()

        print("Edit Customer Error:", error)

        return "Unable to edit customer. Check the VS Code terminal.", 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# DELETE CUSTOMER
# ==========================================

@app.route("/customers/delete/<int:customer_id>", methods=["POST"])
def delete_customer(customer_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        linked_records = 0

        for table in ["MealAttendance", "CustomerOrder", "Feedback"]:
            cursor.execute(
                f"SELECT COUNT(*) FROM {table} WHERE customer_id = %s",
                (customer_id,)
            )
            linked_records += cursor.fetchone()[0]

        if linked_records > 0:
            return (
                "This customer cannot be deleted because linked records exist.",
                400
            )

        cursor.execute(
            "DELETE FROM Customer WHERE customer_id = %s",
            (customer_id,)
        )

        connection.commit()
        return redirect(url_for("customers", outlet_id=request.form.get("outlet_id", type=int)))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Customer Error:", error)
        return safe_error("Error deleting customer", error)

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
