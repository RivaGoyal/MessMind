"""
MessMind - Customer app (phone-first self-service portal)
==========================================================
Customers sign up themselves (no approval), browse the menu, place orders,
pay (DEMO - no money is moved), track and cancel orders, and rate meals.

All rules are in MySQL: 3. Procedures/06_customer_app_procedures.sql
This module only checks the shape of the input and renders the screens.
"""

import json
import os

from flask import flash, jsonify, redirect, render_template, request, send_from_directory, url_for

from core import (app, call_proc, current_user, db_cursor, is_business_rule_error, public_error_message,
                  safe_error)

PAYMENT_METHODS = {
    "UPI": ("📱", "UPI", "GPay, PhonePe, Paytm or any UPI app"),
    "CARD": ("💳", "Debit / credit card", "Visa, Mastercard, RuPay"),
    "CASH": ("💵", "Cash", "Hand the cash at the counter"),
}
ORDER_TYPES = {"DINE_IN": "🍽️ Dine in", "TAKEAWAY": "🛍️ Takeaway"}
CATEGORY_EMOJI = {
    "breakfast": "🍳", "lunch": "🍛", "dinner": "🍲", "snacks": "🥪", "snack": "🥪",
    "beverages": "☕", "beverage": "☕", "drinks": "🥤", "dessert": "🍨", "desserts": "🍨",
    "main course": "🍛", "starters": "🥗", "bread": "🫓", "rice": "🍚",
}


def _customer():
    """The signed-in customer, or None for staff (who are sent to their dashboard)."""
    user = current_user()
    if not user or user["role"] != "CUSTOMER" or not user.get("customer_id"):
        return None
    return user


def _staff_redirect():
    return redirect(url_for("home"))


def _fail(message, target):
    flash(message, "danger")
    return redirect(target)


@app.template_filter("food_emoji")
def food_emoji(category):
    return CATEGORY_EMOJI.get((category or "").strip().lower(), "🍽️")


@app.template_filter("rupees")
def rupees(value):
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return "₹0"
    return f"₹{number:,.0f}" if number == int(number) else f"₹{number:,.2f}"


@app.context_processor
def _portal_helpers():
    return {"payment_methods": PAYMENT_METHODS, "order_types": ORDER_TYPES}


# ==========================================
# HOME
# ==========================================

@app.route("/portal")
def customer_portal():
    user = _customer()
    if not user:
        return _staff_redirect()
    try:
        with db_cursor() as (_, cursor):
            profile, live, stats = call_proc(cursor, "sp_customer_home", (user["customer_id"],))
            slots, = call_proc(cursor, "sp_customer_order_slots", (user["customer_id"],))
        return render_template("portal/home.html", tab="home", profile=profile[0] if profile else {},
                               live=live, stats=stats[0] if stats else {}, slots=slots[:6])
    except Exception as error:
        return safe_error("Unable to load your account", error)


# ==========================================
# MENU AND ORDERING
# ==========================================

@app.route("/portal/menu")
def portal_menu():
    user = _customer()
    if not user:
        return _staff_redirect()

    slot = (request.args.get("slot") or "now").strip()
    session_id = int(slot) if slot.isdigit() else None
    reorder = request.args.get("reorder", "")

    try:
        with db_cursor() as (_, cursor):
            slots, = call_proc(cursor, "sp_customer_order_slots", (user["customer_id"],))
            if session_id and not any(s["session_id"] == session_id for s in slots):
                flash("That meal is no longer open for orders - showing items you can order now.", "warning")
                session_id = None
            items, = call_proc(cursor, "sp_customer_menu", (user["customer_id"], session_id))

            reorder_cart = []
            if reorder.isdigit():
                try:
                    _, lines = call_proc(cursor, "sp_customer_order_detail", (user["customer_id"], int(reorder)))
                    on_menu = {i["item_id"] for i in items if i["max_quantity"] > 0}
                    reorder_cart = [{"item_id": l["item_id"], "qty": int(l["quantity"])}
                                    for l in lines if l["item_id"] in on_menu]
                    if len(reorder_cart) < len(lines):
                        flash("Some items from that order are not on this menu, so they were left out.", "warning")
                except Exception:
                    reorder_cart = []
    except Exception as error:
        return safe_error("Unable to load the menu", error)

    categories = []
    for item in items:
        if item["category"] not in categories:
            categories.append(item["category"])
    selected = next((s for s in slots if s["session_id"] == session_id), None)
    return render_template("portal/menu.html", tab="menu", items=items, categories=categories, slots=slots,
                           session_id=session_id, selected_slot=selected, reorder_cart=reorder_cart)


