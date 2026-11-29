"""
MessMind operations (web layer)
===============================

| Page                         | Database objects used                                   |
|------------------------------|---------------------------------------------------------|
| Live Notification Center     | Notification table, sp_generate_notifications (+ event) |
| Smart Operational Checklist  | ChecklistTask, ChecklistCompletion, sp_checklist_auto_tasks, sp_toggle_checklist_task |
| QR Feedback System           | sp_submit_public_feedback (validation + rate limit)     |
| MessMind Efficiency Index    | sp_efficiency_index                                     |
| Smart Insights Hub           | links to every feature                                  |
"""

import re
import time
from datetime import date, timedelta

from flask import jsonify, redirect, render_template, request, url_for

from core import (app, call_proc, db_cursor, is_business_rule_error, public_error_message, public_url_for, safe_error,
                  validation_response)
from insights import WEEKDAYS, get_outlets, grade_color, grade_for, period_from_request, selected_outlet_id


# ==========================================
# 1. LIVE NOTIFICATION CENTER
# ==========================================

NOTIFICATION_CATEGORIES = ["INVENTORY", "WASTE", "STAFF", "FEEDBACK", "PURCHASE", "SESSION", "ANOMALY"]
_last_sync = 0.0
SYNC_INTERVAL_SECONDS = 60


def sync_notifications(connection, cursor, force=False):
    """Run sp_generate_notifications at most once a minute (the event also runs it)."""
    global _last_sync
    if not force and time.time() - _last_sync < SYNC_INTERVAL_SECONDS:
        return 0
    created = call_proc(cursor, "sp_generate_notifications")[0][0]["created"]
    connection.commit()
    _last_sync = time.time()
    return created


@app.route("/notifications")
def notifications():
    try:
        status = request.args.get("status", "all")
        status = status if status in ("all", "unread", "read") else "all"
        category = (request.args.get("category") or "").upper()
        category = category if category in NOTIFICATION_CATEGORIES else ""
        severity = (request.args.get("severity") or "").upper()
        severity = severity if severity in ("CRITICAL", "WARNING", "INFO") else ""

        with db_cursor() as (connection, cursor):
            sync_notifications(connection, cursor, force=True)

            conditions, params = [], []
            if status == "unread":
                conditions.append("n.is_read = FALSE")
            elif status == "read":
                conditions.append("n.is_read = TRUE")
            if category:
                conditions.append("n.category = %s")
                params.append(category)
            if severity:
                conditions.append("n.severity = %s")
                params.append(severity)
            where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

            cursor.execute(f"""
                SELECT n.*, o.outlet_name
                FROM Notification n
                LEFT JOIN Outlet o ON n.outlet_id = o.outlet_id
                {where}
                ORDER BY n.is_read ASC, n.created_at DESC, n.notification_id DESC
                LIMIT 300
            """, tuple(params))
            items = cursor.fetchall()

            cursor.execute("""
                SELECT category, COUNT(*) AS total, SUM(is_read = FALSE) AS unread
                FROM Notification GROUP BY category
            """)
            counts = {r["category"]: {"total": int(r["total"]), "unread": int(r["unread"] or 0)}
                      for r in cursor.fetchall()}

        return render_template(
            "notifications.html",
            items=items, counts=counts, categories=NOTIFICATION_CATEGORIES,
            status=status, category=category, severity=severity,
            total_unread=sum(c["unread"] for c in counts.values()),
            total=sum(c["total"] for c in counts.values()),
        )
    except Exception as error:
        return safe_error("Unable to load the Notification Center", error)


def _back_to_notifications():
    target = request.form.get("next") or ""
    return redirect(target if target.startswith("/") and not target.startswith("//")
                    else url_for("notifications"))


