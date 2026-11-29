"""
MessMind - Staff management and employee attendance.

Routes are registered on the shared Flask app from core.py, so every
endpoint keeps its original name (url_for works exactly as before).
"""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from flask import redirect, render_template, request, session, url_for

from core import (app, db_cursor, paginate, safe_error, validate_email, validate_phone,
                  validate_text, validation_response)
from db import get_db_connection

# ==========================================
# STAFF MANAGEMENT
# ==========================================

ATTENDANCE_STATUSES = ("PRESENT", "LATE", "HALF_DAY", "ABSENT", "ON_LEAVE")
ATTENDANCE_PAGE_SIZE = 25


def _outlets_with_staff(cursor):
    cursor.execute("""
        SELECT o.outlet_id, o.outlet_name, o.city,
               COUNT(s.staff_id) AS staff_count,
               COALESCE(SUM(sa.attendance_status IN ('PRESENT', 'LATE', 'HALF_DAY')), 0) AS present_today
        FROM Outlet o
        LEFT JOIN Staff s ON s.outlet_id = o.outlet_id
        LEFT JOIN StaffAttendance sa ON sa.staff_id = s.staff_id AND sa.attendance_date = CURDATE()
        GROUP BY o.outlet_id, o.outlet_name, o.city
        ORDER BY o.outlet_name
    """)
    return cursor.fetchall()


def _selected_outlet(outlets):
    """
    Outlet chosen on the Staff / Attendance pages. It is remembered in the
    session, so after add / edit / delete the same outlet stays selected.
    ?outlet_id=all shows every outlet.
    """
    raw = (request.args.get("outlet_id") or "").strip().lower()
    if raw == "all":
        session.pop("staff_outlet_id", None)
        return None
    if raw.isdigit():
        session["staff_outlet_id"] = int(raw)
    chosen = session.get("staff_outlet_id")
    match = next((o for o in outlets if o["outlet_id"] == chosen), None)
    if chosen and not match:
        session.pop("staff_outlet_id", None)
    return match


