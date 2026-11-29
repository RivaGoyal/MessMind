"""
Shared fixtures for the MessMind test suite.

The tests build a separate database (MessMind_test by default, or TEST_DB_NAME
from .env) with the sample data and 21 days of demo data, so the real
MessMind database is never touched.

    pip install -r requirements-dev.txt
    pytest                         run all tests
    pytest --cov=Backend           with a coverage report
"""

import os
import re
import sys
from pathlib import Path

import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "Backend"))

load_dotenv(ROOT / ".env")
TEST_DB = os.getenv("TEST_DB_NAME", "MessMind_test")
os.environ["DB_NAME"] = TEST_DB            # the app reads DB_NAME at connection time
os.environ.setdefault("SECRET_KEY", "test-secret-key")

ADMIN_PASSWORD = "Admin@12345"
USER_PASSWORD = "Tester1234"


@pytest.fixture(scope="session")
def database():
    import setup_database
    setup_database.build(database=TEST_DB, reset=True, demo=True, demo_days=21, assume_yes=True, quiet=True)

    from werkzeug.security import generate_password_hash
    import mysql.connector
    conn = mysql.connector.connect(host=os.getenv("DB_HOST"), port=int(os.getenv("DB_PORT", 3306)),
                                   user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
                                   database=TEST_DB, autocommit=True)
    cur = conn.cursor()
    hashed = lambda p: generate_password_hash(p, method="pbkdf2:sha256")
    cur.execute("UPDATE AppUser SET password_hash = %s, must_change_password = FALSE WHERE username = 'admin'",
                (hashed(ADMIN_PASSWORD),))
    cur.execute("SELECT customer_id, phone FROM Customer WHERE phone IS NOT NULL AND outlet_id = 1 "
                "ORDER BY customer_id DESC LIMIT 1")
    customer_id, phone = cur.fetchone()
    for username, name, role, cust in (("manager1", "Test Manager", "MANAGER", None),
                                       ("staff1", "Test Staff", "STAFF", None),
                                       (phone, "Test Customer", "CUSTOMER", customer_id)):
        cur.execute("""INSERT INTO AppUser (username, password_hash, full_name, role, outlet_id, customer_id)
                       VALUES (%s, %s, %s, %s, 1, %s)""", (username, hashed(USER_PASSWORD), name, role, cust))
    cur.close()
    conn.close()
    return {"name": TEST_DB, "customer_id": customer_id, "customer_phone": phone}


@pytest.fixture(scope="session")
def app(database):
    from app import app as flask_app
    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture()
def db(database):
    import mysql.connector
    conn = mysql.connector.connect(host=os.getenv("DB_HOST"), port=int(os.getenv("DB_PORT", 3306)),
                                   user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
                                   database=TEST_DB, autocommit=True)
    yield conn
    conn.close()


def query(conn, sql, *args):
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return rows


def csrf_from(html):
    match = re.search(r'name="csrf-token" content="([^"]+)"', html) or \
        re.search(r'name="csrf_token" value="([^"]+)"', html)
    return match.group(1)


class Client:
    """Test client that remembers the CSRF token."""

    def __init__(self, flask_app):
        self.http = flask_app.test_client()
        self.token = None

    def get(self, url, **kw):
        response = self.http.get(url, **kw)
        if response.mimetype == "text/html":
            text = response.get_data(as_text=True)
            if "csrf" in text:
                self.token = csrf_from(text)
        return response

    def post(self, url, data=None, with_token=True, **kw):
        data = dict(data or {})
        if with_token:
            if not self.token:
                self.get("/login")
            data["csrf_token"] = self.token
        return self.http.post(url, data=data, **kw)

    def login(self, username, password, portal=False):
        url = "/portal/login" if portal else "/login"
        self.get(url)
        return self.post(url, {"username": username, "password": password})


@pytest.fixture()
def anon(app):
    return Client(app)


def _logged_in(app, username, password, portal=False):
    client = Client(app)
    response = client.login(username, password, portal)
    assert response.status_code == 302, response.get_data(as_text=True)[:300]
    client.get("/" if not portal else "/portal")
    return client


@pytest.fixture()
def admin(app):
    return _logged_in(app, "admin", ADMIN_PASSWORD)


@pytest.fixture()
def manager(app):
    return _logged_in(app, "manager1", USER_PASSWORD)


@pytest.fixture()
def staff(app):
    return _logged_in(app, "staff1", USER_PASSWORD)


@pytest.fixture()
def customer(app, database):
    return _logged_in(app, database["customer_phone"], USER_PASSWORD, portal=True)
