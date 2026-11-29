
from flask import Flask, render_template, request, redirect, url_for
from db import get_db_connection

app = Flask(__name__)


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

                # LAST 7 DAYS BUSINESS PERFORMANCE
        cursor.execute("""
            SELECT
                DATE(order_datetime) AS order_date,
                COUNT(*) AS total_orders,
                COALESCE(SUM(total_amount), 0) AS total_revenue
            FROM CustomerOrder
            WHERE order_datetime >= CURDATE() - INTERVAL 6 DAY
            AND order_datetime < CURDATE() + INTERVAL 1 DAY
            AND COALESCE(order_status, '') <> 'CANCELLED'
            GROUP BY DATE(order_datetime)
            ORDER BY order_date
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
        return f"Error loading suppliers: {e}"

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
        return f"Error adding supplier: {e}"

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
        return f"Error editing supplier: {e}"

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
        return f"Error deleting supplier: {e}"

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

        # Recent feedback details
        cursor.execute("""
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
            LEFT JOIN CustomerOrder co
                ON f.order_id = co.order_id
            ORDER BY f.feedback_date DESC
        """)

        feedback_list = cursor.fetchall()

        return render_template(
            "feedback.html",
            summary=summary,
            feedback_list=feedback_list
        )

    except Exception as e:
        print("Feedback Error:", e)
        return f"Error loading feedback: {e}"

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

    connection = None
    cursor = None

    try:
        organization_name = request.form.get("organization_name", "").strip()
        organization_type = request.form.get("organization_type", "").strip()
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        address = request.form.get("address", "").strip() or None

        if not organization_name or not organization_type:
            return "Organization name and type are required.", 400

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO Organization
            (organization_name, organization_type, email, phone, address)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            organization_name,
            organization_type,
            email,
            phone,
            address
        ))

        connection.commit()
        return redirect(url_for("organizations"))

    except Exception as error:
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
            organization_type = request.form.get("organization_type", "").strip()
            email = request.form.get("email", "").strip() or None
            phone = request.form.get("phone", "").strip() or None
            address = request.form.get("address", "").strip() or None

            if not organization_name or not organization_type:
                return "Organization name and type are required.", 400

            cursor.execute("""
                UPDATE Organization
                SET organization_name = %s,
                    organization_type = %s,
                    email = %s,
                    phone = %s,
                    address = %s
                WHERE organization_id = %s
            """, (
                organization_name,
                organization_type,
                email,
                phone,
                address,
                organization_id
            ))

            connection.commit()
            return redirect(url_for("organizations"))

        cursor.execute("""
            SELECT *
            FROM Organization
            WHERE organization_id = %s
        """, (organization_id,))

        organization = cursor.fetchone()

        if not organization:
            return "Organization not found.", 404

        return render_template(
            "edit_organization.html",
            organization=organization
        )

    except Exception as error:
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

    connection = None
    cursor = None

    try:
        outlet_name = request.form.get("outlet_name", "").strip()
        organization_id = request.form.get("organization_id", "").strip()
        city = request.form.get("city", "").strip() or None
        address = request.form.get("address", "").strip() or None
        contact_number = request.form.get("contact_number", "").strip() or None

        if not outlet_name or not organization_id:
            return "Outlet name and organization are required.", 400

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO Outlet
            (organization_id, outlet_name, address, city, contact_number)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            int(organization_id),
            outlet_name,
            address,
            city,
            contact_number
        ))

        connection.commit()
        return redirect(url_for("outlets"))

    except Exception as error:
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
            city = request.form.get("city", "").strip() or None
            address = request.form.get("address", "").strip() or None
            contact_number = request.form.get("contact_number", "").strip() or None

            if not outlet_name or not organization_id:
                return "Outlet name and organization are required.", 400

            cursor.execute("""
                UPDATE Outlet
                SET
                    outlet_name = %s,
                    organization_id = %s,
                    city = %s,
                    address = %s,
                    contact_number = %s
                WHERE outlet_id = %s
            """, (
                outlet_name,
                int(organization_id),
                city,
                address,
                contact_number,
                outlet_id
            ))

            connection.commit()
            return redirect(url_for("outlets"))

        cursor.execute("""
            SELECT *
            FROM Outlet
            WHERE outlet_id = %s
        """, (outlet_id,))

        outlet = cursor.fetchone()

        if not outlet:
            return "Outlet not found.", 404

        cursor.execute("""
            SELECT organization_id, organization_name
            FROM Organization
            ORDER BY organization_name
        """)

        organizations = cursor.fetchall()

        return render_template(
            "edit_outlet.html",
            outlet=outlet,
            organizations=organizations
        )

    except Exception as error:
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
            ORDER BY c.customer_id DESC
        """)

        customers = cursor.fetchall()

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "customers.html",
            customers=customers,
            outlets=outlets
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