@app.route("/portal/order", methods=["POST"])
def portal_place_order():
    user = _customer()
    if not user:
        return _staff_redirect()

    session_raw = (request.form.get("session_id") or "").strip()
    order_type = (request.form.get("order_type") or "DINE_IN").strip().upper()
    menu_url = url_for("portal_menu", slot=session_raw or "now")

    if session_raw and not session_raw.isdigit():
        return _fail("Choose a valid meal.", menu_url)
    if order_type not in ORDER_TYPES:
        return _fail("Choose Dine in or Takeaway.", menu_url)
    try:
        cart = json.loads(request.form.get("cart") or "[]")
        cart = [{"item_id": int(line["item_id"]), "qty": int(line["qty"])}
                for line in cart if int(line.get("qty", 0)) > 0][:20]
    except (ValueError, TypeError, KeyError, AttributeError):
        return _fail("Your cart could not be read. Please add the items again.", menu_url)
    if not cart:
        return _fail("Your cart is empty.", menu_url)

    try:
        with db_cursor() as (connection, cursor):
            result, = call_proc(cursor, "sp_customer_place_order",
                                (user["customer_id"], int(session_raw) if session_raw else None,
                                 order_type, json.dumps(cart)))
            connection.commit()
        order_id = result[0]["order_id"]
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), menu_url)
        return safe_error("Unable to place your order", error)

    return redirect(url_for("portal_order_detail", order_id=order_id, placed=1))


# ==========================================
# ORDERS
# ==========================================

@app.route("/portal/orders")
def portal_orders():
    user = _customer()
    if not user:
        return _staff_redirect()
    try:
        with db_cursor() as (_, cursor):
            orders, = call_proc(cursor, "sp_customer_orders", (user["customer_id"], 60))
    except Exception as error:
        return safe_error("Unable to load your orders", error)
    active = [o for o in orders if o["order_status"] in ("PLACED", "PREPARING")]
    past = [o for o in orders if o["order_status"] not in ("PLACED", "PREPARING")]
    return render_template("portal/orders.html", tab="orders", active=active, past=past)


def _load_order(user, order_id):
    with db_cursor() as (_, cursor):
        header, lines = call_proc(cursor, "sp_customer_order_detail", (user["customer_id"], order_id))
    return (header[0] if header else None), lines


@app.route("/portal/orders/<int:order_id>")
def portal_order_detail(order_id):
    user = _customer()
    if not user:
        return _staff_redirect()
    try:
        order, lines = _load_order(user, order_id)
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), url_for("portal_orders"))
        return safe_error("Unable to load the order", error)
    return render_template("portal/order_detail.html", tab="orders", order=order, lines=lines,
                           just_placed=request.args.get("placed") == "1",
                           just_paid=request.args.get("paid") == "1")


@app.route("/portal/orders/<int:order_id>/status")
def portal_order_status(order_id):
    """Small JSON endpoint the order screen polls to update the tracker live."""
    user = _customer()
    if not user:
        return jsonify({"error": "forbidden"}), 403
    try:
        order, _ = _load_order(user, order_id)
    except Exception:
        return jsonify({"error": "not found"}), 404
    return jsonify({"order_status": order["order_status"], "payment_status": order["payment_status"]})


@app.route("/portal/orders/<int:order_id>/cancel", methods=["POST"])
def portal_cancel_order(order_id):
    user = _customer()
    if not user:
        return _staff_redirect()
    target = url_for("portal_order_detail", order_id=order_id)
    try:
        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_customer_cancel_order", (user["customer_id"], order_id))
            connection.commit()
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), target)
        return safe_error("Unable to cancel the order", error)
    flash("Your order was cancelled. Any demo payment has been marked as refunded.", "success")
    return redirect(target)