@app.route("/staff")
def staff():
    try:
        with db_cursor() as (_, cursor):
            outlets = _outlets_with_staff(cursor)
            selected = _selected_outlet(outlets)
            outlet_filter = selected["outlet_id"] if selected else None

            # Staff with today's attendance and their last-30-days record
            cursor.execute("""
                SELECT s.staff_id, s.staff_name, s.designation, s.phone, s.email, s.joining_date,
                       s.outlet_id, o.outlet_name, o.city,
                       today.attendance_status AS today_status,
                       today.check_in AS today_check_in,
                       COALESCE(SUM(m.attendance_status IN ('PRESENT', 'LATE', 'HALF_DAY')), 0) AS days_worked_30,
                       COUNT(m.attendance_id) AS days_marked_30
                FROM Staff s
                JOIN Outlet o ON o.outlet_id = s.outlet_id
                LEFT JOIN StaffAttendance today
                       ON today.staff_id = s.staff_id AND today.attendance_date = CURDATE()
                LEFT JOIN StaffAttendance m
                       ON m.staff_id = s.staff_id AND m.attendance_date >= CURDATE() - INTERVAL 29 DAY
                WHERE (%s IS NULL OR s.outlet_id = %s)
                GROUP BY s.staff_id, s.staff_name, s.designation, s.phone, s.email, s.joining_date,
                         s.outlet_id, o.outlet_name, o.city, today.attendance_status, today.check_in
                ORDER BY o.outlet_name, s.staff_name
            """, (outlet_filter, outlet_filter))
            staff_members = cursor.fetchall()
    except Exception as error:
        return safe_error("Unable to load staff", error)

    for member in staff_members:
        check_in = member.get("today_check_in")
        if isinstance(check_in, timedelta):
            minutes = int(check_in.total_seconds() // 60)
            member["today_check_in"] = f"{minutes // 60:02d}:{minutes % 60:02d}"

    summary = {
        "total": len(staff_members),
        "present": sum(1 for m in staff_members if m["today_status"] in ("PRESENT", "LATE", "HALF_DAY")),
        "absent": sum(1 for m in staff_members if m["today_status"] in ("ABSENT", "ON_LEAVE")),
        "unmarked": sum(1 for m in staff_members if not m["today_status"]),
    }
    return render_template("staff.html", staff_members=staff_members, outlets=outlets,
                           selected_outlet=selected, summary=summary, today=date.today())


# ==========================================
# EMPLOYEE ATTENDANCE
# ==========================================

def _date_arg(name, default):
    value = (request.args.get(name) or "").strip()
    try:
        return date.fromisoformat(value) if value else default
    except ValueError:
        return default


@app.route("/staff-attendance")
def staff_attendance():
    today = date.today()
    date_from = _date_arg("from", today - timedelta(days=6))
    date_to = _date_arg("to", today)
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    status = (request.args.get("status") or "").strip().upper()
    status = status if status in ATTENDANCE_STATUSES else ""
    staff_raw = (request.args.get("staff_id") or "").strip()
    staff_id = int(staff_raw) if staff_raw.isdigit() else None

    try:
        with db_cursor() as (_, cursor):
            outlets = _outlets_with_staff(cursor)
            selected = _selected_outlet(outlets)
            outlet_filter = selected["outlet_id"] if selected else None

            # Employees of the chosen outlet (for the filter and the Add form)
            cursor.execute("""
                SELECT s.staff_id, s.staff_name, s.designation, o.outlet_name
                FROM Staff s JOIN Outlet o ON o.outlet_id = s.outlet_id
                WHERE (%s IS NULL OR s.outlet_id = %s)
                ORDER BY s.staff_name
            """, (outlet_filter, outlet_filter))
            staff_members = cursor.fetchall()
            if staff_id and not any(m["staff_id"] == staff_id for m in staff_members):
                staff_id = None

            where = """sa.attendance_date BETWEEN %s AND %s
                       AND (%s IS NULL OR s.outlet_id = %s)
                       AND (%s IS NULL OR sa.staff_id = %s)"""
            params = [date_from, date_to, outlet_filter, outlet_filter, staff_id, staff_id]

            # Totals by status for the chosen period (before the status filter)
            cursor.execute(f"""
                SELECT sa.attendance_status, COUNT(*) AS n
                FROM StaffAttendance sa JOIN Staff s ON s.staff_id = sa.staff_id
                WHERE {where}
                GROUP BY sa.attendance_status
            """, params)
            by_status = {row["attendance_status"]: row["n"] for row in cursor.fetchall()}

            if status:
                where += " AND sa.attendance_status = %s"
                params.append(status)

            cursor.execute(f"""
                SELECT COUNT(*) AS n FROM StaffAttendance sa JOIN Staff s ON s.staff_id = sa.staff_id
                WHERE {where}
            """, params)
            pagination = paginate(cursor.fetchone()["n"], request.args.get("page", 1, type=int),
                                  ATTENDANCE_PAGE_SIZE)

            cursor.execute(f"""
                SELECT sa.attendance_id, sa.staff_id, s.staff_name, s.designation,
                       o.outlet_name, o.city, sa.attendance_date, sa.shift_name,
                       sa.attendance_status, sa.check_in, sa.check_out, sa.remarks
                FROM StaffAttendance sa
                JOIN Staff s ON s.staff_id = sa.staff_id
                JOIN Outlet o ON o.outlet_id = s.outlet_id
                WHERE {where}
                ORDER BY sa.attendance_date DESC, o.outlet_name, s.staff_name
                LIMIT %s OFFSET %s
            """, params + [pagination["size"], pagination["offset"]])
            attendance_records = cursor.fetchall()
    except Exception as error:
        return safe_error("Unable to load employee attendance", error)

    for record in attendance_records:
        for key in ("check_in", "check_out"):
            value = record.get(key)
            if isinstance(value, timedelta):
                minutes = int(value.total_seconds() // 60)
                record[key] = f"{minutes // 60:02d}:{minutes % 60:02d}"

    filters = {"from": date_from.isoformat(), "to": date_to.isoformat(),
               "status": status or None, "staff_id": staff_id}
    return render_template("staff_attendance.html", attendance_records=attendance_records,
                           staff_members=staff_members, outlets=outlets, selected_outlet=selected,
                           filters=filters, by_status=by_status, pagination=pagination,
                           statuses=ATTENDANCE_STATUSES, today=today)


# ==========================================
# ADD EMPLOYEE ATTENDANCE
# ==========================================

@app.route("/staff-attendance/add", methods=["POST"])
def add_staff_attendance():

    connection = None
    cursor = None

    try:
        # Get and clean form values
        staff_id = request.form.get("staff_id", "").strip()
        attendance_date = request.form.get("attendance_date", "").strip()
        shift_name = request.form.get("shift_name", "").strip()
        attendance_status = request.form.get("attendance_status", "").strip().upper()
        check_in = request.form.get("check_in", "").strip() or None
        check_out = request.form.get("check_out", "").strip() or None
        remarks = request.form.get("remarks", "").strip() or None

        # STAFF VALIDATION
        if not staff_id or not staff_id.isdigit():
            return validation_response("Please select a valid staff member.")

        # DATE VALIDATION
        if not attendance_date:
            return validation_response("Attendance date is required.")

        try:
            parsed_date = date.fromisoformat(attendance_date)
        except ValueError:
            return validation_response("Enter a valid attendance date.")

        if parsed_date > date.today():
            return validation_response("Attendance date cannot be in the future.")

        # SHIFT VALIDATION
        if not shift_name:
            return validation_response("Shift name is required.")

        if len(shift_name) > 50:
            return validation_response("Shift name must not exceed 50 characters.")

        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]*", shift_name):
            return validation_response("Enter a valid shift name.")

        # STATUS VALIDATION
        if not attendance_status:
            return validation_response("Attendance status is required.")

        if len(attendance_status) > 20:
            return validation_response("Attendance status must not exceed 20 characters.")

        if not re.fullmatch(r"[A-Z][A-Z _-]*", attendance_status):
            return validation_response("Enter a valid attendance status.")

        # TIME VALIDATION
        time_pattern = r"(?:[01]\d|2[0-3]):[0-5]\d"

        if check_in and not re.fullmatch(time_pattern, check_in):
            return validation_response("Enter a valid check-in time.")

        if check_out and not re.fullmatch(time_pattern, check_out):
            return validation_response("Enter a valid check-out time.")

        if check_in and check_out and check_out <= check_in:
            return validation_response("Check-out time must be later than check-in time.")

        # REMARKS VALIDATION
        if remarks and len(remarks) > 255:
            return validation_response("Remarks must not exceed 255 characters.")

        # DATABASE CONNECTION
        connection = get_db_connection()
        cursor = connection.cursor()

        # VERIFY STAFF MEMBER EXISTS
        cursor.execute("""
            SELECT staff_id
            FROM Staff
            WHERE staff_id = %s
        """, (int(staff_id),))

        if not cursor.fetchone():
            return validation_response("Selected staff member does not exist.")

        # PREVENT DUPLICATE ATTENDANCE
        cursor.execute("""
            SELECT attendance_id
            FROM StaffAttendance
            WHERE staff_id = %s
              AND attendance_date = %s
              AND shift_name = %s
        """, (int(staff_id), attendance_date, shift_name))

        if cursor.fetchone():
            return validation_response(
                "Attendance already exists for this employee, date and shift."
            )

        # INSERT ATTENDANCE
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
            int(staff_id),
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
            return validation_response(
                "Attendance already exists for this employee, date and shift."
            )

        return safe_error("Unable to save attendance", error)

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

        # VERIFY ATTENDANCE RECORD EXISTS
        cursor.execute("""
            SELECT attendance_id
            FROM StaffAttendance
            WHERE attendance_id = %s
        """, (attendance_id,))

        if not cursor.fetchone():
            return "Attendance record not found.", 404

        if request.method == "POST":

            # GET AND CLEAN FORM VALUES
            staff_id = request.form.get("staff_id", "").strip()
            attendance_date = request.form.get("attendance_date", "").strip()
            shift_name = request.form.get("shift_name", "").strip()
            attendance_status = request.form.get("attendance_status", "").strip().upper()
            check_in = request.form.get("check_in", "").strip() or None
            check_out = request.form.get("check_out", "").strip() or None
            remarks = request.form.get("remarks", "").strip() or None

            # STAFF VALIDATION
            if not staff_id or not staff_id.isdigit():
                return validation_response("Please select a valid staff member.")

            # DATE VALIDATION
            if not attendance_date:
                return validation_response("Attendance date is required.")

            try:
                parsed_date = date.fromisoformat(attendance_date)
            except ValueError:
                return validation_response("Enter a valid attendance date.")

            if parsed_date > date.today():
                return validation_response("Attendance date cannot be in the future.")

            # SHIFT VALIDATION
            if not shift_name:
                return validation_response("Shift name is required.")

            if len(shift_name) > 50:
                return validation_response("Shift name must not exceed 50 characters.")

            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]*", shift_name):
                return validation_response("Enter a valid shift name.")

            # STATUS VALIDATION
            if not attendance_status:
                return validation_response("Attendance status is required.")

            if len(attendance_status) > 20:
                return validation_response("Attendance status must not exceed 20 characters.")

            if not re.fullmatch(r"[A-Z][A-Z _-]*", attendance_status):
                return validation_response("Enter a valid attendance status.")

            # TIME VALIDATION
            time_pattern = r"(?:[01]\d|2[0-3]):[0-5]\d"

            if check_in and not re.fullmatch(time_pattern, check_in):
                return validation_response("Enter a valid check-in time.")

            if check_out and not re.fullmatch(time_pattern, check_out):
                return validation_response("Enter a valid check-out time.")

            if check_in and check_out and check_out <= check_in:
                return validation_response("Check-out time must be later than check-in time.")

            # REMARKS VALIDATION
            if remarks and len(remarks) > 255:
                return validation_response("Remarks must not exceed 255 characters.")

            # VERIFY STAFF MEMBER EXISTS
            cursor.execute("""
                SELECT staff_id
                FROM Staff
                WHERE staff_id = %s
            """, (int(staff_id),))

            if not cursor.fetchone():
                return validation_response("Selected staff member does not exist.")

            # PREVENT DUPLICATE ATTENDANCE
            # Exclude the current record while checking
            cursor.execute("""
                SELECT attendance_id
                FROM StaffAttendance
                WHERE staff_id = %s
                AND attendance_date = %s
                AND shift_name = %s
                AND attendance_id != %s
            """, (
                int(staff_id),
                attendance_date,
                shift_name,
                attendance_id
            ))

            if cursor.fetchone():
                return validation_response(
                    "Attendance already exists for this employee, date and shift."
                )

            # UPDATE ATTENDANCE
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
                int(staff_id),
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

        # FETCH EXISTING ATTENDANCE RECORD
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

        # FETCH EMPLOYEES FOR DROPDOWN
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

        if "Duplicate entry" in str(error):
            return validation_response(
                "Attendance already exists for this employee, date and shift."
            )

        return safe_error("Unable to edit attendance", error)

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
        return safe_error("Unable to delete attendance", error)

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
        staff_name = request.form.get("staff_name", "").strip()
        outlet_id = request.form.get("outlet_id", "").strip()
        designation = request.form.get("designation", "").strip() or None
        phone = request.form.get("phone", "").strip() or None
        email = request.form.get("email", "").strip() or None
        joining_date = request.form.get("joining_date", "").strip() or None

        # STAFF NAME VALIDATION
        error = validate_text(staff_name, "Staff name", 150)
        if error:
            return validation_response(error)

        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,148}", staff_name):
            return validation_response(
                "Staff name must contain at least 2 characters and use only letters, spaces, dots, apostrophes or hyphens."
            )

        # OUTLET VALIDATION
        if not outlet_id.isdigit():
            return validation_response("Please select a valid outlet.")

        # DESIGNATION VALIDATION
        if designation and len(designation) > 100:
            return validation_response(
                "Designation must not exceed 100 characters."
            )

        if designation and not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9 &().,'/-]*", designation
        ):
            return validation_response("Enter a valid designation.")

        # PHONE VALIDATION: REQUIRED
        if not phone:
            return validation_response("Phone number is required.")

        if not re.fullmatch(r"[6-9][0-9]{9}", phone):
            return validation_response(
                "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8 or 9."
            )

        # EMAIL VALIDATION: REQUIRED
        if not email:
            return validation_response("Email address is required.")

        if len(email) > 100 or not validate_email(email):
            return validation_response("Enter a valid email address.")

        # JOINING DATE VALIDATION
        if joining_date:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", joining_date):
                return validation_response("Enter a valid joining date.")

            from datetime import date

            try:
                parsed_date = date.fromisoformat(joining_date)
            except ValueError:
                return validation_response("Enter a valid joining date.")

            if parsed_date > date.today():
                return validation_response(
                    "Joining date cannot be in the future."
                )

        connection = get_db_connection()
        cursor = connection.cursor()

        # Verify that the selected outlet exists
        cursor.execute(
            "SELECT outlet_id FROM Outlet WHERE outlet_id = %s",
            (outlet_id,)
        )

        if not cursor.fetchone():
            return validation_response("The selected outlet does not exist.")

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
        return safe_error("Unable to add staff", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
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

            staff_name = request.form.get("staff_name", "").strip()
            outlet_id = request.form.get("outlet_id", "").strip()
            designation = request.form.get("designation", "").strip() or None
            phone = request.form.get("phone", "").strip() or None
            email = request.form.get("email", "").strip() or None
            joining_date = request.form.get("joining_date", "").strip() or None

            # STAFF NAME VALIDATION
            error = validate_text(staff_name, "Staff name", 150)
            if error:
                return validation_response(error)

            if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,148}", staff_name):
                return validation_response("Enter a valid staff name.")

            # OUTLET VALIDATION
            if not outlet_id.isdigit():
                return validation_response("Please select a valid outlet.")

            # DESIGNATION VALIDATION
            if designation and len(designation) > 100:
                return validation_response(
                    "Designation must not exceed 100 characters."
                )

            if designation and not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9 &().,'/-]*", designation
            ):
                return validation_response("Enter a valid designation.")

            # PHONE VALIDATION: REQUIRED
            if not phone:
                return validation_response("Phone number is required.")

            if not re.fullmatch(r"[6-9][0-9]{9}", phone):
                return validation_response(
                    "Enter a valid 10-digit Indian mobile number starting with 6, 7, 8 or 9."
                )

            # EMAIL VALIDATION: REQUIRED
            if not email:
                return validation_response("Email address is required.")

            if len(email) > 100 or not validate_email(email):
                return validation_response("Enter a valid email address.")
            
            # JOINING DATE VALIDATION
            if joining_date:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", joining_date):
                    return validation_response("Enter a valid joining date.")

                from datetime import date

                try:
                    parsed_date = date.fromisoformat(joining_date)
                except ValueError:
                    return validation_response("Enter a valid joining date.")

                if parsed_date > date.today():
                    return validation_response(
                        "Joining date cannot be in the future."
                    )

            cursor.execute(
                "SELECT outlet_id FROM Outlet WHERE outlet_id = %s",
                (outlet_id,)
            )

            if not cursor.fetchone():
                return validation_response("The selected outlet does not exist.")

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
        return safe_error("Unable to edit staff", error)

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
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
        return safe_error("Unable to delete staff", error)

    finally:
        if cursor:
            cursor.close()

        if connection:
            connection.close()