@app.route("/customers/add", methods=["POST"])
def add_customer():

    connection = None
    cursor = None

    try:
        customer_name = request.form.get("customer_name", "").strip()
        outlet_id = request.form.get("outlet_id", "").strip()
        customer_type = request.form.get("customer_type", "").strip() or None
        email = request.form.get("email", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        
        if phone and not phone.isdigit():
            return "Phone number must contain only digits.", 400

        if phone and len(phone) != 10:
            return "Phone number must be exactly 10 digits.", 400

        if not customer_name or not outlet_id:
            return "Customer name and outlet are required.", 400

        connection = get_db_connection()
        cursor = connection.cursor()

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
        return redirect(url_for("customers"))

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
            customer_type = request.form.get("customer_type", "").strip() or None
            email = request.form.get("email", "").strip() or None
            phone = request.form.get("phone", "").strip() or None
            
            if phone and not phone.isdigit():
                return "Phone number must contain only digits.", 400

            if phone and len(phone) != 10:
                return "Phone number must be exactly 10 digits.", 400

            if not customer_name or not outlet_id:
                return "Customer name and outlet are required.", 400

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

            connection.commit()
            return redirect(url_for("customers"))

        cursor.execute("""
            SELECT *
            FROM Customer
            WHERE customer_id = %s
        """, (customer_id,))

        customer = cursor.fetchone()

        if not customer:
            return "Customer not found.", 404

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
        return redirect(url_for("customers"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Customer Error:", error)
        return f"Error deleting customer: {error}", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()

# ==========================================
# STAFF MANAGEMENT
# ==========================================

@app.route("/staff")
def staff():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch staff members with outlet details
        cursor.execute("""
            SELECT
                s.staff_id,
                s.staff_name,
                s.designation,
                s.phone,
                s.email,
                s.joining_date,
                o.outlet_name,
                o.city
            FROM Staff s
            INNER JOIN Outlet o
                ON s.outlet_id = o.outlet_id
            ORDER BY s.staff_id DESC
        """)

        staff_members = cursor.fetchall()

        # Fetch outlets for Add Staff dropdown
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "staff.html",
            staff_members=staff_members,
            outlets=outlets
        )

    except Exception as error:
        print("Staff Page Error:", error)
        return "Unable to load staff. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EMPLOYEE ATTENDANCE
# ==========================================

@app.route("/staff-attendance")
def staff_attendance():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch employee attendance records
        cursor.execute("""
            SELECT
                sa.attendance_id,
                sa.staff_id,
                s.staff_name,
                s.designation,
                o.outlet_name,
                o.city,
                sa.attendance_date,
                sa.shift_name,
                sa.attendance_status,
                sa.check_in,
                sa.check_out,
                sa.remarks
            FROM StaffAttendance sa
            INNER JOIN Staff s
                ON sa.staff_id = s.staff_id
            INNER JOIN Outlet o
                ON s.outlet_id = o.outlet_id
            ORDER BY sa.attendance_date DESC, sa.attendance_id DESC
        """)

        attendance_records = cursor.fetchall()

        # Fetch employees for Add Attendance dropdown
        cursor.execute("""
            SELECT
                s.staff_id,
                s.staff_name,
                s.designation,
                o.outlet_name
            FROM Staff s
            INNER JOIN Outlet o
                ON s.outlet_id = o.outlet_id
            ORDER BY s.staff_name
        """)

        staff_members = cursor.fetchall()

        return render_template(
            "staff_attendance.html",
            attendance_records=attendance_records,
            staff_members=staff_members
        )

    except Exception as error:
        print("Staff Attendance Page Error:", error)
        return "Unable to load employee attendance. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# ADD EMPLOYEE ATTENDANCE
# ==========================================

@app.route("/staff-attendance/add", methods=["POST"])
def add_staff_attendance():

    connection = None
    cursor = None

    try:
        staff_id = request.form.get("staff_id")
        attendance_date = request.form.get("attendance_date")
        shift_name = request.form.get("shift_name")
        attendance_status = request.form.get("attendance_status")
        check_in = request.form.get("check_in") or None
        check_out = request.form.get("check_out") or None
        remarks = request.form.get("remarks")

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO StaffAttendance
            (
                staff_id,
                attendance_date,
                shift_name,
                attendance_status,
                check_in,
                check_out,
                remarks
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            staff_id,
            attendance_date,
            shift_name,
            attendance_status,
            check_in,
            check_out,
            remarks
        ))

        connection.commit()

        return redirect(url_for("staff_attendance"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Add Employee Attendance Error:", error)

        if "Duplicate entry" in str(error):
            return "Attendance already exists for this employee, date and shift.", 409

        return "Unable to save attendance. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# ==========================================
# EDIT EMPLOYEE ATTENDANCE
# ==========================================

@app.route("/staff-attendance/edit/<int:attendance_id>", methods=["GET", "POST"])
def edit_staff_attendance(attendance_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            staff_id = request.form.get("staff_id")
            attendance_date = request.form.get("attendance_date")
            shift_name = request.form.get("shift_name")
            attendance_status = request.form.get("attendance_status")
            check_in = request.form.get("check_in") or None
            check_out = request.form.get("check_out") or None
            remarks = request.form.get("remarks")

            cursor.execute("""
                UPDATE StaffAttendance
                SET
                    staff_id = %s,
                    attendance_date = %s,
                    shift_name = %s,
                    attendance_status = %s,
                    check_in = %s,
                    check_out = %s,
                    remarks = %s
                WHERE attendance_id = %s
            """, (
                staff_id,
                attendance_date,
                shift_name,
                attendance_status,
                check_in,
                check_out,
                remarks,
                attendance_id
            ))

            connection.commit()

            return redirect(url_for("staff_attendance"))

        # Fetch existing attendance record
        cursor.execute("""
                SELECT
                    attendance_id,
                    staff_id,
                    DATE_FORMAT(attendance_date, '%Y-%m-%d') AS attendance_date,
                    shift_name,
                    attendance_status,
                    TIME_FORMAT(check_in, '%H:%i') AS check_in,
                    TIME_FORMAT(check_out, '%H:%i') AS check_out,
                    remarks
                FROM StaffAttendance
                WHERE attendance_id = %s
            """, (attendance_id,))

        attendance = cursor.fetchone()

        if not attendance:
            return "Attendance record not found", 404

        # Fetch employees for dropdown
        cursor.execute("""
            SELECT
                s.staff_id,
                s.staff_name,
                s.designation,
                o.outlet_name
            FROM Staff s
            INNER JOIN Outlet o
                ON s.outlet_id = o.outlet_id
            ORDER BY s.staff_name
        """)

        staff_members = cursor.fetchall()

        return render_template(
            "edit_staff_attendance.html",
            attendance=attendance,
            staff_members=staff_members
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Edit Employee Attendance Error:", error)
        return "Unable to edit attendance. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# DELETE EMPLOYEE ATTENDANCE
# ==========================================

@app.route("/staff-attendance/delete/<int:attendance_id>", methods=["POST"])
def delete_staff_attendance(attendance_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM StaffAttendance
            WHERE attendance_id = %s
        """, (attendance_id,))

        connection.commit()

        return redirect(url_for("staff_attendance"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Employee Attendance Error:", error)
        return "Unable to delete attendance. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()
# ==========================================
# ADD STAFF
# ==========================================

@app.route("/staff/add", methods=["POST"])
def add_staff():

    connection = None
    cursor = None

    try:
        staff_name = request.form.get("staff_name")
        outlet_id = request.form.get("outlet_id")
        designation = request.form.get("designation")
        phone = request.form.get("phone")
        email = request.form.get("email")
        joining_date = request.form.get("joining_date")

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO Staff
            (outlet_id, staff_name, designation, phone, email, joining_date)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            outlet_id,
            staff_name,
            designation,
            phone,
            email,
            joining_date
        ))

        connection.commit()

        return redirect(url_for("staff"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Add Staff Error:", error)
        return "Unable to add staff. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()
            

# ==========================================
# EDIT STAFF
# ==========================================

@app.route("/staff/edit/<int:staff_id>", methods=["GET", "POST"])
def edit_staff(staff_id):

    connection = None
    cursor = None 

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":

            staff_name = request.form.get("staff_name")
            outlet_id = request.form.get("outlet_id")
            designation = request.form.get("designation")
            phone = request.form.get("phone")
            email = request.form.get("email")
            joining_date = request.form.get("joining_date")

            cursor.execute("""
                UPDATE Staff
                SET
                    staff_name = %s,
                    outlet_id = %s,
                    designation = %s,
                    phone = %s,
                    email = %s,
                    joining_date = %s
                WHERE staff_id = %s
            """, (
                staff_name,
                outlet_id,
                designation,
                phone,
                email,
                joining_date,
                staff_id
            ))

            connection.commit()

            return redirect(url_for("staff"))

        cursor.execute("""
            SELECT *
            FROM Staff
            WHERE staff_id = %s
        """, (staff_id,))

        staff = cursor.fetchone()

        if not staff:
            return "Staff member not found", 404

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "edit_staff.html",
            staff=staff,
            outlets=outlets
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Edit Staff Error:", error)
        return "Unable to edit staff. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()


# ==========================================
# DELETE STAFF
# ==========================================

@app.route("/staff/delete/<int:staff_id>", methods=["POST"])
def delete_staff(staff_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM Staff
            WHERE staff_id = %s
        """, (staff_id,))

        connection.commit()

        return redirect(url_for("staff"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Delete Staff Error:", error)
        return "Unable to delete staff. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()

# ==========================================
# MEAL TYPE MANAGEMENT
# ==========================================

@app.route("/meal-types")
def meal_types():

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Fetch meal types with outlet details
        cursor.execute("""
            SELECT
                m.meal_type_id,
                m.meal_name,
                m.description,
                o.outlet_name,
                o.city
            FROM MealType m
            INNER JOIN Outlet o
                ON m.outlet_id = o.outlet_id
            ORDER BY m.meal_type_id DESC
        """)

        meal_types = cursor.fetchall()

        # Fetch outlets for Add Meal Type dropdown
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        return render_template(
            "meal_types.html",
            meal_types=meal_types,
            outlets=outlets
        )

    except Exception as error:
        print("Meal Types Page Error:", error)
        return "Unable to load meal types. Check the VS Code terminal.", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


@app.route("/meal-types/add", methods=["POST"])
def add_meal_type():

    connection = None
    cursor = None

    try:
        meal_name = request.form.get("meal_name")
        outlet_id = request.form.get("outlet_id")
        description = request.form.get("description")

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            INSERT INTO MealType
            (outlet_id, meal_name, description)
            VALUES (%s, %s, %s)
        """, (outlet_id, meal_name, description))

        connection.commit()

        return redirect(url_for("meal_types"))

    except Exception as error:
        if connection:
            connection.rollback()

        return f"Error adding meal type: {error}", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# EDIT MEAL TYPE

@app.route("/meal-types/edit/<int:meal_type_id>", methods=["GET", "POST"])
def edit_meal_type(meal_type_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        if request.method == "POST":
            meal_name = request.form.get("meal_name")
            outlet_id = request.form.get("outlet_id")
            description = request.form.get("description")

            cursor.execute("""
                UPDATE MealType
                SET meal_name = %s,
                    outlet_id = %s,
                    description = %s
                WHERE meal_type_id = %s
            """, (meal_name, outlet_id, description, meal_type_id))

            connection.commit()
            return redirect(url_for("meal_types"))

        cursor.execute("""
            SELECT * FROM MealType
            WHERE meal_type_id = %s
        """, (meal_type_id,))

        meal = cursor.fetchone()

        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        if not meal:
            return "Meal type not found.", 404

        return render_template(
            "edit_meal_type.html",
            meal=meal,
            outlets=outlets
        )

    except Exception as error:
        if connection:
            connection.rollback()
        return f"Error editing meal type: {error}", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# DELETE MEAL TYPE

@app.route("/meal-types/delete/<int:meal_type_id>", methods=["POST"])
def delete_meal_type(meal_type_id):

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            SELECT COUNT(*)
            FROM MealSession
            WHERE meal_type_id = %s
        """, (meal_type_id,))

        linked_sessions = cursor.fetchone()[0]

        if linked_sessions > 0:
            return "Cannot delete this meal type because it is linked to existing meal sessions.", 400

        cursor.execute("""
            DELETE FROM MealType
            WHERE meal_type_id = %s
        """, (meal_type_id,))

        connection.commit()
        return redirect(url_for("meal_types"))

    except Exception as error:
        if connection:
            connection.rollback()
        return f"Error deleting meal type: {error}", 500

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
        return f"Error adding menu: {error}", 500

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
        return f"Error editing menu: {error}", 500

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
        return f"Error deleting menu: {error}", 500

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
        return f"Error adding menu item: {error}", 500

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
        return f"Error editing menu item: {error}", 500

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
        return f"Error deleting menu item: {error}", 500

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
        return f"Unable to load meal sessions: {error}", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ADD MEAL SESSION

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
        return f"Error adding meal session: {error}", 500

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
        return f"Error editing meal session: {error}", 500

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
        return f"Error deleting meal session: {error}", 500

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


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

        # Fetch all customer orders
        cursor.execute("""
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
                )AS total_items
            FROM CustomerOrder co
            JOIN Outlet o
                ON co.outlet_id = o.outlet_id
            LEFT JOIN Customer c
                ON co.customer_id = c.customer_id
            LEFT JOIN MealSession ms
                ON co.session_id = ms.session_id
            ORDER BY co.order_id DESC
        """)

        orders = cursor.fetchall()

        # Fetch outlets for the Add Order form
        cursor.execute("""
            SELECT outlet_id, outlet_name
            FROM Outlet
            ORDER BY outlet_name
        """)

        outlets = cursor.fetchall()

        # Fetch customers
        cursor.execute("""
            SELECT customer_id, customer_name, outlet_id
            FROM Customer
            ORDER BY customer_name
        """)

        customers = cursor.fetchall()

        # Fetch meal sessions
        cursor.execute("""
            SELECT session_id, service_date, outlet_id
            FROM MealSession
            ORDER BY service_date DESC
        """)

        sessions = cursor.fetchall()

        # Fetch menu items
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
            menu_items=menu_items
        )

    except Exception as error:
        return f"Error loading customer orders: {error}", 500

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

        # Validate customer belongs to selected outlet
        if customer_id:
            cursor.execute("""
                SELECT customer_id
                FROM Customer
                WHERE customer_id = %s AND outlet_id = %s
            """, (customer_id, outlet_id))

            if not cursor.fetchone():
                return "Selected customer does not belong to this outlet.", 400

        # Validate meal session belongs to selected outlet
        if session_id:
            cursor.execute("""
                SELECT session_id
                FROM MealSession
                WHERE session_id = %s AND outlet_id = %s
            """, (session_id, outlet_id))

            if not cursor.fetchone():
                return "Selected meal session does not belong to this outlet.", 400

        connection.start_transaction()

        total_amount = 0
        order_items = []

        # Validate and calculate order total
        for item_id, quantity, unit_price in zip(
            item_ids, quantities, unit_prices
        ):

            item_id = int(item_id)
            quantity = int(quantity)
            unit_price = float(unit_price)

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

        total_amount = round(total_amount, 2)

        # Insert main order
        cursor.execute("""
            INSERT INTO CustomerOrder
            (outlet_id, customer_id, session_id,
             order_type, order_status, total_amount)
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

        return redirect(url_for("orders"))

    except Exception as error:

        if connection:
            connection.rollback()

        return f"Error creating order: {error}", 500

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
        return f"Error viewing customer order: {error}", 500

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

        return f"Error editing customer order: {error}", 500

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

        return f"Error deleting customer order: {error}", 500

    finally:

        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()

# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":
    app.run(debug=True)

