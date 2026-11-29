# Deploying MessMind Online (PythonAnywhere)

PythonAnywhere offers Python hosting with MySQL. These steps put MessMind online at `https://<username>.pythonanywhere.com`. Check PythonAnywhere's current plans first: MySQL is included on paid accounts, and free-account features change over time.

> **Before you start:** MessMind uses stored procedures, triggers and events. Hosted MySQL services sometimes restrict `CREATE TRIGGER`, `CREATE EVENT` or `SET GLOBAL`. If `setup_database.py` reports a permission error, see *Troubleshooting* below.

## 1. Create the account and database
1. Sign up at pythonanywhere.com.
2. **Databases** tab → set a MySQL password → create a database called `MessMind`. PythonAnywhere names it `<username>$MessMind`.
3. Note the host shown on that page (for example `<username>.mysql.pythonanywhere-services.com`).

## 2. Upload the code
**Consoles** tab → **Bash**:
```bash
git clone <your-repository-url> MessMind      # or upload the ZIP in the Files tab and unzip it
cd MessMind
mkvirtualenv messmind --python=python3.10
pip install -r requirements.txt
```

## 3. Configure `.env`
```bash
cp .env.example .env
nano .env
```
```text
DB_HOST=<username>.mysql.pythonanywhere-services.com
DB_PORT=3306
DB_USER=<username>
DB_PASSWORD=<the MySQL password you set>
DB_NAME=<username>$MessMind
SECRET_KEY=<output of: python -c "import secrets; print(secrets.token_hex(32))">
FLASK_DEBUG=0
SESSION_COOKIE_SECURE=1
TRUST_PROXY=1
```

## 4. Create the tables, procedures and demo data
PythonAnywhere creates the (empty) database for you, so install into it:
```bash
python setup_database.py --into-existing --demo
```
This runs every SQL script except "create database" and generates 60 days of demo data.

## 5. Create the web app
1. **Web** tab → **Add a new web app** → **Manual configuration** → Python 3.10.
2. **Virtualenv:** `/home/<username>/.virtualenvs/messmind`
3. **Source code:** `/home/<username>/MessMind/Backend`
4. Edit the **WSGI configuration file** and replace its content with:
```python
import sys
sys.path.insert(0, "/home/<username>/MessMind/Backend")
from app import app as application
```
5. **Static files:** URL `/static/` → directory `/home/<username>/MessMind/Backend/static`
6. Turn on **Force HTTPS**, then **Reload**.

Open the site, sign in with `admin / Admin@123` and change the password immediately.

## 6. Scheduled notifications
If `SET GLOBAL event_scheduler = ON` is not allowed, add a **Scheduled task** (Tasks tab) that runs every hour:
```bash
cd ~/MessMind && workon messmind && python -c "
import sys; sys.path.insert(0, 'Backend')
from core import db_cursor, call_proc
with db_cursor() as (c, cur): call_proc(cur, 'sp_generate_notifications'); c.commit()"
```

## Troubleshooting
| Message | Fix |
|---|---|
| `You do not have the SUPER privilege and binary logging is enabled` | The host does not allow functions/triggers without `log_bin_trust_function_creators`. Ask support, or use a host where you control MySQL (for example a small VPS or Railway). |
| `Access denied ... CREATE EVENT` | Skip `03_scheduled_events.sql` and use the scheduled task above. |
| Login works locally but not online | Check that `SESSION_COOKIE_SECURE=1` is used only with HTTPS, and that `SECRET_KEY` is set. |
| QR codes point to the wrong address | Open the QR Feedback page through the public URL. The QR code uses the address in the browser. |

## Other options
- **Railway / Render + managed MySQL:** run `gunicorn --chdir Backend app:app` as the start command and set the same `.env` values as environment variables.
- **Your own VPS:** install MySQL 8, run `python setup_database.py --demo`, serve with `gunicorn --chdir Backend -w 3 app:app` behind Nginx with HTTPS (Let's Encrypt).
