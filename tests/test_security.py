"""Authentication, roles, CSRF, lockout and security headers."""
import pytest

from conftest import ADMIN_PASSWORD, USER_PASSWORD, query


def test_pages_require_login(anon):
    response = anon.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_public_pages_open_without_login(anon):
    assert anon.get("/login").status_code == 200
    assert anon.get("/portal/login").status_code == 200
    assert anon.get("/f/1").status_code == 200


def test_wrong_password_is_rejected(anon):
    response = anon.login("admin", "not-the-password")
    assert response.status_code == 401
    assert "Incorrect username or password" in response.get_data(as_text=True)


def test_successful_login_redirects_to_dashboard(anon):
    response = anon.login("admin", ADMIN_PASSWORD)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_account_locks_after_five_failures(app, db):
    from conftest import Client
    query(db, "DELETE FROM LoginAttempt WHERE username = 'manager1'")
    client = Client(app)
    for _ in range(5):
        client.login("manager1", "wrong-password")
    response = client.login("manager1", USER_PASSWORD)
    assert response.status_code == 401
    assert "locked" in response.get_data(as_text=True)
    query(db, "DELETE FROM LoginAttempt WHERE username = 'manager1'")


def test_post_without_csrf_token_is_refused(admin):
    response = admin.post("/customers/add", {"customer_name": "No Token", "outlet_id": "1",
                                             "customer_type": "GUEST"}, with_token=False,
                          headers={"Referer": "http://localhost/customers"})
    # Nothing is saved; the browser is sent back to a fresh GET of the page the form was on.
    assert response.status_code == 303
    assert response.headers["Location"].endswith("/customers")


def test_stale_form_after_login_redirects_instead_of_error(anon):
    # Simulates pressing F5 on a page that was produced by a POST before signing in again.
    response = anon.post("/login", {"username": "x", "password": "y"}, with_token=False)
    assert response.status_code == 303
    assert response.headers["Location"].endswith("/login")


def test_security_headers(admin):
    response = admin.get("/")
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("url,expected", [
    ("/", 200), ("/orders?outlet_id=1", 200), ("/checklist", 200), ("/staff-attendance", 200),
    ("/insights/outlet-scorecard", 403), ("/admin/users", 403), ("/exports", 403), ("/organizations", 403),
])
def test_staff_permissions(staff, url, expected):
    assert staff.get(url).status_code == expected


@pytest.mark.parametrize("url,expected", [
    ("/insights/outlet-scorecard", 200), ("/exports", 200), ("/organizations", 200),
    ("/admin/users", 403), ("/admin/audit-log", 403),
])
def test_manager_permissions(manager, url, expected):
    assert manager.get(url).status_code == expected


def test_manager_cannot_delete_organizations(manager):
    assert manager.post("/organizations/delete/1").status_code == 403


def test_customer_only_sees_portal(customer):
    assert customer.get("/portal").status_code == 200
    response = customer.get("/orders")
    assert response.status_code == 302 and response.headers["Location"].endswith("/portal")


def test_staff_cannot_use_customer_portal_login(app):
    from conftest import Client
    response = Client(app).login("staff1", USER_PASSWORD, portal=True)
    assert response.status_code == 401


def test_forced_password_change(app, db):
    from werkzeug.security import generate_password_hash
    from conftest import Client
    query(db, "DELETE FROM AppUser WHERE username = 'newuser1'")
    query(db, """INSERT INTO AppUser (username, password_hash, full_name, role, must_change_password)
                 VALUES ('newuser1', %s, 'New User', 'STAFF', TRUE)""",
          generate_password_hash("First1234", method="pbkdf2:sha256"))
    client = Client(app)
    client.login("newuser1", "First1234")
    response = client.get("/orders")
    assert response.status_code == 302 and "/account/password" in response.headers["Location"]
    client.get("/account/password")
    response = client.post("/account/password", {"current_password": "First1234", "new_password": "Second1234",
                                                  "confirm_password": "Second1234"})
    assert response.status_code == 302
    assert client.get("/orders").status_code == 200


def test_weak_password_rejected(admin):
    response = admin.post("/admin/users/add", {"role": "STAFF", "full_name": "Weak", "username": "weak1",
                                               "password": "abc"})
    assert response.status_code == 400
    assert "at least 8 characters" in response.get_data(as_text=True)


def test_logout(admin):
    response = admin.post("/logout")
    assert response.status_code == 302
    assert admin.get("/").status_code == 302


def test_proxy_headers_are_honoured_only_when_enabled():
    # TRUST_PROXY is off in tests: forwarded headers must not change the scheme/host.
    import core
    assert not hasattr(core.app.wsgi_app, "x_for")
