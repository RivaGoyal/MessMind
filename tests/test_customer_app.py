"""Customer app: menu, ordering, demo payment, cancel, tracking, reviews, security."""

import json

from conftest import Client, query


def _menu_item(db, outlet_id=1):
    return query(db, """SELECT item_id, selling_price FROM MenuItem
                        WHERE outlet_id = %s AND is_available = TRUE ORDER BY item_id LIMIT 1""", outlet_id)[0]


def _place(customer, item_id, qty=2, extra=None, order_type="TAKEAWAY"):
    customer.get("/portal/menu")
    cart = [{"item_id": item_id, "qty": qty}] + (extra or [])
    return customer.post("/portal/order", {"cart": json.dumps(cart), "order_type": order_type, "session_id": ""})


def _latest_order(db, customer_id):
    return query(db, "SELECT * FROM CustomerOrder WHERE customer_id = %s ORDER BY order_id DESC LIMIT 1",
                 customer_id)[0]


def test_all_app_screens_load(customer):
    for url in ("/portal", "/portal/menu", "/portal/menu?slot=now", "/portal/orders", "/portal/reviews",
                "/portal/profile", "/account/password"):
        response = customer.get(url)
        assert response.status_code == 200, url
        assert "pm-tabbar" in response.get_data(as_text=True), url


def test_place_order_uses_database_prices_and_deducts_stock(customer, db, database):
    item = _menu_item(db)
    stock_before = query(db, """SELECT COALESCE(SUM(i.stock_quantity), 0) AS s FROM Ingredient i
                                JOIN MenuItemIngredient m ON m.ingredient_id = i.ingredient_id
                                WHERE m.item_id = %s""", item["item_id"])[0]["s"]
    # A tampered price in the cart is ignored - only item_id and qty are used
    response = _place(customer, item["item_id"], 2, extra=[{"item_id": item["item_id"], "qty": 1, "price": 1}])
    assert response.status_code == 302 and "placed=1" in response.headers["Location"]

    order = _latest_order(db, database["customer_id"])
    assert order["order_status"] == "PLACED" and order["order_type"] == "TAKEAWAY"
    assert float(order["total_amount"]) == float(item["selling_price"]) * 3
    lines = query(db, "SELECT * FROM OrderItem WHERE order_id = %s", order["order_id"])
    assert len(lines) == 1 and lines[0]["quantity"] == 3
    stock_after = query(db, """SELECT COALESCE(SUM(i.stock_quantity), 0) AS s FROM Ingredient i
                               JOIN MenuItemIngredient m ON m.ingredient_id = i.ingredient_id
                               WHERE m.item_id = %s""", item["item_id"])[0]["s"]
    assert stock_after <= stock_before
    assert query(db, "SELECT 1 FROM Notification WHERE source_key = %s", f"APPORDER:{order['order_id']}")

    detail = customer.get(f"/portal/orders/{order['order_id']}?placed=1").get_data(as_text=True)
    assert "Order placed!" in detail and "Pay " in detail


def test_demo_payment_then_cannot_pay_twice(customer, db, database):
    item = _menu_item(db)
    _place(customer, item["item_id"], 1)
    order = _latest_order(db, database["customer_id"])
    page = customer.get(f"/portal/orders/{order['order_id']}/pay").get_data(as_text=True)
    assert "Demo mode" in page

    response = customer.post(f"/portal/orders/{order['order_id']}/pay", {"method": "UPI"})
    assert response.status_code == 302 and "paid=1" in response.headers["Location"]
    payment = query(db, "SELECT * FROM OrderPayment WHERE order_id = %s", order["order_id"])[0]
    assert payment["payment_method"] == "UPI" and payment["is_demo"] and payment["reference_no"].startswith("DEMO-")
    assert float(payment["amount"]) == float(order["total_amount"])
    assert "Payment successful" in customer.get(f"/portal/orders/{order['order_id']}?paid=1").get_data(as_text=True)

    again = customer.post(f"/portal/orders/{order['order_id']}/pay", {"method": "CARD"})
    assert again.status_code == 302
    assert len(query(db, "SELECT 1 FROM OrderPayment WHERE order_id = %s", order["order_id"])) == 1


def test_invalid_payment_method_rejected(customer, db, database):
    item = _menu_item(db)
    _place(customer, item["item_id"], 1)
    order = _latest_order(db, database["customer_id"])
    assert customer.post(f"/portal/orders/{order['order_id']}/pay", {"method": "BITCOIN"}).status_code == 400
    assert not query(db, "SELECT 1 FROM OrderPayment WHERE order_id = %s", order["order_id"])