# ==========================================
# PAYMENT (DEMO MODE - no money is moved)
# ==========================================

@app.route("/portal/orders/<int:order_id>/pay", methods=["GET", "POST"])
def portal_pay(order_id):
    user = _customer()
    if not user:
        return _staff_redirect()
    detail_url = url_for("portal_order_detail", order_id=order_id)
    try:
        order, lines = _load_order(user, order_id)
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), url_for("portal_orders"))
        return safe_error("Unable to load the order", error)

    if order["payment_status"] != "UNPAID":
        flash("This order does not need a payment.", "info")
        return redirect(detail_url)

    if request.method == "GET":
        return render_template("portal/pay.html", tab="orders", order=order, lines=lines)

    method = (request.form.get("method") or "").strip().upper()
    if method not in PAYMENT_METHODS:
        flash("Choose how you want to pay.", "danger")
        return render_template("portal/pay.html", tab="orders", order=order, lines=lines), 400
    try:
        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_customer_pay_order", (user["customer_id"], order_id, method))
            connection.commit()
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), detail_url)
        return safe_error("Unable to record the payment", error)
    return redirect(url_for("portal_order_detail", order_id=order_id, paid=1))


# ==========================================
# FEEDBACK
# ==========================================

@app.route("/portal/reviews")
def portal_reviews():
    user = _customer()
    if not user:
        return _staff_redirect()
    try:
        with db_cursor() as (_, cursor):
            orders, = call_proc(cursor, "sp_customer_orders", (user["customer_id"], 60))
            _, _, _, feedback = call_proc(cursor, "sp_customer_portal", (user["customer_id"],))
    except Exception as error:
        return safe_error("Unable to load your reviews", error)
    to_review = [o for o in orders if o["order_status"] == "COMPLETED" and not o["my_rating"]][:10]
    selected = request.args.get("order_id", "")
    return render_template("portal/reviews.html", tab="reviews", to_review=to_review, feedback=feedback,
                           selected=int(selected) if selected.isdigit() else None)


@app.route("/portal/feedback", methods=["POST"])
def customer_portal_feedback():
    user = _customer()
    if not user:
        return _staff_redirect()
    order_id = (request.form.get("order_id") or "").strip()
    rating = (request.form.get("rating") or "").strip()
    comments = (request.form.get("comments") or "").strip()
    back = url_for("portal_reviews", order_id=order_id) if order_id.isdigit() else url_for("portal_reviews")

    if not order_id.isdigit():
        return _fail("Select one of your orders.", back)
    if rating not in {"1", "2", "3", "4", "5"}:
        return _fail("Tap the stars to choose a rating from 1 to 5.", back)
    if len(comments) > 1000:
        return _fail("Comments must not exceed 1000 characters.", back)

    try:
        with db_cursor() as (connection, cursor):
            call_proc(cursor, "sp_customer_submit_feedback",
                      (user["customer_id"], int(order_id), None, int(rating), comments or None))
            connection.commit()
    except Exception as error:
        if is_business_rule_error(error):
            return _fail(public_error_message(error), back)
        return safe_error("Unable to save your feedback", error)
    flash("Thank you! Your feedback helps the kitchen improve. 🙏", "success")
    return redirect(url_for("portal_reviews"))


# ==========================================
# PROFILE
# ==========================================

@app.route("/portal/profile")
def portal_profile():
    user = _customer()
    if not user:
        return _staff_redirect()
    try:
        with db_cursor() as (_, cursor):
            profile, _, stats = call_proc(cursor, "sp_customer_home", (user["customer_id"],))
    except Exception as error:
        return safe_error("Unable to load your profile", error)
    return render_template("portal/profile.html", tab="profile", profile=profile[0] if profile else {},
                           stats=stats[0] if stats else {})


# ==========================================
# INSTALLABLE APP (PWA)
# ==========================================

@app.route("/sw.js")
def service_worker():
    """Served from the site root so it may control /portal pages."""
    response = send_from_directory(os.path.join(app.static_folder, "portal"), "sw.js",
                                   mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-cache"
    return response
