"""Business flows: orders, customers, checklist, notifications, QR feedback, portal, exports, audit."""
from conftest import query


def test_add_customer_validation(admin):
    response = admin.post("/customers/add", {"customer_name": "N3ha!", "outlet_id": "1", "customer_type": "STUDENT"})
    assert response.status_code == 400
    assert "only letters" in response.get_data(as_text=True)


def test_add_customer(admin, db):
    response = admin.post("/customers/add", {"customer_name": "Pytest Customer", "outlet_id": "1",
                                             "customer_type": "STUDENT", "email": "pytest@example.com",
                                             "phone": "9123456780"})
    assert response.status_code == 302
    assert query(db, "SELECT 1 FROM Customer WHERE email = 'pytest@example.com'")


def test_create_order_deducts_stock_through_trigger(admin, db):
    before = query(db, "SELECT stock_quantity FROM Ingredient WHERE ingredient_id = 1")[0]["stock_quantity"]
    response = admin.post("/orders/add", {"outlet_id": "1", "order_type": "DINE_IN", "order_status": "PLACED",
                                          "item_id[]": "1", "quantity[]": "2", "unit_price[]": "40"})
    assert response.status_code == 302
    after = query(db, "SELECT stock_quantity FROM Ingredient WHERE ingredient_id = 1")[0]["stock_quantity"]
    assert round(float(before) - float(after), 3) == 0.4      # 2 x 0.200 KG potato


def test_order_beyond_stock_shows_trigger_message(admin):
    response = admin.post("/orders/add", {"outlet_id": "1", "order_type": "DINE_IN", "order_status": "PLACED",
                                          "item_id[]": "1", "quantity[]": "100000", "unit_price[]": "40"})
    assert response.status_code == 400
    assert "Insufficient ingredient stock" in response.get_data(as_text=True)


def test_audit_log_records_web_user(admin, db):
    admin.post("/organizations/edit/1", {"organization_name": "Campus Food Services",
                                         "organization_type": "HOSTEL_MESS", "email": "campus@example.com",
                                         "phone": "9876500001", "address": "Patiala, Punjab, India"})
    row = query(db, "SELECT changed_by, action FROM AuditLog WHERE table_name = 'Organization' "
                    "ORDER BY audit_id DESC LIMIT 1")
    assert row and row[0]["changed_by"] == "admin" and row[0]["action"] == "UPDATE"


def test_checklist_toggle(admin, db):
    admin.get("/checklist?outlet_id=1")
    data = {"outlet_id": "1", "task_key": "STD:1", "task_title": "Check temperatures"}
    assert admin.post("/checklist/toggle", data).status_code == 302
    assert query(db, "SELECT 1 FROM ChecklistCompletion WHERE task_key = 'STD:1' AND checklist_date = CURDATE()")
    admin.post("/checklist/toggle", data)
    assert not query(db, "SELECT 1 FROM ChecklistCompletion WHERE task_key = 'STD:1' AND checklist_date = CURDATE()")


def test_notifications_are_created_once(admin, db):
    admin.get("/notifications")
    first = query(db, "SELECT COUNT(*) AS n FROM Notification")[0]["n"]
    admin.get("/notifications")
    assert query(db, "SELECT COUNT(*) AS n FROM Notification")[0]["n"] == first
    assert first > 0


def test_mark_all_notifications_read(admin, db):
    admin.get("/notifications")
    admin.post("/notifications/mark-all", {})
    assert query(db, "SELECT COUNT(*) AS n FROM Notification WHERE is_read = FALSE")[0]["n"] == 0


def test_public_qr_feedback_and_rate_limit(anon, db):
    anon.get("/f/1")
    data = {"customer_name": "Qr Guest", "phone": "9111111111", "rating": "2", "comments": "Food was cold"}
    for _ in range(3):
        assert anon.post("/f/1", data).status_code == 200
    blocked = anon.post("/f/1", data)
    assert blocked.status_code == 400
    assert "Too many feedback submissions" in blocked.get_data(as_text=True)
    assert query(db, "SELECT customer_type FROM Customer WHERE phone = '9111111111'")[0]["customer_type"] == "GUEST"


def test_public_feedback_validation(anon):
    anon.get("/f/1")
    response = anon.post("/f/1", {"customer_name": "A", "phone": "123", "rating": "5"})
    assert response.status_code == 400


def test_customer_portal_review(customer, database, db):
    order = query(db, """SELECT order_id FROM CustomerOrder WHERE customer_id = %s AND order_status = 'COMPLETED'
                         AND order_id NOT IN (SELECT IFNULL(order_id, 0) FROM Feedback) LIMIT 1""",
                  database["customer_id"])
    if not order:
        return
    order_id = order[0]["order_id"]
    assert customer.post("/portal/feedback", {"order_id": order_id, "rating": "5"}).status_code == 302
    customer.post("/portal/feedback", {"order_id": order_id, "rating": "5"})
    page = customer.get(f"/portal/reviews?order_id={order_id}").get_data(as_text=True)
    assert "already reviewed" in page
    assert len(query(db, "SELECT 1 FROM Feedback WHERE order_id = %s", order_id)) == 1


def test_customer_cannot_review_other_orders(customer, database, db):
    other = query(db, "SELECT order_id FROM CustomerOrder WHERE customer_id <> %s LIMIT 1", database["customer_id"])
    response = customer.post("/portal/feedback", {"order_id": other[0]["order_id"], "rating": "5"})
    assert response.status_code == 302
    assert "own orders" in customer.get(response.headers["Location"]).get_data(as_text=True)


def test_exports(admin):
    for fmt, magic in (("xlsx", b"PK"), ("pdf", b"%PDF"), ("csv", "﻿".encode())):
        response = admin.get(f"/exports/reorder.{fmt}")
        assert response.status_code == 200
        assert response.data.startswith(magic)


def test_audit_export_is_admin_only(manager):
    assert manager.get("/exports/audit-log.xlsx").status_code == 403
