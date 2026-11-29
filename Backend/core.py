"""
MessMind core
=============

Shared foundation of the web application:

* the Flask app and its configuration (read from .env)
* validation helpers and the validation popup used by every form
* safe error handling (database details are never shown to users)
* helpers to call stored procedures
* authentication, role-based permissions and CSRF protection
* security headers and error pages

Route modules import `app` from here and register their routes on it.
"""

import html
import os
import re
import secrets
import socket
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

from db import get_db_connection, load_settings

load_settings()

app = Flask(__name__)


# ==========================================
# CONFIGURATION
# ==========================================

def _load_secret_key():
    """SECRET_KEY from .env; otherwise a key saved once in Backend/.secret_key,
    so restarting the app does not log everyone out or expire open forms."""
    value = (os.getenv("SECRET_KEY") or "").strip()
    if value and value != "change-this-to-a-long-random-value":
        return value
    key_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".secret_key")
    try:
        with open(key_file, encoding="utf-8") as handle:
            saved = handle.read().strip()
        if saved:
            return saved
    except OSError:
        pass
    value = secrets.token_hex(32)
    try:
        with open(key_file, "w", encoding="utf-8") as handle:
            handle.write(value)
    except OSError:
        print("WARNING: SECRET_KEY is not set in .env - using a temporary key.")
    return value


_secret = _load_secret_key()

app.config.update(
    SECRET_KEY=_secret,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

DEBUG_MODE = os.getenv("FLASK_DEBUG", "0") == "1"

if os.getenv("TRUST_PROXY", "0") == "1":
    # Running behind a tunnel or hosting proxy (start_public.py, PythonAnywhere):
    # use the visitor's real IP and https scheme from the proxy headers.
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


# ==========================================
# VALIDATION HELPERS (unchanged from the original app.py)
# ==========================================

def validate_email(value):
    """Return True when an email address has a basic valid format."""
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value or ""))


def validate_phone(value):
    """Allow common international phone formats with 7 to 15 digits."""
    if not value or len(value) > 20:
        return False

    if not re.fullmatch(r"[+0-9() .-]+", value):
        return False

    digits = re.sub(r"\D", "", value)
    return 7 <= len(digits) <= 15


def validate_text(value, label, maximum, required=True):
    value = (value or "").strip()

    if required and not value:
        return f"{label} is required."

    if len(value) > maximum:
        return f"{label} must not exceed {maximum} characters."

    return None


def validation_response(message):
    """Show validation errors in a centered popup-style dialog."""
    safe_message = html.escape(str(message))

    return (f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MessMind | Check Your Details</title>
    <style>
        * {{ box-sizing: border-box; }}

        body {{
            margin: 0;
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 20px;
            background: rgba(17, 24, 39, 0.72);
            font-family: Arial, sans-serif;
        }}

        .popup {{
            width: min(100%, 440px);
            background: #fff;
            border-radius: 16px;
            padding: 30px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.28);
            animation: popupIn 0.18s ease-out;
        }}

        .popup-icon {{
            width: 58px;
            height: 58px;
            margin: 0 auto 16px;
            display: grid;
            place-items: center;
            border-radius: 50%;
            background: #fff1f0;
            color: #dc3545;
            font-size: 30px;
            font-weight: 700;
        }}

        h2 {{
            margin: 0 0 10px;
            color: #1f2937;
            font-size: 22px;
        }}

        p {{
            margin: 0 0 24px;
            color: #5b6472;
            line-height: 1.55;
        }}

        .back-button {{
            display: inline-block;
            border: 0;
            border-radius: 8px;
            padding: 11px 22px;
            background: #176b52;
            color: #fff;
            font-size: 15px;
            font-weight: 600;
            text-decoration: none;
            cursor: pointer;
        }}

        .back-button:hover {{
            background: #125640;
        }}

        @keyframes popupIn {{
            from {{
                opacity: 0;
                transform: translateY(8px) scale(.98);
            }}
            to {{
                opacity: 1;
                transform: translateY(0) scale(1);
            }}
        }}
    </style>