def test_cancel_restores_stock_and_refunds(customer, db, database):
    item = _menu_item(db)
    stock = lambda: query(db, """SELECT COALESCE(SUM(i.stock_quantity), 0) AS s FROM Ingredient i
                                 JOIN MenuItemIngredient m ON m.ingredient_id = i.ingredient_id
                                 WHERE m.item_id = %s""", item["item_id"])[0]["s"]
    before = stock()
    _place(customer, item["item_id"], 2)
    order = _latest_order(db, database["customer_id"])
    customer.post(f"/portal/orders/{order['order_id']}/pay", {"method": "CARD"})

    response = customer.post(f"/portal/orders/{order['order_id']}/cancel")
    assert response.status_code == 302
    assert _latest_order(db, database["customer_id"])["order_status"] == "CANCELLED"
    assert query(db, "SELECT payment_status FROM OrderPayment WHERE order_id = %s",
                 order["order_id"])[0]["payment_status"] == "REFUNDED"
    assert stock() == before


def test_cannot_cancel_once_kitchen_started(customer, db, database):
    item = _menu_item(db)
    _place(customer, item["item_id"], 1)
    order = _latest_order(db, database["customer_id"])
    db.cursor().execute("UPDATE CustomerOrder SET order_status = 'PREPARING' WHERE order_id = %s", (order["order_id"],))
    customer.post(f"/portal/orders/{order['order_id']}/cancel")
    assert _latest_order(db, database["customer_id"])["order_status"] == "PREPARING"
    status = customer.get(f"/portal/orders/{order['order_id']}/status").get_json()
    assert status["order_status"] == "PREPARING"


def test_empty_cart_and_foreign_items_rejected(customer, db, database):
    count = lambda: query(db, "SELECT COUNT(*) AS n FROM CustomerOrder WHERE customer_id = %s",
                          database["customer_id"])[0]["n"]
    before = count()
    customer.get("/portal/menu")
    customer.post("/portal/order", {"cart": "[]", "order_type": "DINE_IN"})
    customer.post("/portal/order", {"cart": "not json", "order_type": "DINE_IN"})
    other_outlet_item = query(db, "SELECT item_id FROM MenuItem WHERE outlet_id <> 1 LIMIT 1")[0]["item_id"]
    response = customer.post("/portal/order", {"cart": json.dumps([{"item_id": other_outlet_item, "qty": 1}]),
                                               "order_type": "DINE_IN"})
    assert response.status_code == 302
    customer.post("/portal/order", {"cart": json.dumps([{"item_id": _menu_item(db)["item_id"], "qty": 99}]),
                                    "order_type": "DINE_IN"})
    assert count() == before


def test_customer_cannot_see_or_pay_other_peoples_orders(customer, db, database):
    other = query(db, """SELECT order_id FROM CustomerOrder
                         WHERE customer_id <> %s AND order_status <> 'CANCELLED' LIMIT 1""",
                  database["customer_id"])[0]["order_id"]
    assert customer.get(f"/portal/orders/{other}").status_code == 302
    customer.post(f"/portal/orders/{other}/pay", {"method": "UPI"})
    customer.post(f"/portal/orders/{other}/cancel")
    assert not query(db, "SELECT 1 FROM OrderPayment WHERE order_id = %s", other)
    assert customer.get(f"/portal/orders/{other}/status").status_code == 404


def test_staff_cannot_use_customer_app_and_customer_cannot_use_staff_pages(staff, customer):
    assert staff.get("/portal/menu").status_code in (302, 403)
    assert customer.get("/orders").status_code in (302, 403)


def test_review_completed_order_from_app(customer, db, database):
    item = _menu_item(db)
    _place(customer, item["item_id"], 1)
    order = _latest_order(db, database["customer_id"])
    db.cursor().execute("UPDATE CustomerOrder SET order_status = 'COMPLETED' WHERE order_id = %s", (order["order_id"],))
    page = customer.get(f"/portal/reviews?order_id={order['order_id']}").get_data(as_text=True)
    assert "How was your meal?" in page
    customer.post("/portal/feedback", {"order_id": order["order_id"], "rating": "5", "comments": "Tasty, Hot & fresh"})
    assert query(db, "SELECT rating FROM Feedback WHERE order_id = %s", order["order_id"])[0]["rating"] == 5


def test_staff_orders_page_shows_app_and_payment_badges(admin, customer, db):
    _place(customer, _menu_item(db)["item_id"], 1)
    html = admin.get("/orders?outlet_id=1").get_data(as_text=True)
    assert "<th>Payment</th>" in html and "📱 App" in html and "Unpaid" in html


def test_reorder_prefills_cart(customer, db, database):
    item = _menu_item(db)
    _place(customer, item["item_id"], 2)
    order = _latest_order(db, database["customer_id"])
    html = customer.get(f"/portal/menu?reorder={order['order_id']}").get_data(as_text=True)
    assert f'"item_id": {item["item_id"]}' in html and '"qty": 2' in html


def test_pwa_files_are_served(anon):
    assert anon.get("/sw.js").status_code == 200
    manifest = anon.get("/static/portal/manifest.webmanifest")
    assert manifest.status_code == 200 and b"/portal" in manifest.data
