"""
MessMind - Smart Food Service and Mess Management System
=========================================================

Entry point of the web application.

    python app.py          development server (this computer only)
    APP_HOST=0.0.0.0       in .env makes it reachable from phones on the same Wi-Fi;
                           the phone address is printed when the app starts

Structure
---------
core.py           Flask app, configuration, security (login, roles, CSRF), helpers
db.py             MySQL connection (settings from ../.env)
routes/           core management modules (one file per area)
insights.py       Smart Insights pages  -> stored procedures in "3. Procedures"
operations.py     notifications, checklist, QR feedback, efficiency index
auth.py           login, users and roles, customer portal, audit log
exports.py        Excel / CSV / PDF exports of SQL views and procedures
"""

from core import DEBUG_MODE, app

# Importing a module registers its routes on the shared app.
import routes.dashboard      # noqa: E402,F401  Dashboard, analytics, reports, waste-to-money
import routes.inventory      # noqa: E402,F401  Inventory, suppliers, feedback, food waste, menu advisor
import routes.organizations  # noqa: E402,F401  Organizations and outlets
import routes.customers      # noqa: E402,F401  Customers
import routes.staff          # noqa: E402,F401  Staff and attendance
import routes.menus          # noqa: E402,F401  Meal types, menus, menu items, meal sessions
import routes.orders         # noqa: E402,F401  Orders
import insights              # noqa: E402,F401  Smart Insights
import operations            # noqa: E402,F401  Notifications, checklist, QR feedback, efficiency index
import auth                  # noqa: E402,F401  Login, sign-up, users, audit log
import portal                # noqa: E402,F401  Customer app: menu, orders, demo payment, reviews
import exports               # noqa: E402,F401  Export Center


# ==========================================
# RUN APPLICATION
# ==========================================

def _lan_address():
    """This computer's address on the Wi-Fi / LAN (what a phone should open)."""
    import socket
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))   # no packet is sent; just picks the LAN interface
        return probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()


if __name__ == "__main__":
    import os

    host = os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("APP_PORT", "5000") or 5000)

    print(f"\n  On this computer:  http://127.0.0.1:{port}")
    if os.getenv("MESSMIND_TUNNEL") == "1":
        pass  # start_public.py prints the public link itself
    elif host == "0.0.0.0":
        lan = _lan_address()
        if lan:
            print(f"  On your phone:     http://{lan}:{port}   (phone must be on the same Wi-Fi)")
    else:
        print("  Phone access is off. Set APP_HOST=0.0.0.0 in .env to open it from a phone.")
    print()

    app.run(host=host, port=port, debug=DEBUG_MODE)