</head>

<body>
    <main class="popup" role="alertdialog"
        aria-modal="true" aria-labelledby="popup-title">

        <div class="popup-icon" aria-hidden="true">!</div>

        <h2 id="popup-title">Please check your details</h2>

        <p>{safe_message}</p>

        <button class="back-button" type="button"
                onclick="history.back()">
            Go back and correct
        </button>

    </main>
</body>
</html>''', 400)


# ==========================================
# SAFE ERRORS
# ==========================================

# MySQL errors the user can fix: friendly messages instead of an error page
USER_FIXABLE_ERRORS = {
    1062: "This record already exists.",
    1406: "One of the values is too long.",
    1451: "This record is used by other records and cannot be deleted.",
    1452: "A selected related record does not exist.",
    3819: "One of the values is not allowed (for example a negative quantity or price).",
}


def database_problem(error):
    """Plain-language reason why the database could not be used."""
    errno = getattr(error, "errno", None)
    if errno in (2002, 2003, 2005, 2006, 2013):
        return "MessMind cannot connect to MySQL. Check that the MySQL server is running and DB_HOST / DB_PORT in .env."
    if errno == 1045:
        return "MySQL refused the login. Check DB_USER and DB_PASSWORD in .env."
    if errno == 1049:
        return "The database in DB_NAME (.env) does not exist. Run:  python setup_database.py --demo"
    if errno in (1146, 1305, 1356):
        return ("The database is missing the new MessMind tables or procedures. "
                "Run:  python setup_database.py --upgrade   (keeps your data)")
    if errno == 1044 or errno == 1142 or errno == 1370:
        return "The MySQL account in .env does not have enough permissions on this database."
    return f"Database error {errno or ''}: see the terminal running app.py for details."


def is_business_rule_error(error):
    """True for SIGNAL errors from triggers / procedures and constraint violations."""
    return getattr(error, "errno", None) in (1644, *USER_FIXABLE_ERRORS)


def public_error_message(error):
    """Message that is safe to show to a user."""
    errno = getattr(error, "errno", None)
    if errno == 1644:
        return getattr(error, "msg", None) or "The request was not allowed."
    if errno in USER_FIXABLE_ERRORS:
        return USER_FIXABLE_ERRORS[errno]
    return "Something went wrong. Please try again or contact the administrator."


def safe_error(context, error):
    """
    Log the real error in the terminal and show a safe message to the user.
    Business-rule errors from the database (for example "Insufficient ingredient
    stock!") are shown in the validation popup because the user can fix them.
    """
    print(f"{context}:", repr(error))
    if is_business_rule_error(error):
        return validation_response(public_error_message(error))
    return render_template("error.html", code=500,
                           title="Something went wrong",
                           message=f"{context}. The details were written to the server log."), 500


# ==========================================
# DATABASE HELPERS
# ==========================================

@contextmanager
def db_cursor(dictionary=True):
    """Open a connection and cursor and always close both."""
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=dictionary)
    try:
        yield connection, cursor
    finally:
        try:
            cursor.close()
        finally:
            if connection.is_connected():
                connection.close()


def _clean_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, timedelta):  # MySQL TIME columns
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value



def _stored_results(cursor):
    """Result sets of the last CALL (works with old and new mysql-connector versions)."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        results = cursor.stored_results
        return list(results() if callable(results) else results)


def call_proc(cursor, name, args=()):
    """
    Call a stored procedure and return all its result sets as lists of dicts.
    DECIMAL values become floats and TIME values become "HH:MM" strings.
    """
    cursor.callproc(name, list(args))
    results = []
    for result in _stored_results(cursor):
        columns = [d[0] for d in result.description] if result.description else []
        rows = []
        for row in result.fetchall():
            data = row if isinstance(row, dict) else dict(zip(columns, row))
            rows.append({k: _clean_value(v) for k, v in data.items()})
        results.append(rows)
    return results


# ==========================================
# PAGINATION
# ==========================================

PAGE_SIZE = 25


def paginate(total, page, size=PAGE_SIZE):
    """Pagination details for templates/_pagination.html."""
    pages = max(1, -(-int(total) // size))
    page = min(max(1, page or 1), pages)
    window = []
    for p in range(1, pages + 1):
        if p in (1, pages) or abs(p - page) <= 2:
            window.append(p)
        elif window and window[-1] is not None:
            window.append(None)
    return {"page": page, "pages": pages, "total": int(total), "size": size,
            "offset": (page - 1) * size, "first": (page - 1) * size + 1 if total else 0,
            "last": min(page * size, int(total)), "window": window}


def search_term():
    """Search text from the query string (max 100 characters)."""
    return (request.args.get("q") or "").strip()[:100]


# ==========================================
# AUTHENTICATION AND ROLES
# ==========================================

ROLES = ("ADMIN", "MANAGER", "STAFF", "CUSTOMER")

# Pages anyone can open
PUBLIC_ENDPOINTS = {
    "static", "login", "public_feedback", "portal_login", "register", "portal_register",
    "service_worker",
}

# Endpoints only an ADMIN may use
ADMIN_ONLY_ENDPOINTS = {
    "manage_users", "add_user", "toggle_user", "reset_user_password", "approve_user", "reject_user",
    "audit_log", "add_organization", "edit_organization", "delete_organization",
    "delete_outlet", "export_audit_log",
}

# Endpoints a STAFF user may use (everything else is refused)
STAFF_ENDPOINTS = {
    "home", "logout", "change_password",
    "orders", "add_order", "view_order", "edit_order", "add_order_customer",
    "customers", "add_customer",
    "staff_attendance", "add_staff_attendance", "edit_staff_attendance",
    "meal_sessions", "menus", "menu_items", "inventory", "food_waste", "feedback",
    "operational_checklist", "toggle_checklist_task",
    "notifications", "notification_feed", "open_notification",
    "mark_notification", "mark_all_notifications",
    "qr_feedback", "meal_preparation_planner", "meal_demand_predictor", "insights_hub",
}

# Endpoints a CUSTOMER (portal) user may use
CUSTOMER_ENDPOINTS = {
    "customer_portal", "customer_portal_feedback", "logout", "change_password",
    "portal_menu", "portal_place_order", "portal_orders", "portal_order_detail", "portal_order_status",
    "portal_cancel_order", "portal_pay", "portal_reviews", "portal_profile",
}


def current_user():
    return g.get("user")


def has_access(endpoint, role=None):
    """Role-based permission check used by the request guard and the templates."""
    role = role or (current_user() or {}).get("role")
    if endpoint in PUBLIC_ENDPOINTS:
        return True
    if role == "ADMIN":
        return True
    if role == "MANAGER":
        return endpoint not in ADMIN_ONLY_ENDPOINTS
    if role == "STAFF":
        return endpoint in STAFF_ENDPOINTS
    if role == "CUSTOMER":
        return endpoint in CUSTOMER_ENDPOINTS
    return False


def load_user(user_id):
    with db_cursor() as (_, cursor):
        cursor.execute("""
            SELECT user_id, username, full_name, role, outlet_id, customer_id,
                   is_active, must_change_password
            FROM AppUser
            WHERE user_id = %s
        """, (user_id,))
        return cursor.fetchone()


PUBLIC_URL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".public_url")
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _lan_ip():
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))   # no packet is sent
        return probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()


def public_base_url():
    """
    Address that a PHONE can open (used in QR codes and shared links).
    Returns (base_url, reachable_from_phones).

    1. PUBLIC_BASE_URL in .env           (hosted, e.g. https://name.pythonanywhere.com)
    2. the link opened by start_public.py (Cloudflare tunnel, any network)
    3. the address the browser is using, unless that is 127.0.0.1/localhost
    4. this computer's Wi-Fi address when APP_HOST=0.0.0.0 (same Wi-Fi only)
    """
    configured = (os.getenv("PUBLIC_BASE_URL") or "").strip().rstrip("/")
    if configured:
        return configured, True

    try:
        with open(PUBLIC_URL_FILE, encoding="utf-8") as handle:
            tunnel = handle.read().strip().rstrip("/")
        if tunnel.startswith("https://"):
            return tunnel, True
    except OSError:
        pass

    current = request.host_url.rstrip("/")
    if request.host.rsplit(":", 1)[0] not in LOCAL_HOSTS:
        return current, True

    if os.getenv("APP_HOST", "127.0.0.1").strip() == "0.0.0.0":
        lan = _lan_ip()
        if lan:
            port = request.host.rsplit(":", 1)[1] if ":" in request.host else os.getenv("APP_PORT", "5000")
            return f"http://{lan}:{port}", True

    return current, False


def public_url_for(endpoint, **values):
    """url_for() with the phone-reachable base address."""
    base, reachable = public_base_url()
    return base + url_for(endpoint, **values), reachable


def _expired_form_redirect():
    """A stale form (page reloaded after a POST, opened before a restart or
    before signing in again) is not processed. Instead of an error page the
    browser is sent back to a normal GET of the page, with a fresh form."""
    if request.endpoint == "logout":
        session.clear()
        return redirect(url_for("login"))

    target = None
    rule = request.url_rule
    if rule is not None and "GET" in (rule.methods or ()):
        target = request.full_path.rstrip("?")
    else:
        referrer = request.referrer or ""
        if referrer.startswith(request.host_url):
            target = referrer[len(request.host_url) - 1:]
    if not target:
        target = url_for("home") if session.get("user_id") else url_for("login")

    flash("That form had expired, so nothing was saved. The page has been reloaded - please try again.",
          "warning")
    return redirect(target, code=303)


@app.before_request
def security_guard():
    """Runs before every request: CSRF check, login check and role check."""
    endpoint = request.endpoint or ""

    # CSRF protection for every state-changing request
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
        expected = session.get("csrf_token")
        if not expected or not sent or not secrets.compare_digest(sent, expected):
            return _expired_form_redirect()

    if endpoint in PUBLIC_ENDPOINTS:
        return None

    user_id = session.get("user_id")
    user = None
    if user_id:
        try:
            user = load_user(user_id)
        except Exception as error:  # database not reachable
            print("Load user error:", repr(error))
            return render_template("error.html", code=503, title="Database problem",
                                   message=database_problem(error)), 503

    if not user or not user["is_active"]:
        session.pop("user_id", None)
        if endpoint == "notification_feed":
            return jsonify({"unread": 0, "latest": [], "login": True}), 401
        if request.path.startswith("/portal"):
            return redirect(url_for("portal_login"))
        return redirect(url_for("login", next=request.full_path if request.method == "GET" else None))

    g.user = user

    if user["must_change_password"] and endpoint not in ("change_password", "logout"):
        return redirect(url_for("change_password"))

    if not has_access(endpoint, user["role"]):
        if user["role"] == "CUSTOMER":
            return redirect(url_for("customer_portal"))
        return render_template("error.html", code=403, title="Access denied",
                               message="Your role does not have permission to open this page."), 403

    return None


def role_required(*roles):
    """Extra decorator for routes that must be limited to specific roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user or user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@app.context_processor
def template_helpers():
    return {
        "csrf_token": csrf_token,
        "current_user": current_user(),
        "can": has_access,
    }


@app.after_request
def security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


# ==========================================
# ERROR PAGES
# ==========================================

@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, title="Access denied",
                           message="Your role does not have permission to open this page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, title="Page not found",
                           message="The page you are looking for does not exist."), 404


@app.errorhandler(405)
def method_not_allowed(_error):
    return render_template("error.html", code=405, title="Not allowed",
                           message="This action cannot be performed this way."), 405


@app.errorhandler(500)
def server_error(_error):
    return render_template("error.html", code=500, title="Something went wrong",
                           message="An unexpected error occurred. The details were written to the server log."), 500
