"""Checks for the mail import.
Run: python3 test_mail.py

SYNTHETIC MAIL ONLY: every .eml/.mbox file below is written by this
test, addressed to .test domains, labeled DEMO, in a test folder.
No real mailbox, account, or mail program is touched — ever.

Content of outputs is READ, not just exit codes. Every check prints
PASS/FAIL.
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intake_core import Store
from mail_import import import_folder, write_log

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "mail-test-data")
DATA = os.path.join(ROOT, "store")
INBOX = os.path.join(ROOT, "inbox")
shutil.rmtree(ROOT, ignore_errors=True)
os.makedirs(INBOX)

results = []


def check(name, cond, evidence):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  | {evidence}")


def eml(frm, subject, mid, body):
    return (f"From: {frm}\nTo: intake@firm.test\nSubject: {subject}\n"
            f"Message-ID: {mid}\nContent-Type: text/plain; charset=utf-8\n"
            f"\n{body}\n")


# --- The synthetic inbox ------------------------------------------------
with open(os.path.join(INBOX, "01-known-sender.eml"), "w") as f:
    f.write(eml("Dana Known <dana@known.test>", "DEMO: roof still leaking",
                "<demo-1@mail.test>",
                "DEMO synthetic mail. The roof over the kitchen still leaks."))
with open(os.path.join(INBOX, "02-new-sender.eml"), "w") as f:
    f.write(eml("newperson@new.test", "DEMO: first contact, water in kitchen",
                "<demo-2@mail.test>",
                "DEMO synthetic mail. A pipe burst last night."))
with open(os.path.join(INBOX, "03-mailbox.mbox"), "w") as f:
    f.write("From sam@mbox.test Fri Dec 18 10:00:00 2026\n")
    f.write(eml("Sam Mbox <sam@mbox.test>", "DEMO: hello from an mbox file",
                "<demo-3@mail.test>",
                "DEMO synthetic mail. This one arrived inside an .mbox file."))
with open(os.path.join(INBOX, "04-broken.eml"), "wb") as f:
    f.write(b"\x89PNG garbage\nno headers here at all\njust noise\n")

# --- A firm that already knows Dana -------------------------------------
s = Store(DATA)
dana = s.create_matter("Dana Known", "Roof claim — 12 Oak St")
s.create_ticket(dana["id"], "phone", "dana@known.test",
                "First call from Dana", "Dana called about the roof.",
                due_hours=48)

# --- Run 1: import -------------------------------------------------------
rep = import_folder(s, INBOX)
log_path = write_log(INBOX, rep)
imp = {r["file"]: r for r in rep["imported"]}
check("M1 known sender lands on the matter she already has",
      imp.get("01-known-sender.eml", {}).get("matter") == "M-001"
      and len(s.data["matters"]) == 3,
      f"01 -> {imp.get('01-known-sender.eml')}; matters now "
      f"{[m['id'] for m in s.data['matters']]}")
check("M2 new sender starts a new matter",
      imp.get("02-new-sender.eml", {}).get("matter") == "M-002",
      f"02 -> {imp.get('02-new-sender.eml')}")
check("M3 an .mbox file imports too",
      imp.get("03-mailbox.mbox", {}).get("matter") == "M-003",
      f"03 -> {imp.get('03-mailbox.mbox')}")
check("M4 broken file rejected politely, run did not crash",
      [r["file"] for r in rep["rejected"]] == ["04-broken.eml"]
      and len(rep["imported"]) == 3,
      f"rejected {rep['rejected']}")

t = s.get_ticket(imp["01-known-sender.eml"]["ticket"])
check("M5 imported ticket content read back (subject/body/from/channel)",
      t["subject"] == "DEMO: roof still leaking"
      and "roof over the kitchen still leaks" in t["body"]
      and t["from"] == "Dana Known <dana@known.test>"
      and t["channel"] == "email" and t["status"] == "New",
      f"ticket {t['id']}: from={t['from']!r} subject={t['subject']!r}")
check("M6 imports recorded + audited (3 message-ids, 3 mail_import events)",
      len(s.data["imports"]) == 3
      and sum(1 for e in s.data["audit"] if e["kind"] == "mail_import") == 3,
      f"imports {[r['message_id'] for r in s.data['imports']]}")

# --- Run 2: the same folder again — nothing twice -------------------------
before = len(s.data["tickets"])
rep2 = import_folder(s, INBOX)
write_log(INBOX, rep2)
check("M7 re-import is idempotent — no ticket is made twice",
      len(rep2["imported"]) == 0 and len(rep2["duplicates"]) == 3
      and len(s.data["tickets"]) == before,
      f"run2 imported {len(rep2['imported'])}, duplicates "
      f"{len(rep2['duplicates'])}, tickets still {len(s.data['tickets'])}")
with open(log_path, encoding="utf-8") as f:
    log = f.read()
check("M8 the log names the rejection and the skips, in plain words",
      "REJECTED  04-broken.eml" in log and "SKIPPED" in log
      and "IMPORTED  01-known-sender.eml" in log,
      "import-log.txt holds IMPORTED / SKIPPED / REJECTED lines")

# --- Trial ended: mail import is gated like every new ticket ------------
from trial import enforce as trial_enforce
import json as _json
from datetime import datetime, timedelta, timezone as _tz
ended_dir = os.path.join(ROOT, "ended-store")
os.makedirs(ended_dir, exist_ok=True)
with open(os.path.join(ended_dir, "trial.json"), "w") as f:
    _json.dump({"started_at": (datetime.now(_tz.utc)
                               - timedelta(days=5)).isoformat(),
                "trial_days": 3}, f)
gated = Store(ended_dir, write_gate=lambda: trial_enforce(ended_dir))
rep3 = import_folder(gated, INBOX)
check("M9 trial ended: import blocked, no ticket or matter made",
      len(rep3["imported"]) == 0 and len(rep3["blocked"]) == 3
      and len(gated.data["tickets"]) == 0
      and len(gated.data["matters"]) == 0
      and len(gated.data["imports"]) == 0,
      f"blocked {[r['file'] for r in rep3['blocked']]}; "
      f"tickets {len(gated.data['tickets'])}")
# Same files import cleanly once the gate is off (subscription on):
# blocked mail was never recorded as imported, so nothing is lost.
open_store = Store(ended_dir)
rep4 = import_folder(open_store, INBOX)
check("M10 blocked mail imports after subscribing — nothing lost",
      len(rep4["imported"]) == 3 and len(rep4["duplicates"]) == 0,
      f"after subscribing imported {len(rep4['imported'])}, "
      f"duplicates {len(rep4['duplicates'])}")

# --- Live HTTP exercise: the imported tickets on the real screens --------
PORT = "8792"
BASE = f"http://127.0.0.1:{PORT}"
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py"),
                         PORT, DATA],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    home = ""
    for _ in range(50):
        try:
            with urllib.request.urlopen(BASE + "/", timeout=10) as r:
                home = r.read().decode()
            break
        except Exception:
            time.sleep(0.2)
    tid = imp["01-known-sender.eml"]["ticket"]
    with urllib.request.urlopen(BASE + f"/ticket/{tid}", timeout=10) as r:
        tpage = r.read().decode()
    check("M11 imported mail shows on the live screens",
          "DEMO: roof still leaking" in home
          and "DEMO: first contact, water in kitchen" in home
          and "roof over the kitchen still leaks" in tpage
          and "Dana Known" in tpage,
          f"home lists the imported tickets; {tid} page shows body + client")
finally:
    proc.terminate()

# --- Claim-number filing (PA fields slice, 2026-12-29) -------------------
# Dana's file gets a claim number. A carrier letter from a sender
# never seen before, carrying that exact number, must land on Dana's
# file — and a partial number must NOT match (it files by sender).
s.update_matter_fields("M-001", {"claim_number": "CLM-778899",
                                 "peril": "wind"})
INBOX2 = os.path.join(ROOT, "inbox2")
os.makedirs(INBOX2)
with open(os.path.join(INBOX2, "01-carrier-letter.eml"), "w") as f:
    f.write(eml("Adjuster Desk <desk@carrier.test>",
                "DEMO: your claim CLM-778899 — first letter",
                "<demo-10@mail.test>",
                "DEMO synthetic mail. We are writing about claim "
                "CLM-778899. Please send the documents."))
with open(os.path.join(INBOX2, "02-partial-number.eml"), "w") as f:
    f.write(eml("stranger@elsewhere.test",
                "DEMO: about CLM-7788 (a shorter, different number)",
                "<demo-11@mail.test>",
                "DEMO synthetic mail. This mentions CLM-7788 only."))
matters_before = len(s.data["matters"])
rep5 = import_folder(s, INBOX2)
imp5 = {r["file"]: r for r in rep5["imported"]}
check("M12 mail files by claim number — exact match only, never partial",
      imp5.get("01-carrier-letter.eml", {}).get("matter") == "M-001"
      and imp5.get("01-carrier-letter.eml", {}).get("via") == "claim number"
      and imp5.get("02-partial-number.eml", {}).get("via") == "sender"
      and len(s.data["matters"]) == matters_before + 1,
      f"carrier letter -> {imp5.get('01-carrier-letter.eml')}; "
      f"partial-number mail -> {imp5.get('02-partial-number.eml')} "
      f"(new matter by sender, as an unmatched mail should)")

fails = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(fails)}/{len(results)} mail-import checks PASS"
      + (f" — FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
