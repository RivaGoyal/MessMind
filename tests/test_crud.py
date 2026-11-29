"""Create, view, edit and delete every core record type through the web forms."""
from conftest import query


def last_id(db, table, column):
    return query(db, f"SELECT MAX({column}) AS id FROM {table}")[0]["id"]


def ok(response):
    assert response.status_code in (200, 302), response.get_data(as_text=True)[:400]
    return response


def test_full_crud_cycle(admin, db):
    ok(admin.post("/organizations/add", {"organization_name": "Pytest Org", "organization_type": "CAFE",
                                         "email": "org@example.com", "phone": "9876543299", "address": "Road"}))
    org = last_id(db, "Organization", "organization_id")
    ok(admin.get(f"/organizations/edit/{org}"))
    ok(admin.post(f"/organizations/edit/{org}", {"organization_name": "Pytest Org 2", "organization_type": "CAFE",
                                                 "email": "org@example.com", "phone": "9876543299", "address": "Road"}))

    ok(admin.post("/outlets/add", {"organization_id": org, "outlet_name": "Pytest Outlet", "city": "Patiala",
                                   "address": "Road 1", "contact_number": "9876543298"}))
    outlet = last_id(db, "Outlet", "outlet_id")
    ok(admin.get(f"/outlets/edit/{outlet}"))
    ok(admin.post(f"/outlets/edit/{outlet}", {"organization_id": org, "outlet_name": "Pytest Outlet 2",
                                              "city": "Patiala", "address": "Road 2", "contact_number": "9876543298"}))

    ok(admin.post(f"/outlets/{outlet}/meal-types/add", {"meal_name": "Lunch", "description": "Test"}))
    meal_type = last_id(db, "MealType", "meal_type_id")
    ok(admin.get(f"/outlets/{outlet}/meal-types"))
    ok(admin.post(f"/outlets/{outlet}/meal-types/edit/{meal_type}", {"meal_name": "Lunch", "description": "Edited"}))

    ok(admin.post("/customers/add", {"customer_name": "Crud Customer", "outlet_id": outlet,
                                     "customer_type": "REGULAR", "email": "crud@example.com", "phone": "9000011111"}))
    customer = last_id(db, "Customer", "customer_id")
    ok(admin.get(f"/customers/edit/{customer}"))
    ok(admin.post(f"/customers/edit/{customer}", {"customer_name": "Crud Customer B", "outlet_id": outlet,
                                                  "customer_type": "STUDENT", "email": "", "phone": "9000011112"}))

    ok(admin.post("/suppliers/add", {"supplier_name": "Crud Supplier", "outlet_id": outlet, "contact_person": "Ravi",
                                     "phone": "9876543297", "email": "sup@example.com", "address": "Mandi"}))
    supplier = last_id(db, "Supplier", "supplier_id")
    ok(admin.get(f"/suppliers/edit/{supplier}"))

    ok(admin.post("/staff/add", {"staff_name": "Crud Staff", "outlet_id": outlet, "designation": "Cook",
                                 "phone": "9876543296", "email": "staff@example.com", "joining_date": "2026-01-01"}))
    staff = last_id(db, "Staff", "staff_id")
    ok(admin.get(f"/staff/edit/{staff}"))

    ok(admin.post("/staff-attendance/add", {"staff_id": staff, "attendance_date": "2026-11-01", "shift_name": "GENERAL",
                                            "attendance_status": "PRESENT", "check_in": "09:00", "check_out": "17:00"}))
    attendance = last_id(db, "StaffAttendance", "attendance_id")
    ok(admin.get(f"/staff-attendance/edit/{attendance}"))

    ok(admin.post("/menus/add", {"menu_name": "Crud Menu", "outlet_id": outlet, "valid_from": "2026-11-01",
                                 "valid_to": "2026-12-31", "menu_status": "ACTIVE"}))
    menu = last_id(db, "Menu", "menu_id")
    ok(admin.get(f"/menus/edit/{menu}"))

    ok(admin.post("/menu-items/add", {"item_name": "Crud Thali", "outlet_id": outlet, "category": "Main",
                                      "description": "Test", "selling_price": "120", "is_available": "1"}))
    item = last_id(db, "MenuItem", "item_id")
    ok(admin.get(f"/menu-items/edit/{item}"))

    ok(admin.post("/meal-sessions/add", {"outlet_id": outlet, "meal_type_id": meal_type, "menu_id": menu,
                                         "service_date": "2026-11-02", "start_time": "12:00", "end_time": "14:00",
                                         "session_status": "COMPLETED"}))
    session = last_id(db, "MealSession", "session_id")
    ok(admin.get(f"/meal-sessions/edit/{session}"))

    ok(admin.post("/orders/add", {"outlet_id": outlet, "customer_id": customer, "session_id": session,
                                  "order_type": "DINE_IN", "order_status": "PLACED",
                                  "item_id[]": item, "quantity[]": "2", "unit_price[]": "120"}))
    order = last_id(db, "CustomerOrder", "order_id")
    assert float(query(db, "SELECT total_amount FROM CustomerOrder WHERE order_id = %s", order)[0]["total_amount"]) == 240
    ok(admin.get(f"/orders/view/{order}"))
    ok(admin.get(f"/orders/edit/{order}"))
    ok(admin.post(f"/orders/edit/{order}", {"outlet_id": outlet, "customer_id": customer, "session_id": session,
                                            "order_type": "TAKEAWAY", "order_status": "COMPLETED",
                                            "item_id[]": item, "quantity[]": "3", "unit_price[]": "120"}))
    assert float(query(db, "SELECT total_amount FROM CustomerOrder WHERE order_id = %s", order)[0]["total_amount"]) == 360

    # Delete everything again (reverse order of dependencies)
    for url in (f"/orders/delete/{order}", f"/staff-attendance/delete/{attendance}",
                f"/meal-sessions/delete/{session}", f"/menu-items/delete/{item}", f"/menus/delete/{menu}",
                f"/staff/delete/{staff}", f"/suppliers/delete/{supplier}"):
        ok(admin.post(url, {}))
    ok(admin.post(f"/customers/delete/{customer}", {"outlet_id": outlet}))
    ok(admin.post(f"/outlets/{outlet}/meal-types/delete/{meal_type}", {}))
    ok(admin.post(f"/outlets/delete/{outlet}", {}))
    ok(admin.post(f"/organizations/delete/{org}", {}))
    assert not query(db, "SELECT 1 FROM Organization WHERE organization_id = %s", org)


def test_validation_messages(admin):
    cases = [
        ("/organizations/add", {"organization_name": "", "organization_type": "CAFE"}),
        ("/outlets/add", {"organization_id": "999999", "outlet_name": "X"}),
        ("/staff/add", {"staff_name": "", "outlet_id": "1"}),
        ("/staff-attendance/add", {"staff_id": "1", "attendance_date": "2099-01-01", "shift_name": "GENERAL",
                                   "attendance_status": "PRESENT"}),
        ("/menus/add", {"menu_name": "", "outlet_id": "1"}),
        ("/menu-items/add", {"item_name": "", "outlet_id": "1", "selling_price": "-5"}),
        ("/meal-sessions/add", {"outlet_id": "", "meal_type_id": ""}),
        ("/orders/add", {"outlet_id": ""}),
    ]
    for url, data in cases:
        response = admin.post(url, data)
        assert response.status_code in (302, 400), (url, response.status_code)