@app.route("/notifications/<int:notification_id>/mark", methods=["POST"])
def mark_notification(notification_id):
    try:
        action = request.form.get("action", "read")
        statements = {
            "unread": "UPDATE Notification SET is_read = FALSE, read_at = NULL WHERE notification_id = %s",
            "delete": "DELETE FROM Notification WHERE notification_id = %s",
            "read": "UPDATE Notification SET is_read = TRUE, read_at = NOW() WHERE notification_id = %s",
        }
        with db_cursor() as (connection, cursor):
            cursor.execute(statements.get(action, statements["read"]), (notification_id,))
            connection.commit()
        return _back_to_notifications()
    except Exception as error:
        return safe_error("Unable to update the notification", error)


@app.route("/notifications/<int:notification_id>/open")
def open_notification(notification_id):
    """Mark a notification as read and open its linked page."""
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("SELECT link FROM Notification WHERE notification_id = %s", (notification_id,))
            row = cursor.fetchone()
            cursor.execute("UPDATE Notification SET is_read = TRUE, read_at = NOW() WHERE notification_id = %s",
                           (notification_id,))
            connection.commit()
        link = row["link"] if row and row["link"] and row["link"].startswith("/") and not row["link"].startswith("//") \
            else url_for("notifications")
        return redirect(link)
    except Exception as error:
        return safe_error("Unable to open the notification", error)


@app.route("/notifications/mark-all", methods=["POST"])
def mark_all_notifications():
    try:
        with db_cursor() as (connection, cursor):
            if request.form.get("action") == "clear_read":
                cursor.execute("DELETE FROM Notification WHERE is_read = TRUE")
            else:
                cursor.execute("UPDATE Notification SET is_read = TRUE, read_at = NOW() WHERE is_read = FALSE")
            connection.commit()
        return _back_to_notifications()
    except Exception as error:
        return safe_error("Unable to update notifications", error)


@app.route("/notifications/feed")
def notification_feed():
    """Unread count for the bell icon (JSON)."""
    try:
        with db_cursor() as (connection, cursor):
            sync_notifications(connection, cursor)
            cursor.execute("SELECT COUNT(*) AS unread FROM Notification WHERE is_read = FALSE")
            unread = int(cursor.fetchone()["unread"])
        return jsonify({"unread": unread})
    except Exception as error:
        print("Notification feed error:", repr(error))
        return jsonify({"unread": 0, "error": True})


# ==========================================
# 2. SMART OPERATIONAL CHECKLIST
# ==========================================

SHIFTS = ["OPENING", "SERVICE", "CLOSING"]


def checklist_date_from(value):
    try:
        chosen = date.fromisoformat(value or "")
    except ValueError:
        chosen = date.today()
    return min(chosen, date.today())


@app.route("/checklist")
def operational_checklist():
    try:
        checklist_date = checklist_date_from(request.args.get("date"))
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets) or (outlets[0]["outlet_id"] if outlets else None)
            tasks, history, standard = [], [], []

            if outlet_id:
                cursor.execute("""
                    SELECT task_id, outlet_id, task_title, category, shift, is_active
                    FROM ChecklistTask
                    WHERE outlet_id IS NULL OR outlet_id = %s
                    ORDER BY FIELD(shift, 'OPENING', 'SERVICE', 'CLOSING'), task_id
                """, (outlet_id,))
                standard = cursor.fetchall()
                tasks = [{"key": f'STD:{t["task_id"]}', "title": t["task_title"], "category": t["category"],
                          "shift": t["shift"], "link": None, "detail": None, "auto": False}
                         for t in standard if t["is_active"]]

                for t in call_proc(cursor, "sp_checklist_auto_tasks", (outlet_id, checklist_date))[0]:
                    tasks.append({"key": t["task_key"], "title": t["task_title"], "category": t["category"],
                                  "shift": t["shift"], "link": t["link"], "detail": t["detail"], "auto": True})

                cursor.execute("""
                    SELECT task_key, completed_by, notes, completed_at
                    FROM ChecklistCompletion
                    WHERE outlet_id = %s AND checklist_date = %s
                """, (outlet_id, checklist_date))
                done = {r["task_key"]: r for r in cursor.fetchall()}
                for t in tasks:
                    t["completion"] = done.get(t["key"])

                cursor.execute("""
                    SELECT checklist_date, COUNT(*) AS completed
                    FROM ChecklistCompletion
                    WHERE outlet_id = %s AND checklist_date BETWEEN %s - INTERVAL 6 DAY AND %s
                    GROUP BY checklist_date
                """, (outlet_id, checklist_date, checklist_date))
                by_day = {r["checklist_date"]: int(r["completed"]) for r in cursor.fetchall()}
                for offset in range(6, -1, -1):
                    d = checklist_date - timedelta(days=offset)
                    history.append({"date": d, "weekday": WEEKDAYS[d.weekday()][:3], "completed": by_day.get(d, 0)})

        completed = sum(1 for t in tasks if t.get("completion"))
        return render_template(
            "checklist.html",
            outlets=outlets, selected_outlet=outlet_id,
            checklist_date=checklist_date.isoformat(), today=date.today().isoformat(),
            grouped={shift: [t for t in tasks if t["shift"] == shift] for shift in SHIFTS},
            shifts=SHIFTS, total=len(tasks), completed=completed,
            progress=round(completed / len(tasks) * 100) if tasks else 0,
            auto_count=sum(1 for t in tasks if t["auto"]),
            history=history, custom_tasks=standard,
        )
    except Exception as error:
        return safe_error("Unable to load the Smart Operational Checklist", error)


