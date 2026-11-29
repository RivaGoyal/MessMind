"""
MessMind - open the app from any phone, on any network (mobile data included)
==============================================================================

    python start_public.py

What it does
  1. Starts MessMind on this computer (Backend/app.py).
  2. Opens a free Cloudflare "quick tunnel" to it, which gives a public
     https://....trycloudflare.com link.
  3. Prints that link (and a QR code to scan) - open it on any phone.

Needs:  cloudflared  (one-time install on Windows:
            winget install --id Cloudflare.cloudflared
        then close and reopen the terminal)

Notes
  * The link works only while this window is open and the computer is awake.
  * A new random link is created every time you start it.
  * Anyone with the link sees the login page, so change the default admin
    password before sharing it.
  * Press Ctrl+C to stop both the app and the tunnel.
"""

import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(ROOT, "Backend")
PORT = int(os.getenv("APP_PORT", "5000") or 5000)
URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
# The running app reads this file so QR codes contain the public link
PUBLIC_URL_FILE = os.path.join(BACKEND, ".public_url")


def save_public_url(url):
    try:
        if url:
            with open(PUBLIC_URL_FILE, "w", encoding="utf-8") as handle:
                handle.write(url)
        elif os.path.exists(PUBLIC_URL_FILE):
            os.remove(PUBLIC_URL_FILE)
    except OSError:
        pass

WINDOWS_PATHS = [
    r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
    r"C:\Program Files\cloudflared\cloudflared.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe"),
]


def find_cloudflared():
    found = shutil.which("cloudflared")
    if found:
        return found
    for path in WINDOWS_PATHS:
        if os.path.isfile(path):
            return path
    return None


def port_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def print_qr(url):
    try:
        import qrcode  # optional: pip install qrcode
    except ImportError:
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)


def check_link(url, wait_seconds=90):
    """Open the public link from this computer until it answers (DNS for a
    new trycloudflare link can take up to a minute to appear)."""
    import urllib.error
    import urllib.request

    deadline = time.time() + wait_seconds
    last_problem = ""
    while time.time() < deadline:
        try:
            request = urllib.request.Request(url + "/login", headers={"User-Agent": "MessMind-check"})
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.status == 200:
                    return True, ""
                last_problem = f"HTTP {response.status}"
        except urllib.error.HTTPError as exc:
            last_problem = f"HTTP {exc.code}"
            if exc.code in (200, 302):
                return True, ""
        except Exception as exc:  # DNS not ready yet, connection reset, ...
            last_problem = str(getattr(exc, "reason", exc))
        time.sleep(3)
    return False, last_problem


def show_link(url):
    line = "=" * (len(url) + 8)
    print("\n" + line)
    print("  Open MessMind on any phone or computer:")
    print(f"    {url}")
    print(line)
    print_qr(url)
    print("  Keep this window open. Press Ctrl+C to stop.\n", flush=True)


def main():
    cloudflared = find_cloudflared()
    if not cloudflared:
        print("cloudflared is not installed.\n")
        print("Install it once (Windows), then close and reopen this terminal:")
        print("    winget install --id Cloudflare.cloudflared\n")
        print("Mac:   brew install cloudflared")
        print("Other: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/")
        return 1

    if port_open(PORT):
        print(f"Port {PORT} is already in use - is MessMind already running in another window?")
        print("Close it first (Ctrl+C in that window), then run this again.")
        return 1

    save_public_url(None)   # remove a link left over from an earlier run
    env = dict(os.environ)
    env["APP_HOST"] = "127.0.0.1"   # only the tunnel reaches the app; not the whole Wi-Fi
    env["APP_PORT"] = str(PORT)
    env["TRUST_PROXY"] = "1"        # real visitor IP and https from the tunnel headers
    env["MESSMIND_TUNNEL"] = "1"

    print("Starting MessMind ...", flush=True)
    app = subprocess.Popen([sys.executable, "app.py"], cwd=BACKEND, env=env)

    for _ in range(60):
        if app.poll() is not None:
            print("MessMind stopped while starting - see the error above "
                  "(usually the database settings in .env).")
            return 1
        if port_open(PORT):
            break
        time.sleep(0.5)
    else:
        print("MessMind did not start within 30 seconds.")
        app.terminate()
        return 1

    print("Opening the public link (takes a few seconds) ...", flush=True)
    tunnel = subprocess.Popen(
        [cloudflared, "tunnel", "--no-autoupdate", "--protocol", "http2",
         "--url", f"http://127.0.0.1:{PORT}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )

    def watch_tunnel():
        shown = False
        for raw in tunnel.stdout:
            if not shown:
                match = URL_PATTERN.search(raw)
                if match:
                    url = match.group(0)
                    save_public_url(url)
                    print("Link created - checking that it opens (up to a minute) ...", flush=True)
                    ok, problem = check_link(url)
                    show_link(url)
                    if ok:
                        print("  CHECK: the link opens correctly from the internet.\n", flush=True)
                    else:
                        print("  CHECK: this computer could not open the link yet "
                              f"({problem}).", flush=True)
                        print("  The phone may still work. If it does not:\n"
                              "   - wait one minute and reload on the phone\n"
                              "   - on the phone, switch between mobile data and Wi-Fi\n"
                              "   - on Jio/Airtel, set Private DNS to  one.one.one.one\n"
                              "     (Settings > Network > Private DNS)\n", flush=True)
                    shown = True
            elif " ERR " in raw:
                print("[tunnel]", raw.strip(), flush=True)
        if not shown:
            print("The tunnel closed before a link was created. Check the internet "
                  "connection and try again.", flush=True)

    threading.Thread(target=watch_tunnel, daemon=True).start()

    try:
        while app.poll() is None and tunnel.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping ...")
    finally:
        save_public_url(None)
        for proc in (tunnel, app):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
