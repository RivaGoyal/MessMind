"""
MessMind one-command database setup
===================================

Runs every SQL script of the project in the right order using the MySQL
details in .env.

    python setup_database.py --demo          fresh install + 60 days of demo data
    python setup_database.py                 fresh install with the sample data only
    python setup_database.py --upgrade       add/refresh the smart features on an EXISTING
                                             database (keeps all your data)
    python setup_database.py --reset --demo  DELETE the database and rebuild it
    python setup_database.py --into-existing an EMPTY database that already exists
                                             (hosting services that pre-create the database)
    python setup_database.py --tests         also run the automated SQL tests
    python setup_database.py --roles         also create MySQL roles/users (needs root)

The MySQL account in .env needs permission to create databases, routines,
triggers and events (the root account has all of these).
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent

# Full installation order. "upgrade" scripts are safe to re-run on a database with data.
SCRIPTS = [
    ("1. Database/01_create_database.sql", False),
    ("1. Database/02_create_table.sql", False),
    ("1. Database/03_constraints.sql", False),
    ("1. Database/04_sample_data.sql", False),
    ("1. Database/05_smart_features.sql", True),
    ("1. Database/07_self_registration.sql", True),
    ("1. Database/08_customer_app.sql", True),
    ("4. Functions/01_functions.sql", True),
    ("4. Functions/02_analytics_functions.sql", True),
    ("6. Views/01_view.sql", True),
    ("6. Views/02_analytics_views.sql", True),
    ("3. Procedures/01_stored_procedures.sql", True),
    ("3. Procedures/02_analytics_procedures.sql", True),
    ("3. Procedures/03_demo_data.sql", True),
    ("3. Procedures/04_operations_procedures.sql", True),
    ("3. Procedures/05_account_procedures.sql", True),
    ("3. Procedures/06_customer_app_procedures.sql", True),
    ("5. Triggers/01_Triggers.sql", True),
    ("5. Triggers/02_audit_triggers.sql", True),
    ("5. Triggers/03_scheduled_events.sql", True),
]
ROLES_SCRIPT = "1. Database/06_security_roles.sql"
TESTS_SCRIPT = "7. Tests/02_smart_feature_tests.sql"


def split_statements(sql):
    """Split a .sql file into statements, honouring DELIMITER changes."""
    delimiter = ";"
    statements, buffer = [], []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split(None, 1)[1]
            continue
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        if stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(delimiter):
            text = "\n".join(buffer).rstrip()
            statements.append(text[: -len(delimiter)].strip())
            buffer = []
    if "\n".join(buffer).strip():
        statements.append("\n".join(buffer).strip())
    return [s for s in statements if s]


def run_script(cursor, path, database):
    sql = (ROOT / path).read_text(encoding="utf-8")
    if database != "MessMind":
        sql = re.sub(r"\bMessMind\b", database, sql)
    count = 0
    for statement in split_statements(sql):
        # Example CALLs at the end of the original scripts only display results; skip them.
        # Setup helpers (e.g. adding a column only when it is missing) must run.
        if re.match(r"CALL\s+sp_add_column_if_missing\b", statement, re.I):
            cursor.execute(statement)
            count += 1
            continue
        if re.match(r"CALL\s", statement, re.I) and not re.match(r"CALL\s+sp_run_messmind_tests", statement, re.I):
            continue
        if re.match(r"CALL\s+sp_run_messmind_tests", statement, re.I):
            continue  # run separately with callproc
        cursor.execute(statement)
        if cursor.with_rows:
            cursor.fetchall()
        count += 1
    return count



def _stored_results(cursor):
    """Result sets of the last CALL (works with old and new mysql-connector versions)."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        results = cursor.stored_results
        return list(results() if callable(results) else results)


def call(cursor, name, args=()):
    cursor.callproc(name, args)
    rows = []
    for result in _stored_results(cursor):
        rows.extend(result.fetchall())
    return rows


