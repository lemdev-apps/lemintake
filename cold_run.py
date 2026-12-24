"""Cold first-run test: a first-time user meets the app cold.
Fresh empty data folder, server started from nothing, then the exact
taps a new user makes — home, create matter+ticket, open the ticket,
advance status, add an internal note, export — with the CONTENT of
every screen read back. Run: python3 cold_run.py
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "cold-data")
shutil.rmtree(DATA, ignore_errors=True)
PORT = "8791"
BASE = f"http://127.0.0.1:{PORT}"
results = []


def check(name, cond, evidence):
    results.append(bool(cond))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  | {evidence}")


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return r.status, r.read().decode()


def post(path, fields):
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(BASE + path, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode(), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), path


t0 = time.time()
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py"), PORT, DATA],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    # wait for the cold server to answer (first screen a user ever sees)
    status, home = None, ""
    for _ in range(50):
        try:
            status, home = get("/")
            break
        except Exception:
            time.sleep(0.2)
    cold_ms = round((time.time() - t0) * 1000)
    check("R1 cold start: home screen answers", status == 200,
          f"HTTP {status} after {cold_ms} ms from process start")
    check("R2 home screen says what it is, big plain words",
          "Intake — Tickets" in home and "New Ticket" in home
          and "Chase List (0 overdue)" in home and "Export All Data" in home,
          "title + New Ticket + Chase List + Export buttons all present")
    check("R3 first-run empty state is honest", "No tickets yet" in home,
          "'No tickets yet. Tap New Ticket to add the first one.'")

    st, dash = get("/dashboard")
    check("R8 dashboard exists and is honest when empty",
          "Dashboard" in home and "Nothing overdue." in dash
          and "<b>0</b> matters" in dash and "<b>New:</b> 0" in dash,
          "home carries the Dashboard button; empty dashboard shows 0s, "
          "says Nothing overdue")
    st, _, url = post("/new", {"new_client": "Cold Client", "new_name": "First matter",
                               "channel": "email", "contact_from": "cold@example.test",
                               "subject": "Cold run first ticket",
                               "body": "First contact, cold.", "due_hours": "48"})
    check("R4 one form creates matter + ticket and lands ON the ticket",
          url.endswith("/ticket/T-001"), f"landed at {url}")
    st, tpage = get("/ticket/T-001")
    check("R5 ticket screen shows the actual contact, read back",
          "Cold run first ticket" in tpage and "Cold Client" in tpage
          and "First contact, cold." in tpage and "New" in tpage,
          "subject, client, body and status New all on the screen")
    st, _, _ = post("/ticket/T-001/status", {"status": "Open"})
    st, _, _ = post("/ticket/T-001/add",
                    {"visibility": "internal", "text": "Cold internal note."})
    st, tpage = get("/ticket/T-001")
    check("R6 status moved + private note labelled, read back",
          "Open" in tpage and "PRIVATE NOTE — never sent" in tpage
          and "Cold internal note." in tpage,
          "status Open; note carries the PRIVATE NOTE — never sent label "
          "(screen wording plained 2026-12-17; export wording unchanged)")
    st, form = get("/new")
    st2, form2 = get("/new?template=damage-report")
    check("R9 starter templates listed and pre-fill the form",
          "New lead — first call" in form and "Waiting on documents" in form
          and "New damage reported" in form2 and "What happened:" in form2,
          "all starters on /new; picking one pre-fills subject + body")
    st, tpage = get("/ticket/T-001")
    st, dash = get("/dashboard")
    check("R10 SLA-lite clocks show on ticket + dashboard",
          "First reply:" in tpage and "Not yet — waiting" in tpage
          and "Waiting for a first reply" in dash
          and "1 WAITING FOR A FIRST REPLY" in dash,
          "ticket shows its own first-reply clock; dashboard counts "
          "the one unanswered open ticket")
    with urllib.request.urlopen(BASE + "/export", timeout=10) as r:
        zbytes = r.read()
        cd = r.headers.get("Content-Disposition", "")
    check("R7 one click exports everything as a zip",
          len(zbytes) > 0 and "intake-export.zip" in cd,
          f"zip {len(zbytes)} bytes, Content-Disposition {cd}")
finally:
    proc.terminate()

fails = results.count(False)
print(f"\n{len(results) - fails}/{len(results)} cold-run checks PASS")
sys.exit(1 if fails else 0)
