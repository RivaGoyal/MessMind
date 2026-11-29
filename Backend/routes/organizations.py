"""
MessMind - Organizations and outlets.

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
# ORGANIZATIONS PAGE
# ==========================================

@app.route("/organizations")
def organizations():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                organization_id,
                organization_name,
                organization_type,
                email,
                phone,
                address,
                created_at
            FROM Organization
            ORDER BY organization_id DESC
        """)

        organizations = cursor.fetchall()

        return render_template(
            "organizations.html",
            organizations=organizations
        )

    except Exception as error:
        print("Organizations Page Error:", error)
        return "Unable to load organizations. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# ADD NEW ORGANIZATION
# ==========================================

@app.route("/organizations/add", methods=["POST"])
def add_organization():
    organization_name = request.form.get("organization_name", "").strip()
    organization_type = request.form.get("organization_type", "").strip().upper()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip() or None

    error = validate_text(organization_name, "Organization name", 150)
    if error:
        return validation_response(error)
    if organization_type not in {"HOSTEL_MESS", "HOTEL", "RESTAURANT", "CAFE"}:
        return validation_response("Choose a valid organization type.")
    if not email or len(email) > 100 or not validate_email(email):
        return validation_response("Enter a valid email address (maximum 100 characters).")
    if not validate_phone(phone):
        return validation_response("Enter a valid phone number containing 7 to 15 digits.")
    if address and len(address) > 255:
        return validation_response("Address must not exceed 255 characters.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute("""
            INSERT INTO Organization
            (organization_name, organization_type, email, phone, address)
            VALUES (%s, %s, %s, %s, %s)
        """, (organization_name, organization_type, email, phone, address))
        connection.commit()
        return redirect(url_for("organizations"))
    except Exception as error:
        if connection:
            connection.rollback()
        print("Add Organization Error:", error)
        return "Unable to add organization. Check the VS Code terminal.", 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT ORGANIZATION
# ==========================================

@app.route("/organizations/edit/<int:organization_id>", methods=["GET", "POST"])
def edit_organization(organization_id):
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            organization_name = request.form.get("organization_name", "").strip()
            organization_type = request.form.get("organization_type", "").strip().upper()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip() or None

            error = validate_text(organization_name, "Organization name", 150)
            if error:
                return validation_response(error)
            if organization_type not in {"HOSTEL_MESS", "HOTEL", "RESTAURANT", "CAFE"}:
                return validation_response("Choose a valid organization type.")
            if not email or len(email) > 100 or not validate_email(email):
                return validation_response("Enter a valid email address (maximum 100 characters).")
            if not validate_phone(phone):
                return validation_response("Enter a valid phone number containing 7 to 15 digits.")
            if address and len(address) > 255:
                return validation_response("Address must not exceed 255 characters.")

            cursor.execute("""
                UPDATE Organization
                SET organization_name = %s, organization_type = %s,
                    email = %s, phone = %s, address = %s
                WHERE organization_id = %s
            """, (organization_name, organization_type, email, phone, address, organization_id))
            connection.commit()
            return redirect(url_for("organizations"))

        cursor.execute("SELECT * FROM Organization WHERE organization_id = %s", (organization_id,))
        organization = cursor.fetchone()
        if not organization:
            return "Organization not found.", 404
        return render_template("edit_organization.html", organization=organization)
    except Exception as error:
        if connection:
            connection.rollback()
        print("Edit Organization Error:", error)
        return "Unable to edit organization. Check the VS Code terminal.", 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# DELETE ORGANIZATION
# ==========================================

@app.route("/organizations/delete/<int:organization_id>", methods=["POST"])
def delete_organization(organization_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM Outlet
            WHERE organization_id = %s
        """, (organization_id,))

        outlet_count = cursor.fetchone()[0]

        if outlet_count > 0:
            return (
                "Cannot delete this organization because it has "
                "registered outlets. Remove or reassign those outlets first.",
                400
            )

        cursor.execute("""
            DELETE FROM Organization
            WHERE organization_id = %s
        """, (organization_id,))

        connection.commit()
        return redirect(url_for("organizations"))

    except Exception as error:
        print("Delete Organization Error:", error)
        return "Unable to delete organization. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# OUTLETS PAGE
# ==========================================