@app.route("/checklist/toggle", methods=["POST"])
def toggle_checklist_task():
    try:
        outlet_id = (request.form.get("outlet_id") or "").strip()
        task_key = (request.form.get("task_key") or "").strip()
        task_title = (request.form.get("task_title") or "").strip()
        completed_by = (request.form.get("completed_by") or "").strip()
        notes = (request.form.get("notes") or "").strip()
        checklist_date = checklist_date_from(request.form.get("checklist_date"))

        if not outlet_id.isdigit():
            return validation_response("Please select a valid outlet.")
        if not re.fullmatch(r"(STD|AUTO):[A-Za-z0-9:_-]{1,90}", task_key):
            return validation_response("Invalid checklist task.")
        if not task_title or len(task_title) > 255:
            return validation_response("Invalid checklist task title.")
        if len(completed_by) > 100:
            return validation_response("Completed by must not exceed 100 characters.")
        if len(notes) > 255:
            return validation_response("Notes must not exceed 255 characters.")

        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_toggle_checklist_task",
                      (int(outlet_id), checklist_date, task_key, task_title, completed_by, notes))
            connection.commit()

        return redirect(url_for("operational_checklist", outlet_id=int(outlet_id), date=checklist_date.isoformat()))
    except Exception as error:
        return safe_error("Unable to update the checklist", error)


@app.route("/checklist/tasks/add", methods=["POST"])
def add_checklist_task():
    try:
        title = (request.form.get("task_title") or "").strip()
        category = (request.form.get("category") or "GENERAL").strip().upper()
        shift = (request.form.get("shift") or "OPENING").strip().upper()
        scope = (request.form.get("scope") or "outlet").strip()
        outlet_id = (request.form.get("outlet_id") or "").strip()

        if not title:
            return validation_response("Task title is required.")
        if len(title) > 200:
            return validation_response("Task title must not exceed 200 characters.")
        if not re.fullmatch(r"[A-Z][A-Z &_-]{0,49}", category):
            return validation_response("Enter a valid category (letters only, maximum 50 characters).")
        if shift not in SHIFTS:
            return validation_response("Select a valid shift.")
        if not outlet_id.isdigit():
            return validation_response("Please select a valid outlet.")

        with db_cursor() as (connection, cursor):
            cursor.execute("SELECT outlet_id FROM Outlet WHERE outlet_id = %s", (int(outlet_id),))
            if not cursor.fetchone():
                return validation_response("Selected outlet does not exist.")
            cursor.execute("INSERT INTO ChecklistTask (outlet_id, task_title, category, shift) VALUES (%s, %s, %s, %s)",
                           (None if scope == "all" else int(outlet_id), title, category, shift))
            connection.commit()

        return redirect(url_for("operational_checklist", outlet_id=int(outlet_id),
                                date=request.form.get("checklist_date") or date.today().isoformat()))
    except Exception as error:
        return safe_error("Unable to add the checklist task", error)


