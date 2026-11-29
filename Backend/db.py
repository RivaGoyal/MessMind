import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

# Load .env from the main MessMind folder
BASE_DIR = Path(__file__).resolve().parent.parent


def load_settings():
    """Read MessMind/.env (existing environment variables win)."""
    load_dotenv(BASE_DIR / ".env")


load_settings()


def _current_username():
    """Username of the logged-in MessMind user, when called inside a request."""
    try:
        from flask import g, has_request_context
        if has_request_context() and g.get("user"):
            return g.user["username"]
    except Exception:
        pass
    return None


def get_db_connection():
    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        charset="utf8mb4",
    )

    # The audit triggers record this name in AuditLog.changed_by
    username = _current_username()
    if username:
        cursor = connection.cursor()
        cursor.execute("SET @app_user = %s", (username,))
        cursor.close()
        # End the implicit transaction so routes can call start_transaction()
        connection.commit()

    return connection
