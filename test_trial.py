"""Checks for the free-trial gate. Run: python3 test_trial.py

Terms under test: free for the first 3 days, then $69 a month.
After day 3 the app stops taking NEW matters/tickets — and nothing
else stops. Reading, working an existing ticket, and the full
export keep working forever. The clock is set by hand to day 1,
day 3 and day 4 states; content of outputs is READ, not just codes.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trial
from intake_core import Store

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "trial-test-data")
EXPORT = os.path.join(HERE, "trial-test-export")
for d in (DATA, EXPORT):
    shutil.rmtree(d, ignore_errors=True)

results = []


def check(name, cond, evidence):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  | {evidence}")


T0 = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)

# --- The clock itself ---------------------------------------------------
st = trial.status(DATA, at=T0)
check("T1 first run starts the clock: active, 3 days left",
      st["active"] and st["days_left"] == 3
      and os.path.exists(os.path.join(DATA, "trial.json")),
      f"status {st['days_left']} days left, ends {st['ends_at']}")
st = trial.status(DATA, at=T0 + timedelta(hours=25))
check("T2 day 2 reads 2 days left", st["active"] and st["days_left"] == 2,
      f"days_left {st['days_left']}")
st = trial.status(DATA, at=T0 + timedelta(hours=49))
check("T3 day 3 reads 1 day left, still active",
      st["active"] and st["days_left"] == 1, f"days_left {st['days_left']}")
st = trial.status(DATA, at=T0 + timedelta(hours=72))
check("T4 at hour 72 the trial is over", not st["active"]
      and st["days_left"] == 0, f"active {st['active']}")
check("T5 banner words carry the terms and the no-hostage promise",
      "$69" in trial.status(DATA, at=T0)["banner"]
      and "Cancel before day 3 and you pay nothing"
      in trial.status(DATA, at=T0)["banner"]
      and "export" in trial.status(DATA, at=T0 + timedelta(days=9))["banner"],
      "live banner names $69 + cancel line; ended banner names export")

# --- The gate on the store ------------------------------------------------
clock = {"now": T0}
s = Store(DATA, write_gate=lambda: trial.enforce(DATA, at=clock["now"]))
m = s.create_matter("Trial Client", "Trial matter")
t = s.create_ticket(m["id"], "email", "trial@example.test",
                    "Trial ticket, day 1", "Made during the free days.")
check("T6 day 1: matter + ticket are created", t["id"] == "T-001",
      f"ticket {t['id']} on {m['id']}")

clock["now"] = T0 + timedelta(days=4)  # day 4: trial over
blocked = []
for fn in (lambda: s.create_ticket(m["id"], "email", "x@example.test",
                                   "Too late", "Should be refused."),
           lambda: s.create_matter("Late Client", "Too late")):
    try:
        fn()
        blocked.append(False)
    except trial.TrialBlocked:
        blocked.append(True)
check("T7 day 4: NEW ticket and NEW matter are both refused",
      blocked == [True, True] and len(s.data["tickets"]) == 1
      and len(s.data["matters"]) == 1,
      f"blocked {blocked}; store still holds 1 ticket, 1 matter")

s.set_status(t["id"], "Open")
s.add_entry(t["id"], "internal", "Worked after the trial ended.")
check("T8 day 4: existing ticket still works (status + note)",
      s.get_ticket("T-001")["status"] == "Open"
      and any(e["text"] == "Worked after the trial ended."
              for e in s.get_ticket("T-001")["timeline"]),
      "status Open; post-trial note is on the timeline")

# --- Day 4: claim facts on an existing matter are NOT gated ------------
# (PA fields slice, 2026-12-29.) The clock above is still day 4 and
# T7 just proved new matters/tickets are refused. Filling in facts
# on a file that already exists is data entry, not creation — the
# gate must not touch it.
s.update_matter_fields(m["id"], {"claim_number": "CLM-TRIAL-1",
                                  "peril": "hail", "phone": "555-0139"})
_tf = Store.matter_fields(s.get_matter(m["id"]))
check("T15 day 4: filling in an existing file's claim facts still works",
      _tf["claim_number"] == "CLM-TRIAL-1" and _tf["peril"] == "hail"
      and _tf["phone"] == "555-0139",
      "facts recorded on the existing matter while the gate is up; "
      "the gate guards new matters/tickets only")

files, counts = s.export_all(EXPORT)
with open(os.path.join(EXPORT, "tickets.json"), encoding="utf-8") as f:
    exported = json.load(f)
check("T9 day 4: full export works and reads back complete",
      counts["tickets"] == 1
      and exported[0]["subject"] == "Trial ticket, day 1"
      and os.path.exists(os.path.join(EXPORT, "intake-export.zip")),
      f"export counts {counts}; subject read back from the export")

# --- The same proof over HTTP, on the real screens -------------------------
HDATA = os.path.join(HERE, "trial-http-data")
shutil.rmtree(HDATA, ignore_errors=True)
PORT = "8793"
BASE = f"http://127.0.0.1:{PORT}"


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def post(path, fields):
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(BASE + path, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode(), r.geturl()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), path


proc = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py"),
                         PORT, HDATA],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    home = b""
    for _ in range(50):
        try:
            _, home = get("/")
            break
        except Exception:
            time.sleep(0.2)
    home = home.decode()
    check("T10 live screens show the trial banner, day 1",
          "Free trial: 3 days left" in home and "$69 a month" in home,
          "banner on the home screen names days left and the $69 terms")
    code, _, url = post("/new", {"new_client": "HTTP Client",
                                 "new_name": "HTTP matter", "channel": "web",
                                 "contact_from": "http@example.test",
                                 "subject": "HTTP trial ticket",
                                 "body": "Created live during the trial.",
                                 "due_hours": "48"})
    check("T11 live: ticket creation works during the trial",
          url.endswith("/ticket/T-001"), f"landed at {url}")

    # Move the clock: rewrite the start to 5 days ago, as if day 5.
    tpath = os.path.join(HDATA, "trial.json")
    with open(tpath, encoding="utf-8") as f:
        tj = json.load(f)
    tj["started_at"] = (datetime.now(timezone.utc)
                        - timedelta(days=5)).isoformat(timespec="seconds")
    with open(tpath, "w", encoding="utf-8") as f:
        json.dump(tj, f)

    _, home = get("/")
    home = home.decode()
    check("T12 day 5 screens say the trial has ended — and still list data",
          "trial has ended" in home and "HTTP trial ticket" in home,
          "ended banner up; the day-1 ticket is still listed underneath")
    code, body, _ = post("/new", {"matter_id": "M-001", "channel": "web",
                                  "contact_from": "late@example.test",
                                  "subject": "Too late", "body": "x",
                                  "due_hours": "48"})
    check("T13 day 5: new ticket refused over HTTP (403, plain words)",
          code == 403 and "free trial has ended" in body
          and "Export All Data" in body,
          f"HTTP {code}; refusal page points at the export")
    code, zbytes = get("/export")
    code2, tpage = get("/ticket/T-001")
    check("T14 day 5: export zip and ticket reading still work",
          code == 200 and len(zbytes) > 0 and code2 == 200
          and b"HTTP trial ticket" in tpage,
          f"export HTTP {code} ({len(zbytes)} bytes); ticket HTTP {code2}")
finally:
    proc.terminate()

fails = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(fails)}/{len(results)} trial checks PASS"
      + (f" — FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
