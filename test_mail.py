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

# --- Attachments are filed (mail-attachments slice, 2026-12-29) ----------
# A carrier letter arrives with two files attached: a letter (.txt)
# and damage-photo bytes (.jpg). Both must land on the ticket, byte
# for byte, show on the ticket's screen, download back exact, and
# ride along in the export.
from email.message import EmailMessage
INBOX3 = os.path.join(ROOT, "inbox3")
os.makedirs(INBOX3)
LETTER = b"DEMO carrier letter bytes - the letter itself, as a file.\n"
PHOTO = bytes(range(256)) * 4  # 1,024 stand-in bytes for a photo
msg = EmailMessage()
msg["From"] = "Adjuster Desk <desk@carrier.test>"
msg["To"] = "intake@firm.test"
msg["Subject"] = "DEMO: claim CLM-778899 — letter and photos attached"
msg["Message-ID"] = "<demo-20@mail.test>"
msg.set_content("DEMO synthetic mail. The letter and the damage "
                "photos are attached to this email.")
msg.add_attachment(LETTER, maintype="text", subtype="plain",
                   filename="carrier-letter.txt")
msg.add_attachment(PHOTO, maintype="image", subtype="jpeg",
                   filename="damage-photo.jpg")
with open(os.path.join(INBOX3, "01-with-attachments.eml"), "wb") as f:
    f.write(msg.as_bytes())
rep6 = import_folder(s, INBOX3)
write_log(INBOX3, rep6)
imp6 = rep6["imported"][0] if rep6["imported"] else {}
atid = imp6.get("ticket", "")
at = s.get_ticket(atid) if atid else {"attachments": []}
atts = at.get("attachments") or []
on_disk = []
for a in atts:
    p = os.path.join(DATA, a["file"])
    on_disk.append(open(p, "rb").read() if os.path.exists(p) else None)
check("M13 attachments are filed on the ticket, byte for byte",
      imp6.get("via") == "claim number"
      and imp6.get("attachments") == ["carrier-letter.txt",
                                      "damage-photo.jpg"]
      and [a["name"] for a in atts] == ["carrier-letter.txt",
                                        "damage-photo.jpg"]
      and [a["size"] for a in atts] == [len(LETTER), len(PHOTO)]
      and on_disk == [LETTER, PHOTO],
      f"imported {imp6.get('attachments')}; ticket records "
      f"{[(a['name'], a['size']) for a in atts]}; bytes on disk "
      f"match the sent bytes exactly")

# Live screens + download + export, on the same imported ticket:
ATT_EXPORT = os.path.join(ROOT, "att-export")
shutil.rmtree(ATT_EXPORT, ignore_errors=True)
proc = subprocess.Popen([sys.executable, os.path.join(HERE, "app.py"),
                         PORT, DATA],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    tpage = ""
    for _ in range(50):
        try:
            with urllib.request.urlopen(BASE + f"/ticket/{atid}",
                                        timeout=10) as r:
                tpage = r.read().decode()
            break
        except Exception:
            time.sleep(0.2)
    with urllib.request.urlopen(BASE + f"/files/{atid}/damage-photo.jpg",
                                timeout=10) as r:
        dl = r.read()
    _, counts6 = s.export_all(ATT_EXPORT)
    import zipfile as _zf
    with _zf.ZipFile(os.path.join(ATT_EXPORT, "intake-export.zip")) as z:
        znames = z.namelist()
        zbytes = z.read(f"attachments/{atid}/carrier-letter.txt")
    with open(os.path.join(ATT_EXPORT, "tickets", f"{atid}.txt"),
              encoding="utf-8") as f:
        att_txt = f.read()
    check("M14 attachments show on the ticket page, download exact, ride in the export",
          "Attachments filed with this ticket:" in tpage
          and "carrier-letter.txt" in tpage and "damage-photo.jpg" in tpage
          and dl == PHOTO
          and f"attachments/{atid}/damage-photo.jpg" in znames
          and zbytes == LETTER
          and "ATTACHMENTS FILED WITH THIS TICKET:" in att_txt
          and counts6["files"] >= 3,
          f"page names both files; download returned the exact "
          f"{len(dl)} photo bytes; export zip holds the attachment "
          f"files with exact bytes; ticket file lists them")
finally:
    proc.terminate()

# --- Bulk import under one batched write (write-speed slice, 2026-12-29) -
# 25 messages in one folder. The import runs as ONE store batch —
# the proof that matters is not the clock (load_test.py prints it)
# but that the single end-of-run write lost nothing: a fresh load
# from disk must hold every ticket and every import record.
INBOX4 = os.path.join(ROOT, "inbox4")
os.makedirs(INBOX4)
for i in range(25):
    with open(os.path.join(INBOX4, f"bulk-{i + 1:02d}.eml"), "w") as f:
        f.write(eml(f"bulk{i + 1}@bulk.test",
                    f"DEMO: bulk message {i + 1}",
                    f"<bulk-{i + 1}@mail.test>",
                    f"DEMO synthetic bulk mail number {i + 1}."))
tickets_before = len(s.data["tickets"])
rep7 = import_folder(s, INBOX4)
s = Store(DATA)  # reload from disk — what survived the one write?
check("M15 bulk import (25 messages, one batched write) loses nothing",
      len(rep7["imported"]) == 25
      and len(s.data["tickets"]) == tickets_before + 25
      and sum(1 for r in s.data["imports"]
              if r["message_id"].startswith("<bulk-")) == 25,
      f"imported {len(rep7['imported'])}; after a fresh load the "
      f"store holds {len(s.data['tickets'])} tickets and all 25 "
      f"bulk import records")

fails = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(fails)}/{len(results)} mail-import checks PASS"
      + (f" — FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
