"""
MessMind accounts, security and audit (web layer)
==================================================

* Login / logout with PBKDF2 password hashes (werkzeug) and account lockout
  (fn_login_locked + sp_record_login_attempt in the database)
* Forced password change on first login
* User and role management (ADMIN only)
* Customer self-service app: see portal.py
* Audit log viewer (AuditLog table filled by the audit triggers)
"""

import json
import re
import secrets
from datetime import date

from flask import flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from core import (ROLES, app, call_proc, current_user, database_problem, db_cursor, public_error_message,
                  is_business_rule_error, safe_error, validation_response)

PASSWORD_RULE = "at least 8 characters with at least one letter and one number"
HASH_METHOD = "pbkdf2:sha256"


def password_problem(password):
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return f"Password must be {PASSWORD_RULE}."
    if len(password) > 128:
        return "Password must not exceed 128 characters."
    return None


def safe_next(target):
    """Only allow redirects to pages of this site."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


# ==========================================
# LOGIN / LOGOUT
# ==========================================

def _attempt_login(username, password, portal):
    """Returns (user, error_message)."""
    with db_cursor() as (connection, cursor):
        cursor.execute("SELECT fn_login_locked(%s) AS locked", (username,))
        if cursor.fetchone()["locked"]:
            return None, "Too many failed attempts. This account is locked for 15 minutes."

        cursor.execute("""
            SELECT user_id, username, password_hash, role, is_active, approval_status
            FROM AppUser WHERE username = %s
        """, (username,))
        user = cursor.fetchone()
        if not user and portal:
            # Customers may type their number with spaces, dashes or +91
            cursor.execute("""
                SELECT user_id, username, password_hash, role, is_active, approval_status
                FROM AppUser
                WHERE role = 'CUSTOMER' AND fn_phone_digits(username) = fn_phone_digits(%s)
                ORDER BY user_id LIMIT 1
            """, (username,))
            user = cursor.fetchone()

        password_ok = bool(user and check_password_hash(user["password_hash"], password))
        if password_ok and user["approval_status"] == "PENDING":
            call_proc(cursor, "sp_record_login_attempt", (username[:50], request.remote_addr, False))
            connection.commit()
            return None, ("Your account is waiting for approval by the administrator. "
                          "You can sign in once it is approved.")

        ok = bool(password_ok and user["is_active"])
        wrong_door = None
        # Only explained when the password was right, so nothing leaks to strangers
        if ok and portal and user["role"] != "CUSTOMER":
            ok, wrong_door = False, ("This is a staff account. Use Staff sign in "
                                     "(link below) instead of the customer portal.")
        if ok and not portal and user["role"] == "CUSTOMER":
            ok, wrong_door = False, ("This is a customer account. Use the Customer portal "
                                     "(link below) to sign in.")

        call_proc(cursor, "sp_record_login_attempt", (username[:50], request.remote_addr, ok))
        connection.commit()

    if wrong_door:
        return None, wrong_door
    if password_ok and not user["is_active"]:
        return None, "This account has been deactivated. Please contact the mess."
    if not ok:
        if portal:
            return None, ("Incorrect mobile number or password. New here, or never set a password? "
                          "Tap \"Create your account\" below first.")
        return None, "Incorrect username or password."
    return user, None


def _login_view(portal):
    if request.method == "GET":
        return render_template("login.html", portal=portal, next=request.args.get("next", ""))

    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    if not username or not password:
        return render_template("login.html", portal=portal, error="Enter your username and password.",
                               username=username), 400

    try:
        user, error = _attempt_login(username, password, portal)
    except Exception as exc:
        print("Login error:", repr(exc))
        return render_template("login.html", portal=portal, username=username,
                               error=database_problem(exc)), 503

    if error:
        return render_template("login.html", portal=portal, error=error, username=username), 401

    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["csrf_token"] = secrets.token_urlsafe(32)

    if portal:
        return redirect(url_for("customer_portal"))
    return redirect(safe_next(request.form.get("next")) or url_for("home"))


@app.route("/login", methods=["GET", "POST"])
def login():
    return _login_view(portal=False)


@app.route("/portal/login", methods=["GET", "POST"])
def portal_login():
    return _login_view(portal=True)


@app.route("/logout", methods=["POST"])
def logout():
    was_customer = (current_user() or {}).get("role") == "CUSTOMER"
    session.clear()
    return redirect(url_for("portal_login" if was_customer else "login"))


@app.route("/account/password", methods=["GET", "POST"])
def change_password():
    user = current_user()
    is_customer = user["role"] == "CUSTOMER"
    template = "portal/change_password.html" if is_customer else "change_password.html"

    def fail(message):
        if is_customer:
            return render_template(template, tab="profile", error=message,
                                   forced=bool(user["must_change_password"]),
                                   password_rule=PASSWORD_RULE), 400
        return validation_response(message)

    if request.method == "GET":
        return render_template(template, tab="profile", forced=bool(user["must_change_password"]),
                               password_rule=PASSWORD_RULE)

    current = request.form.get("current_password") or ""
    new = request.form.get("new_password") or ""
    confirm = request.form.get("confirm_password") or ""

    problem = password_problem(new)
    if problem:
        return fail(problem)
    if new != confirm:
        return fail("The new passwords do not match.")
    if new == current:
        return fail("Choose a password different from the current one.")

    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("SELECT password_hash FROM AppUser WHERE user_id = %s", (user["user_id"],))
            if not check_password_hash(cursor.fetchone()["password_hash"], current):
                return fail("The current password is not correct.")
            cursor.execute("""
                UPDATE AppUser SET password_hash = %s, must_change_password = FALSE WHERE user_id = %s
            """, (generate_password_hash(new, method=HASH_METHOD), user["user_id"]))
            connection.commit()
    except Exception as error:
        return safe_error("Unable to change the password", error)

    flash("Your password has been changed.", "success")
    return redirect(url_for("portal_profile" if is_customer else "home"))


# ==========================================
# SELF REGISTRATION (users create their own password)
# ==========================================

def _outlets():
    with db_cursor() as (_, cursor):
        cursor.execute("""
            SELECT o.outlet_id, o.outlet_name, org.organization_name
            FROM Outlet o JOIN Organization org ON org.organization_id = o.organization_id
            ORDER BY org.organization_name, o.outlet_name
        """)
        return cursor.fetchall()


def _register_view(portal):
    form = request.form if request.method == "POST" else {}
    try:
        outlets = _outlets()
    except Exception as exc:
        print("Register page error:", repr(exc))
        return render_template("login.html", portal=portal, error=database_problem(exc)), 503

    def page(error=None, status=200):
        return render_template("register.html", portal=portal, outlets=outlets, form=form,
                               error=error, password_rule=PASSWORD_RULE), status

    if request.method == "GET":
        return page()

    full_name = (form.get("full_name") or "").strip()
    password = form.get("password") or ""
    confirm = form.get("confirm_password") or ""
    outlet_id = (form.get("outlet_id") or "").strip()

    if not full_name or len(full_name) > 150:
        return page("Enter your full name (maximum 150 characters).", 400)
    problem = password_problem(password)
    if problem:
        return page(problem, 400)
    if password != confirm:
        return page("The two passwords do not match.", 400)
    if outlet_id and not outlet_id.isdigit():
        return page("Select a valid outlet.", 400)

    password_hash = generate_password_hash(password, method=HASH_METHOD)
    try:
        with db_cursor() as (connection, cursor):
            if portal:
                result = call_proc(cursor, "sp_register_customer_account",
                                   (form.get("phone") or "", full_name, password_hash,
                                    int(outlet_id) if outlet_id else None))
            else:
                result = call_proc(cursor, "sp_request_staff_account",
                                   ((form.get("username") or "").strip(), full_name, password_hash,
                                    (form.get("role") or "STAFF"), int(outlet_id) if outlet_id else None))
            connection.commit()
    except Exception as exc:
        if getattr(exc, "errno", None) == 1644:
            return page(public_error_message(exc), 400)
        print("Registration error:", repr(exc))
        return page(database_problem(exc), 503)

    row = (result[-1][0] if result and result[-1] else None) or {}
    status, username = row.get("status"), row.get("username")
    if status == "ACTIVE":
        flash(f"Your account is ready. Sign in with {username} and the password you just chose.", "success")
    else:
        flash("Request sent. The administrator will approve your account - "
              f"then sign in with {username} and your password.", "success")
    return redirect(url_for("portal_login" if portal else "login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    return _register_view(portal=False)


@app.route("/portal/register", methods=["GET", "POST"])
def portal_register():
    return _register_view(portal=True)


@app.route("/admin/users/<int:user_id>/approve", methods=["POST"])
def approve_user(user_id):
    try:
        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_approve_account", (user_id, request.form.get("role") or None))
            connection.commit()
        flash("Account approved. The user can sign in now.")
        return redirect(url_for("manage_users"))
    except Exception as error:
        return safe_error("Unable to approve the account", error)


@app.route("/admin/users/<int:user_id>/reject", methods=["POST"])
def reject_user(user_id):
    try:
        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_reject_account", (user_id,))
            connection.commit()
        flash("Sign-up request rejected and removed.")
        return redirect(url_for("manage_users"))
    except Exception as error:
        return safe_error("Unable to reject the account", error)


# ==========================================
# USER AND ROLE MANAGEMENT (ADMIN)
# ==========================================

@app.route("/admin/users")
def manage_users():
    try:
        with db_cursor() as (_, cursor):
            cursor.execute("""
                SELECT u.user_id, u.username, u.full_name, u.role, u.is_active, u.must_change_password,
                       u.last_login, u.created_at, o.outlet_name, c.customer_name, c.phone AS customer_phone
                FROM AppUser u
                LEFT JOIN Outlet o ON u.outlet_id = o.outlet_id
                LEFT JOIN Customer c ON u.customer_id = c.customer_id
                WHERE u.approval_status = 'APPROVED'
                ORDER BY FIELD(u.role, 'ADMIN', 'MANAGER', 'STAFF', 'CUSTOMER'), u.username
            """)
            users = cursor.fetchall()
            cursor.execute("SELECT * FROM vw_pending_accounts ORDER BY created_at")
            pending = cursor.fetchall()
            cursor.execute("SELECT outlet_id, outlet_name FROM Outlet ORDER BY outlet_name")
            outlets = cursor.fetchall()
            cursor.execute("""
                SELECT c.customer_id, c.customer_name, c.phone, o.outlet_name
                FROM Customer c JOIN Outlet o ON o.outlet_id = c.outlet_id
                WHERE NOT EXISTS (SELECT 1 FROM AppUser u WHERE u.customer_id = c.customer_id)
                ORDER BY o.outlet_name, c.customer_name
            """)
            customers = cursor.fetchall()
            cursor.execute("""
                SELECT username, ip_address, was_successful, attempted_at
                FROM LoginAttempt ORDER BY attempted_at DESC LIMIT 15
            """)
            attempts = cursor.fetchall()
        return render_template("users.html", users=users, pending=pending, outlets=outlets, customers=customers,
                               attempts=attempts, roles=ROLES, password_rule=PASSWORD_RULE,
                               new_password=session.pop("new_password_notice", None))
    except Exception as error:
        return safe_error("Unable to load users", error)


@app.route("/admin/users/add", methods=["POST"])
def add_user():
    role = (request.form.get("role") or "").upper()
    full_name = (request.form.get("full_name") or "").strip()
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    outlet_id = (request.form.get("outlet_id") or "").strip()
    customer_id = (request.form.get("customer_id") or "").strip()

    if role not in ROLES:
        return validation_response("Select a valid role.")
    if role != "CUSTOMER":
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,50}", username):
            return validation_response("Username must be 3-50 characters: letters, numbers, dot, dash or underscore.")
        if not full_name or len(full_name) > 150:
            return validation_response("Full name is required (maximum 150 characters).")
    elif not customer_id.isdigit():
        return validation_response("Select the customer who will use the portal.")
    problem = password_problem(password)
    if problem:
        return validation_response(problem)
    if outlet_id and not outlet_id.isdigit():
        return validation_response("Select a valid outlet.")

    try:
        with db_cursor() as (connection, cursor):
            if role == "CUSTOMER":
                cursor.execute("SELECT customer_name, phone, outlet_id FROM Customer WHERE customer_id = %s",
                               (int(customer_id),))
                customer = cursor.fetchone()
                if not customer:
                    return validation_response("Selected customer does not exist.")
                if not customer["phone"]:
                    return validation_response("This customer has no phone number. Add one first; "
                                               "customers sign in with their phone number.")
                username, full_name = customer["phone"], customer["customer_name"]
                outlet_id = str(customer["outlet_id"])

            cursor.execute("SELECT 1 FROM AppUser WHERE username = %s", (username,))
            if cursor.fetchone():
                return validation_response("This username is already taken.")

            cursor.execute("""
                INSERT INTO AppUser (username, password_hash, full_name, role, outlet_id, customer_id,
                                     must_change_password)
                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
            """, (username, generate_password_hash(password, method=HASH_METHOD), full_name, role,
                  int(outlet_id) if outlet_id else None, int(customer_id) if role == "CUSTOMER" else None))
            connection.commit()
        flash(f"User '{username}' created. They must change the password at first login.")
        return redirect(url_for("manage_users"))
    except Exception as error:
        return safe_error("Unable to create the user", error)


@app.route("/admin/users/<int:user_id>/toggle", methods=["POST"])
def toggle_user(user_id):
    if user_id == current_user()["user_id"]:
        return validation_response("You cannot deactivate your own account.")
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("""
                SELECT COUNT(*) AS admins FROM AppUser
                WHERE role = 'ADMIN' AND is_active = TRUE AND user_id <> %s
            """, (user_id,))
            other_admins = cursor.fetchone()["admins"]
            cursor.execute("SELECT role, is_active FROM AppUser WHERE user_id = %s", (user_id,))
            target = cursor.fetchone()
            if not target:
                return validation_response("User not found.")
            if target["role"] == "ADMIN" and target["is_active"] and other_admins == 0:
                return validation_response("At least one active administrator is required.")
            cursor.execute("UPDATE AppUser SET is_active = NOT is_active WHERE user_id = %s", (user_id,))
            connection.commit()
        return redirect(url_for("manage_users"))
    except Exception as error:
        return safe_error("Unable to update the user", error)


@app.route("/admin/users/<int:user_id>/reset-password", methods=["POST"])
def reset_user_password(user_id):
    temporary = "Mm" + secrets.token_urlsafe(6) + "7"
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("""
                UPDATE AppUser SET password_hash = %s, must_change_password = TRUE WHERE user_id = %s
            """, (generate_password_hash(temporary, method=HASH_METHOD), user_id))
            if cursor.rowcount == 0:
                return validation_response("User not found.")
            cursor.execute("SELECT username FROM AppUser WHERE user_id = %s", (user_id,))
            username = cursor.fetchone()["username"]
            connection.commit()
        session["new_password_notice"] = {"username": username, "password": temporary}
        return redirect(url_for("manage_users"))
    except Exception as error:
        return safe_error("Unable to reset the password", error)


# ==========================================
# AUDIT LOG (ADMIN)
# ==========================================

AUDIT_PAGE_SIZE = 50


def _changes(row):
    """List of (field, old, new) for display."""
    old = json.loads(row["old_data"]) if row["old_data"] else {}
    new = json.loads(row["new_data"]) if row["new_data"] else {}
    fields = list(new.keys() or old.keys())
    if row["action"] == "UPDATE":
        return [(f, old.get(f), new.get(f)) for f in fields if old.get(f) != new.get(f)]
    source = new if row["action"] == "INSERT" else old
    return [(f, None, source.get(f)) if row["action"] == "INSERT" else (f, source.get(f), None)
            for f in fields if source.get(f) is not None]


@app.route("/admin/audit-log")
def audit_log():
    table = (request.args.get("table") or "").strip()
    action = (request.args.get("action") or "").upper()
    who = (request.args.get("user") or "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    try:
        start = date.fromisoformat(request.args.get("start_date") or "")
    except ValueError:
        start = None
    try:
        end = date.fromisoformat(request.args.get("end_date") or "")
    except ValueError:
        end = None

    conditions, params = [], []
    if table:
        conditions.append("table_name = %s")
        params.append(table)
    if action in ("INSERT", "UPDATE", "DELETE"):
        conditions.append("action = %s")
        params.append(action)
    if who:
        conditions.append("changed_by LIKE %s")
        params.append(f"%{who}%")
    if start:
        conditions.append("changed_at >= %s")
        params.append(start)
    if end:
        conditions.append("changed_at < %s + INTERVAL 1 DAY")
        params.append(end)
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    try:
        with db_cursor() as (_, cursor):
            cursor.execute(f"SELECT COUNT(*) AS total FROM vw_audit_log {where}", tuple(params))
            total = cursor.fetchone()["total"]
            cursor.execute(f"""
                SELECT * FROM vw_audit_log {where}
                ORDER BY audit_id DESC LIMIT %s OFFSET %s
            """, tuple(params) + (AUDIT_PAGE_SIZE, (page - 1) * AUDIT_PAGE_SIZE))
            rows = cursor.fetchall()
            cursor.execute("SELECT DISTINCT table_name FROM AuditLog ORDER BY table_name")
            tables = [r["table_name"] for r in cursor.fetchall()]

        for r in rows:
            r["changes"] = _changes(r)
        pages = max(1, -(-total // AUDIT_PAGE_SIZE))
        return render_template("audit_log.html", rows=rows, total=total, page=min(page, pages), pages=pages,
                               tables=tables, filters={"table": table, "action": action, "user": who,
                                                       "start_date": start.isoformat() if start else "",
                                                       "end_date": end.isoformat() if end else ""},
                               today=date.today().isoformat())
    except Exception as error:
        return safe_error("Unable to load the audit log", error)