@app.route("/outlets")
def outlets():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                o.outlet_id,
                o.outlet_name,
                o.address,
                o.city,
                o.contact_number,
                o.created_at,
                org.organization_name,
                org.organization_type
            FROM Outlet o
            INNER JOIN Organization org
                ON o.organization_id = org.organization_id
            ORDER BY o.outlet_id DESC
        """)

        outlets = cursor.fetchall()

        cursor.execute("""
            SELECT organization_id, organization_name
            FROM Organization
            ORDER BY organization_name
        """)

        organizations = cursor.fetchall()

        return render_template(
            "outlets.html",
            outlets=outlets,
            organizations=organizations
        )

    except Exception as error:
        print("Outlets Page Error:", error)
        return "Unable to load outlets. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# ADD NEW OUTLET
# ==========================================

@app.route("/outlets/add", methods=["POST"])
def add_outlet():
    outlet_name = request.form.get("outlet_name", "").strip()
    organization_id = request.form.get("organization_id", "").strip()
    city = request.form.get("city", "").strip()
    address = request.form.get("address", "").strip() or None
    contact_number = request.form.get("contact_number", "").strip()

    error = validate_text(outlet_name, "Outlet name", 150)
    if error:
        return validation_response(error)
    error = validate_text(city, "City", 100)
    if error:
        return validation_response(error)
    if not organization_id.isdigit():
        return validation_response("Select a valid parent organization.")
    if not validate_phone(contact_number):
        return validation_response("Enter a valid contact number containing 7 to 15 digits.")
    if address and len(address) > 255:
        return validation_response("Address must not exceed 255 characters.")

    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT organization_id FROM Organization WHERE organization_id = %s", (int(organization_id),))
        if not cursor.fetchone():
            return validation_response("The selected organization does not exist. Please select another.")
        cursor.execute("""
            INSERT INTO Outlet (organization_id, outlet_name, address, city, contact_number)
            VALUES (%s, %s, %s, %s, %s)
        """, (int(organization_id), outlet_name, address, city, contact_number))
        connection.commit()
        return redirect(url_for("outlets"))
    except Exception as error:
        if connection:
            connection.rollback()
        print("Add Outlet Error:", error)
        return "Unable to add outlet. Check the VS Code terminal.", 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT OUTLET
# ==========================================

@app.route("/outlets/edit/<int:outlet_id>", methods=["GET", "POST"])
def edit_outlet(outlet_id):
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            outlet_name = request.form.get("outlet_name", "").strip()
            organization_id = request.form.get("organization_id", "").strip()
            city = request.form.get("city", "").strip()
            address = request.form.get("address", "").strip() or None
            contact_number = request.form.get("contact_number", "").strip()

            error = validate_text(outlet_name, "Outlet name", 150)
            if error:
                return validation_response(error)
            error = validate_text(city, "City", 100)
            if error:
                return validation_response(error)
            if not organization_id.isdigit():
                return validation_response("Select a valid parent organization.")
            if not validate_phone(contact_number):
                return validation_response("Enter a valid contact number containing 7 to 15 digits.")
            if address and len(address) > 255:
                return validation_response("Address must not exceed 255 characters.")

            cursor.execute("SELECT organization_id FROM Organization WHERE organization_id = %s", (int(organization_id),))
            if not cursor.fetchone():
                return validation_response("The selected organization does not exist. Please select another.")
            cursor.execute("""
                UPDATE Outlet
                SET outlet_name = %s, organization_id = %s, city = %s,
                    address = %s, contact_number = %s
                WHERE outlet_id = %s
            """, (outlet_name, int(organization_id), city, address, contact_number, outlet_id))
            connection.commit()
            return redirect(url_for("outlets"))

        cursor.execute("SELECT * FROM Outlet WHERE outlet_id = %s", (outlet_id,))
        outlet = cursor.fetchone()
        if not outlet:
            return "Outlet not found.", 404
        cursor.execute("SELECT organization_id, organization_name FROM Organization ORDER BY organization_name")
        organizations = cursor.fetchall()
        return render_template("edit_outlet.html", outlet=outlet, organizations=organizations)
    except Exception as error:
        if connection:
            connection.rollback()
        print("Edit Outlet Error:", error)
        return "Unable to edit outlet. Check the VS Code terminal.", 500
    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ==========================================
# DELETE OUTLET
# ==========================================

@app.route("/outlets/delete/<int:outlet_id>", methods=["POST"])
def delete_outlet(outlet_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                (SELECT COUNT(*) FROM Customer
                WHERE outlet_id = %s) AS customers,

                (SELECT COUNT(*) FROM Staff
                WHERE outlet_id = %s) AS staff,

                (SELECT COUNT(*) FROM MealType
                WHERE outlet_id = %s) AS meal_types,

                (SELECT COUNT(*) FROM Menu
                WHERE outlet_id = %s) AS menus,

                (SELECT COUNT(*) FROM MenuItem
                WHERE outlet_id = %s) AS menu_items,

                (SELECT COUNT(*) FROM Ingredient
                WHERE outlet_id = %s) AS ingredients,

                (SELECT COUNT(*) FROM Supplier
                WHERE outlet_id = %s) AS suppliers,

                (SELECT COUNT(*) FROM Purchase
                WHERE outlet_id = %s) AS purchases,

                (SELECT COUNT(*) FROM MealSession
                WHERE outlet_id = %s) AS sessions
        """, (outlet_id,) * 9)

        linked_records = cursor.fetchone()

        if any(linked_records.values()):
            return (
                "This outlet cannot be deleted because it has "
                "linked records in the database.",
                400
            )

        cursor.execute("""
            DELETE FROM Outlet
            WHERE outlet_id = %s
        """, (outlet_id,))

        connection.commit()
        return redirect(url_for("outlets"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Outlet Error:", error)
        return "Unable to delete outlet. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()
