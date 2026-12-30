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
    st, home2 = get("/")
    check("R14 first-run 'Start here' card: on the cold home, gone after the first ticket",
          "Start here — your first three steps" in home
          and "Work the Chase List" in home
          and "Start here — your first three steps" not in home2,
          "the empty store opens with the 3-step card; once the "
          "first ticket exists the card steps aside")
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
    # --- Claim fields on the screens (PA fields slice, 2026-12-29) ------
    st, _, url = post("/new", {"new_client": "Fields Client",
                               "new_name": "Wind claim — fields",
                               "channel": "phone",
                               "contact_from": "fields@example.test",
                               "subject": "Fields walk ticket",
                               "body": "Created with claim facts.",
                               "due_hours": "48",
                               "f_insured_name": "Fields, Fran (DEMO)",
                               "f_phone": "555-0123",
                               "f_claim_number": "CLM-200",
                               "f_peril": "wind"})
    st, mpage = get("/matter/M-002")
    check("R11 new file carries its claim facts; gap list names the rest",
          url.endswith("/ticket/T-002")
          and "Claim number:</b> CLM-200" in mpage
          and "Peril — what caused the damage:</b> wind" in mpage
          and "Missing claim facts:</b> Date of loss, Claim type, "
              "Mortgagee" in mpage
          and "Missing claim facts:</b> Phone" not in mpage,
          "client-file page shows the recorded facts; the gap line "
          "names Date of loss / Claim type / Mortgagee and not Phone "
          "(already recorded)")
    st, _, url = post("/matter/M-002/facts",
                      {"f_insured_name": "Fields, Fran (DEMO)",
                       "f_second_insured": "", "f_coinsured_email": "",
                       "f_phone": "555-0123",
                       "f_date_of_loss": "2026-12-20", "f_peril": "wind",
                       "f_claim_number": "CLM-200",
                       "f_claim_type": "Roof / wind",
                       "f_policy_number": "",
                       "f_mortgagee": "First Sample Bank",
                       "f_deductible": ""})
    st, mpage = get("/matter/M-002")
    st_bad, bad_page, _ = post("/matter/M-002/facts",
                               {"f_peril": "tornado"})
    check("R12 facts form fills the gaps; a bad peril refused in plain words",
          url.endswith("/matter/M-002")
          and "All core claim facts are on this file." in mpage
          and "Dec 20, 2026" in mpage
          and st_bad == 400 and "Peril must be one of" in bad_page,
          "after the save, the gap line is gone and the date of loss "
          "reads 'Dec 20, 2026'; peril 'tornado' refused HTTP 400 "
          "with the approved list spelled out")
    st, f_home = get("/?claim=CLM-200")
    st, n_home = get("/?claim=NOPE-999")
    st, w_home = get("/?peril=water")
    st, wind_home = get("/?peril=wind")
    check("R13 home filters by claim number and by peril",
          "Fields walk ticket" in f_home
          and "Cold run first ticket" not in f_home
          and "No tickets match that filter." in n_home
          and "No tickets match that filter." in w_home
          and "Fields walk ticket" in wind_home,
          "claim filter shows only the CLM-200 ticket; an unknown "
          "number and the wrong peril show the plain no-match card; "
          "peril=wind finds the ticket again")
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