@app.route("/checklist/tasks/<int:task_id>/status", methods=["POST"])
def toggle_checklist_task_status(task_id):
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("UPDATE ChecklistTask SET is_active = NOT is_active WHERE task_id = %s", (task_id,))
            connection.commit()
        return redirect(url_for("operational_checklist", outlet_id=request.form.get("outlet_id", type=int),
                                date=request.form.get("checklist_date") or date.today().isoformat()))
    except Exception as error:
        return safe_error("Unable to update the checklist task", error)


# ==========================================
# 3. QR FEEDBACK SYSTEM
# ==========================================

@app.route("/qr-feedback")
def qr_feedback():
    try:
        with db_cursor() as (_, cursor):
            outlets = get_outlets(cursor)
            outlet_id = selected_outlet_id(outlets)
            session_id = request.args.get("session_id", type=int)
            sessions, recent, outlet = [], [], None
            if outlet_id:
                outlet = next(o for o in outlets if o["outlet_id"] == outlet_id)
                cursor.execute("""
                    SELECT ms.session_id, mt.meal_name, ms.service_date, TIME_FORMAT(ms.start_time, '%H:%i') AS start_time
                    FROM MealSession ms JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
                    WHERE ms.outlet_id = %s
                      AND ms.service_date BETWEEN CURDATE() - INTERVAL 1 DAY AND CURDATE() + INTERVAL 7 DAY
                      AND COALESCE(ms.session_status, '') <> 'CANCELLED'
                    ORDER BY ms.service_date, ms.start_time
                """, (outlet_id,))
                sessions = cursor.fetchall()
                if session_id not in {s["session_id"] for s in sessions}:
                    session_id = None
                cursor.execute("""
                    SELECT feedback_id, rating, comments, feedback_date, customer_name, item_name
                    FROM vw_feedback_analysis WHERE outlet_id = %s
                    ORDER BY feedback_date DESC LIMIT 10
                """, (outlet_id,))
                recent = cursor.fetchall()

        feedback_url, phone_reachable = None, True
        if outlet_id:
            args = {"outlet_id": outlet_id}
            if session_id:
                args["session_id"] = session_id
            # The QR must hold an address a phone can open - never 127.0.0.1
            feedback_url, phone_reachable = public_url_for("public_feedback", **args)

        return render_template("qr_feedback.html", outlets=outlets, selected_outlet=outlet_id, outlet=outlet,
                               sessions=sessions, session_id=session_id, feedback_url=feedback_url,
                               phone_reachable=phone_reachable, recent=recent)
    except Exception as error:
        return safe_error("Unable to load the QR Feedback System", error)