def build(database=None, reset=False, upgrade=False, demo=False, demo_days=60, tests=False,
          roles=False, assume_yes=False, quiet=False, into_existing=False):
    load_dotenv(ROOT / ".env")
    database = database or os.getenv("DB_NAME") or "MessMind"
    if not re.fullmatch(r"[A-Za-z0-9_$]{1,64}", database):
        raise SystemExit("Database name may contain only letters, numbers, $ and underscores.")

    def say(message):
        if not quiet:
            print(message)

    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        charset="utf8mb4",
        autocommit=True,
    )
    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s", (database,))
    exists = cursor.fetchone()[0] == 1

    if reset and exists:
        if not assume_yes:
            answer = input(f"This permanently deletes the database '{database}' and all its data. Type YES to continue: ")
            if answer != "YES":
                raise SystemExit("Cancelled.")
        cursor.execute(f"DROP DATABASE `{database}`")
        exists = False
        say(f"Dropped database {database}.")

    if exists and not upgrade and not into_existing:
        raise SystemExit(f"Database '{database}' already exists.\n"
                         f"  * keep your data and add the new features:  python setup_database.py --upgrade\n"
                         f"  * delete it and start again:                python setup_database.py --reset")
    if (upgrade or into_existing) and not exists:
        raise SystemExit(f"Database '{database}' does not exist yet. Run without --upgrade.")

    started = time.time()
    for path, safe_to_rerun in SCRIPTS:
        if upgrade and not safe_to_rerun:
            continue
        if into_existing and path.endswith("01_create_database.sql"):
            continue
        count = run_script(cursor, path, database)
        say(f"  ✓ {path:48} {count:3d} statements")

    if roles:
        count = run_script(cursor, ROLES_SCRIPT, database)
        say(f"  ✓ {ROLES_SCRIPT:48} {count:3d} statements")

    cursor.execute(f"USE `{database}`")

    if demo:
        say(f"Generating {demo_days} days of demo data (this takes about a minute)...")
        summary = call(cursor, "sp_generate_demo_data", (demo_days,))
        say(f"  ✓ demo data: {summary[-1] if summary else ''}")
        call(cursor, "sp_generate_notifications")

    if tests:
        run_script(cursor, TESTS_SCRIPT, database)
        result = call(cursor, "sp_run_messmind_tests")
        say(f"  ✓ {result[-1][0]}")

    cursor.execute("SELECT @@event_scheduler")
    scheduler = cursor.fetchone()[0]
    cursor.close()
    connection.close()

    say(f"\nDone in {time.time() - started:.0f} s. Database: {database}")
    if str(scheduler).upper() != "ON":
        say("Note: the MySQL event scheduler is OFF, so notifications refresh only while the app is used.\n"
            "      Turn it on with:  SET GLOBAL event_scheduler = ON;")
    if not upgrade:
        say("Sign in at http://127.0.0.1:5000 with  admin / Admin@123  (you will be asked to change it).")
    return database


def main():
    parser = argparse.ArgumentParser(description="Create or upgrade the MessMind MySQL database.")
    parser.add_argument("--demo", action="store_true", help="generate realistic demo data")
    parser.add_argument("--days", type=int, default=60, help="days of demo data (7-180, default 60)")
    parser.add_argument("--upgrade", action="store_true", help="add the smart features to an existing database")
    parser.add_argument("--reset", action="store_true", help="drop the database first (deletes all data)")
    parser.add_argument("--into-existing", action="store_true",
                        help="install into an existing EMPTY database (for hosts that pre-create it)")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    parser.add_argument("--tests", action="store_true", help="run the automated SQL tests at the end")
    parser.add_argument("--roles", action="store_true", help="also create MySQL roles and users (root only)")
    parser.add_argument("--database", help="database name (default: DB_NAME from .env)")
    args = parser.parse_args()

    if sum([args.upgrade, args.reset, args.into_existing]) > 1:
        parser.error("Use only one of --upgrade, --reset and --into-existing.")
    try:
        build(database=args.database, reset=args.reset, upgrade=args.upgrade, demo=args.demo,
              demo_days=args.days, tests=args.tests, roles=args.roles, assume_yes=args.yes,
              into_existing=args.into_existing)
    except mysql.connector.Error as error:
        print(f"\nMySQL error: {error.msg if hasattr(error, 'msg') else error}")
        print("Check the DB_* settings in .env and that MySQL is running.")
        sys.exit(1)


if __name__ == "__main__":
    main()
