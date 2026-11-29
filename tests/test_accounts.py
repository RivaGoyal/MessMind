"""Self registration (users choose their own password) and phone-reachable QR links."""

import os

from conftest import USER_PASSWORD, Client, query

NEW_PASSWORD = "MyOwnPass9"


def _customer_without_account(db):
    return query(db, """
        SELECT c.customer_id, c.customer_name, c.phone, c.outlet_id FROM Customer c
        WHERE c.phone IS NOT NULL AND fn_phone_digits(c.phone) REGEXP '^[0-9]{10}$'
          AND NOT EXISTS (SELECT 1 FROM AppUser u WHERE u.customer_id = c.customer_id)
          AND NOT EXISTS (SELECT 1 FROM AppUser u WHERE fn_phone_digits(u.username) = fn_phone_digits(c.phone))
        ORDER BY c.customer_id LIMIT 1""")[0]


def test_signup_pages_are_public_and_linked_from_login(anon):
    assert anon.get("/register").status_code == 200
    assert anon.get("/portal/register").status_code == 200
    assert "/register" in anon.get("/login").get_data(as_text=True)
    assert "/portal/register" in anon.get("/portal/login").get_data(as_text=True)


def test_known_customer_creates_own_password_and_signs_in(app, db):
    customer = _customer_without_account(db)
    client = Client(app)
    client.get("/portal/register")
    phone_typed = "+91 " + customer["phone"]                     # formatting is ignored
    response = client.post("/portal/register", {
        "full_name": customer["customer_name"].upper(), "phone": phone_typed,
        "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD})
    assert response.status_code == 302 and response.headers["Location"].endswith("/portal/login")

    account = query(db, "SELECT * FROM AppUser WHERE customer_id = %s", customer["customer_id"])[0]
    assert account["is_active"] and account["approval_status"] == "APPROVED" and account["self_registered"]
    assert not account["must_change_password"]

    login = Client(app).login(customer["phone"], NEW_PASSWORD, portal=True)
    assert login.status_code == 302 and login.headers["Location"].endswith("/portal")

    # Second sign-up with the same number is refused
    again = Client(app)
    again.get("/portal/register")
    text = again.post("/portal/register", {"full_name": customer["customer_name"], "phone": customer["phone"],
                                           "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
                      ).get_data(as_text=True)
    assert "already exists" in text


def test_known_number_with_wrong_name_is_refused(app, db):
    customer = _customer_without_account(db)
    client = Client(app)
    client.get("/portal/register")
    response = client.post("/portal/register", {"full_name": "Somebody Else", "phone": customer["phone"],
                                                "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD})
    assert response.status_code == 400
    assert "does not match" in response.get_data(as_text=True)
    assert not query(db, "SELECT 1 FROM AppUser WHERE customer_id = %s", customer["customer_id"])


def test_new_customer_is_active_immediately_without_approval(app, db, admin):
    client = Client(app)
    client.get("/portal/register")
    response = client.post("/portal/register", {"full_name": "Brand New Diner", "phone": "98111 22233",
                                                "outlet_id": "1", "password": NEW_PASSWORD,
                                                "confirm_password": NEW_PASSWORD})
    assert response.status_code == 302
    account = query(db, "SELECT * FROM AppUser WHERE username = '9811122233'")[0]
    assert account["approval_status"] == "APPROVED" and account["is_active"]
    assert query(db, "SELECT 1 FROM Customer WHERE customer_id = %s AND phone = '9811122233'",
                 account["customer_id"])
    # Admin is only informed, nothing waits on the Users page
    assert "Brand New Diner" not in admin.get("/admin/users").get_data(as_text=True).split("Add a User")[0]
    login = Client(app).login("9811122233", NEW_PASSWORD, portal=True)
    assert login.status_code == 302 and login.headers["Location"].endswith("/portal")


def test_new_customer_must_pick_outlet(app):
    client = Client(app)
    client.get("/portal/register")
    text = client.post("/portal/register", {"full_name": "No Outlet", "phone": "9822233344",
                                            "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD}
                       ).get_data(as_text=True)
    assert "Select your mess" in text


def test_staff_request_rejected_removes_it(app, db, admin):
    client = Client(app)
    client.get("/register")
    response = client.post("/register", {"full_name": "Asha Cook", "username": "asha.cook", "role": "STAFF",
                                         "outlet_id": "1", "password": NEW_PASSWORD,
                                         "confirm_password": NEW_PASSWORD})
    assert response.status_code == 302
    user_id = query(db, "SELECT user_id FROM AppUser WHERE username = 'asha.cook'")[0]["user_id"]
    assert admin.post(f"/admin/users/{user_id}/reject").status_code == 302
    assert not query(db, "SELECT 1 FROM AppUser WHERE username = 'asha.cook'")


def test_staff_request_approved_with_role_change(app, db, admin):
    client = Client(app)
    client.get("/register")
    client.post("/register", {"full_name": "Ravi Head", "username": "ravi.head", "role": "STAFF",
                              "outlet_id": "1", "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD})
    user_id = query(db, "SELECT user_id FROM AppUser WHERE username = 'ravi.head'")[0]["user_id"]
    admin.post(f"/admin/users/{user_id}/approve", {"role": "MANAGER"})
    row = query(db, "SELECT role, is_active FROM AppUser WHERE user_id = %s", user_id)[0]
    assert row["role"] == "MANAGER" and row["is_active"]
    assert Client(app).login("ravi.head", NEW_PASSWORD).status_code == 302


def test_staff_cannot_request_admin_and_cannot_approve(app, staff):
    client = Client(app)
    client.get("/register")
    text = client.post("/register", {"full_name": "Sneaky", "username": "sneaky", "role": "ADMIN",
                                     "outlet_id": "1", "password": NEW_PASSWORD,
                                     "confirm_password": NEW_PASSWORD}).get_data(as_text=True)
    assert "Staff or Manager" in text
    assert staff.post("/admin/users/1/approve").status_code == 403


def test_password_mismatch_and_weak_password(anon):
    anon.get("/register")
    weak = anon.post("/register", {"full_name": "A B", "username": "abc", "outlet_id": "1",
                                   "password": "short", "confirm_password": "short"})
    assert weak.status_code == 400
    mismatch = anon.post("/register", {"full_name": "A B", "username": "abc", "outlet_id": "1",
                                       "password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD + "x"})
    assert "do not match" in mismatch.get_data(as_text=True)


# ---------- QR feedback link must be openable from a phone ----------

def test_qr_never_silently_uses_localhost(admin):
    html = admin.get("/qr-feedback?outlet_id=1").get_data(as_text=True)
    assert "Phones cannot open this QR yet" in html          # test client uses localhost


def test_qr_uses_public_tunnel_link(admin):
    import core
    with open(core.PUBLIC_URL_FILE, "w", encoding="utf-8") as handle:
        handle.write("https://demo-words.trycloudflare.com")
    try:
        html = admin.get("/qr-feedback?outlet_id=1").get_data(as_text=True)
        assert "https://demo-words.trycloudflare.com/f/1" in html
        assert "works on any phone" in html
    finally:
        os.remove(core.PUBLIC_URL_FILE)


def test_qr_uses_wifi_address_when_shared_on_network(admin, monkeypatch):
    import core
    monkeypatch.setenv("APP_HOST", "0.0.0.0")
    monkeypatch.setattr(core, "_lan_ip", lambda: "192.168.1.50")
    html = admin.get("/qr-feedback?outlet_id=1").get_data(as_text=True)
    assert "http://192.168.1.50" in html and "same Wi-Fi" in html


def test_public_feedback_form_opens_without_login(anon):
    response = anon.get("/f/1")
    assert response.status_code == 200
    assert "csrf_token" in response.get_data(as_text=True)