@app.route("/f/<int:outlet_id>", methods=["GET", "POST"])
def public_feedback(outlet_id):
    """Customer-facing feedback form opened by scanning the QR code (no login needed)."""
    try:
        with db_cursor() as (connection, cursor):
            cursor.execute("SELECT outlet_id, outlet_name, city FROM Outlet WHERE outlet_id = %s", (outlet_id,))
            outlet = cursor.fetchone()
            if not outlet:
                return render_template("error.html", code=404, title="Link not valid",
                                       message="This feedback link is not valid.", public=True), 404

            cursor.execute("""
                SELECT ms.session_id, mt.meal_name, ms.service_date, TIME_FORMAT(ms.start_time, '%H:%i') AS start_time
                FROM MealSession ms JOIN MealType mt ON ms.meal_type_id = mt.meal_type_id
                WHERE ms.outlet_id = %s
                  AND (ms.service_date BETWEEN CURDATE() - INTERVAL 1 DAY AND CURDATE() OR ms.session_id = %s)
                  AND COALESCE(ms.session_status, '') <> 'CANCELLED'
                ORDER BY ms.service_date DESC, ms.start_time DESC
            """, (outlet_id, request.values.get("session_id", type=int) or 0))
            sessions = cursor.fetchall()

            cursor.execute("SELECT item_id, item_name FROM MenuItem WHERE outlet_id = %s ORDER BY item_name",
                           (outlet_id,))
            items = cursor.fetchall()

            if request.method == "GET":
                preselected = request.args.get("session_id", type=int)
                if preselected not in {s["session_id"] for s in sessions}:
                    preselected = None
                return render_template("feedback_form.html", outlet=outlet, sessions=sessions,
                                       items=items, preselected=preselected)

            name = (request.form.get("customer_name") or "").strip()
            phone = (request.form.get("phone") or "").strip()
            email = (request.form.get("email") or "").strip()
            rating = (request.form.get("rating") or "").strip()
            comments = (request.form.get("comments") or "").strip()
            session_id = (request.form.get("session_id") or "").strip()
            item_id = (request.form.get("item_id") or "").strip()

            if not name:
                return validation_response("Please enter your name.")
            if len(name) > 150 or not re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", name):
                return validation_response("Enter a valid name (letters, spaces, dots, apostrophes and hyphens).")
            if email and (len(email) > 100 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
                return validation_response("Enter a valid email address.")
            if rating not in {"1", "2", "3", "4", "5"}:
                return validation_response("Please choose a rating from 1 to 5 stars.")
            if len(comments) > 1000:
                return validation_response("Comments must not exceed 1000 characters.")
            if (session_id and not session_id.isdigit()) or (item_id and not item_id.isdigit()):
                return validation_response("Select a valid meal session and food item.")

            # Phone format, session / item ownership and the rate limit are enforced by the procedure
            call_proc(cursor, "sp_submit_public_feedback",
                      (outlet_id, name, phone, email or None,
                       int(session_id) if session_id else None,
                       int(item_id) if item_id else None, int(rating), comments or None))
            connection.commit()

        return render_template("feedback_thanks.html", outlet=outlet, rating=int(rating),
                               again_url=url_for("public_feedback", outlet_id=outlet_id))
    except Exception as error:
        if is_business_rule_error(error):
            return validation_response(public_error_message(error))
        print("Public Feedback Error:", repr(error))
        return render_template("error.html", code=500, title="Feedback not sent", public=True,
                               message="Your feedback could not be submitted right now. Please try again."), 500


# ==========================================
# 4. MESSMIND EFFICIENCY INDEX
# ==========================================

EFFICIENCY_COMPONENTS = [
    ("waste", "Waste reduction", 25, "waste_reduction_score"),
    ("satisfaction", "Customer satisfaction", 20, "feedback_intelligence"),
    ("fulfilment", "Order fulfilment", 15, "outlet_performance_scorecard"),
    ("inventory", "Inventory health", 15, "smart_reorder_suggestions"),
    ("attendance", "Staff attendance", 15, "staff_attendance_insights"),
    ("forecast", "Demand forecast accuracy", 10, "meal_demand_predictor"),
]


@app.route("/insights/efficiency-index")
def efficiency_index():
    try:
        start, end = period_from_request()
        with db_cursor() as (_, cursor):
            outlet_rows, overall_rows = call_proc(cursor, "sp_efficiency_index", (start, end))

        def components(row):
            return [{"key": key, "label": label, "weight": weight, "value": row[key], "endpoint": endpoint}
                    for key, label, weight, endpoint in EFFICIENCY_COMPONENTS]

        rows = []
        for r in outlet_rows:
            comps = components(r)
            measured = [c for c in comps if c["value"] is not None]
            rows.append({"outlet_name": r["outlet_name"], "city": r["city"], "index": r["efficiency_index"],
                         "grade": r["grade"], "coverage": int(r["coverage"]), "components": comps,
                         "weakest": min(measured, key=lambda c: c["value"]) if measured else None})

        overall_components = components(overall_rows[0]) if overall_rows else []
        weight = sum(c["weight"] for c in overall_components if c["value"] is not None)
        overall = (round(sum(c["value"] * c["weight"] for c in overall_components if c["value"] is not None)
                         / weight, 1) if weight else None)

        return render_template(
            "efficiency_index.html",
            rows=rows, overall=overall, overall_grade=grade_for(overall),
            overall_components=overall_components, components=EFFICIENCY_COMPONENTS,
            start_date=start.isoformat(), end_date=end.isoformat(), today=date.today().isoformat(),
            grade_color=grade_color,
        )
    except Exception as error:
        return safe_error("Unable to load the MessMind Efficiency Index", error)


# ==========================================
# SMART INSIGHTS HUB
# ==========================================

HUB_SECTIONS = [
    ("Planning & Forecasting", [
        ("meal_demand_predictor", "📈", "Meal Demand Predictor", "Predict meals, orders and attendance for upcoming sessions."),
        ("meal_preparation_planner", "🍳", "Meal Preparation Planner", "Recommended item quantities and ingredient needs per session."),
        ("peak_hour_analyzer", "⏰", "Peak Hour Analyzer", "Busy ordering hours, weekday heatmap and staffing advice."),
        ("meal_session_utilization", "🍽️", "Meal Session Utilization", "How well each meal session is attended and used."),
    ]),
    ("Inventory & Purchasing", [
        ("smart_reorder_suggestions", "🛒", "Smart Reorder Suggestions", "Reorder quantities from real consumption and lead time."),
        ("ingredient_consumption_insights", "🥕", "Ingredient Consumption Insights", "Usage trends, waste share and purchases per ingredient."),
        ("purchase_spending_analytics", "💳", "Purchase Spending Analytics", "Spending trends by supplier, ingredient and outlet."),
        ("supplier_reliability_score", "🤝", "Supplier Reliability Score", "Fulfilment, price stability and overdue orders."),
    ]),
    ("Menu & Waste", [
        ("menu_popularity_ranking", "🏆", "Menu Popularity Ranking", "Ranked items with period comparison and rank changes."),
        ("menu_decision_matrix", "🧭", "Menu Decision Matrix", "Stars, plowhorses, puzzles and dogs using sales, cost and waste."),
        ("waste_reduction_score", "♻️", "Waste Reduction Score", "Outlet waste scores with trend and top contributors."),
    ]),
    ("Customers & Staff", [
        ("customer_return_rate", "🔁", "Customer Return Rate", "Repeat customers, loyalty and lapsed regulars."),
        ("feedback_intelligence", "💬", "Customer Feedback Intelligence", "Sentiment, complaint themes and actions."),
        ("staff_attendance_insights", "👥", "Staff Attendance Insights", "Attendance trends, absenteeism and late arrivals."),
        ("qr_feedback", "📱", "QR Feedback System", "Printable QR codes for instant customer feedback."),
    ]),
    ("Performance & Control", [
        ("outlet_performance_scorecard", "📋", "Outlet Performance Scorecard", "Compare outlets across seven weighted metrics."),
        ("efficiency_index", "⚡", "MessMind Efficiency Index", "One combined efficiency score per outlet."),
        ("unusual_activity_detector", "🚨", "Unusual Activity Detector", "Spikes and drops in orders, waste and inventory."),
        ("notifications", "🔔", "Live Notification Center", "Persistent alerts with read / unread history."),
        ("operational_checklist", "✅", "Smart Operational Checklist", "Daily tasks with automatic data-driven items."),
        ("export_center", "⬇️", "Export Center", "Download any report as Excel, CSV or PDF."),
    ]),
]


@app.route("/insights")
def insights_hub():
    return render_template("insights_hub.html", sections=HUB_SECTIONS, today=date.today().isoformat())
