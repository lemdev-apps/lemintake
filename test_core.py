"""Checks for the intake core. Run: python3 test_core.py
Test rule: TWO different test matters, plus a REPEAT of the first.
Content of outputs is READ, not just exit codes. Every check prints PASS/FAIL.
"""
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intake_core import Store

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "test-data")
EXPORT = os.path.join(HERE, "test-export")
for d in (DATA, EXPORT):
    shutil.rmtree(d, ignore_errors=True)

results = []


def check(name, cond, evidence):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  | {evidence}")


s = Store(DATA)

# --- Two different matters -------------------------------------------
a = s.create_matter("Test Client A", "Roof claim — A")
b = s.create_matter("Test Client B", "Water claim — B")
check("C1 two matters created", [a["id"], b["id"]] == ["M-001", "M-002"],
      f"ids {a['id']}, {b['id']}")

# --- Tickets: one on A, one on B, then a REPEAT on A ------------------
t1 = s.create_ticket(a["id"], "email", "clienta@example.test",
                     "A: roof leak photos sent", "Photos of the leak attached.",
                     due_hours=48)
t2 = s.create_ticket(b["id"], "phone", "clientb@example.test",
                     "B: water damage call", "Kitchen pipe burst last night.",
                     due_hours=-1)  # already overdue
t3 = s.create_ticket(a["id"], "web", "clienta@example.test",
                     "A: follow-up on roof claim", "Checking status of my claim.",
                     due_hours=48)
check("C2 three tickets, repeat links back to matter A",
      [t["matter_id"] for t in (t1, t2, t3)] == ["M-001", "M-002", "M-001"],
      f"links {[t['matter_id'] for t in (t1, t2, t3)]}")
check("C3 every ticket starts New",
      all(t["status"] == "New" for t in (t1, t2, t3)), "statuses all New")

# --- Lifecycle walk on t1 + invalid jump rejected ----------------------
for step in ("Open", "Pending", "Solved", "Closed"):
    s.set_status(t1["id"], step)
check("C4 lifecycle New->Open->Pending->Solved->Closed",
      s.get_ticket(t1["id"])["status"] == "Closed", "t1 status Closed")
try:
    s.set_status(t1["id"], "Open")
    locked = False
except ValueError as e:
    locked = True
    lock_msg = str(e)
check("C5 Closed is locked (Closed->Open rejected)", locked, lock_msg)

# --- Note vs reply split on t2 -----------------------------------------
s.add_entry(t2["id"], "internal", "INTERNAL: carrier has not replied yet.")
s.add_entry(t2["id"], "public", "PUBLIC: We received your call and opened your file.")
tl = s.get_ticket(t2["id"])["timeline"]
vis = [e["visibility"] for e in tl]
check("C6 note/reply split kept in timeline",
      vis.count("internal") == 1 and vis.count("public") == 1,
      f"visibilities {vis}")

# --- Chase list: t2 overdue, t1 closed, t3 not due ----------------------
chase = [t["id"] for t in s.chase_list()]
check("C7 chase list = overdue open tickets only", chase == ["T-002"],
      f"chase list {chase}")

# --- Export: files written AND content read back ------------------------
files, counts = s.export_all(EXPORT)
check("C8 export counts", counts == {"matters": 2, "tickets": 3,
                                     "audit_events": 11, "files": 7},
      f"counts {counts}")
with open(os.path.join(EXPORT, "tickets.json"), encoding="utf-8") as f:
    exported = json.load(f)
subjects = [t["subject"] for t in exported]
check("C9 exported tickets.json content (subjects read back)",
      subjects == ["A: roof leak photos sent", "B: water damage call",
                   "A: follow-up on roof claim"], f"subjects {subjects}")
with open(os.path.join(EXPORT, "tickets", "T-002.txt"), encoding="utf-8") as f:
    t2txt = f.read()
check("C10 per-ticket file labels internal vs public",
      "INTERNAL NOTE: INTERNAL: carrier has not replied yet." in t2txt
      and "PUBLIC REPLY: PUBLIC: We received your call" in t2txt,
      "both labels present in T-002.txt")
with open(os.path.join(EXPORT, "audit.json"), encoding="utf-8") as f:
    audit = json.load(f)
kinds = [e["kind"] for e in audit]
check("C11 audit timeline covers the whole run",
      kinds.count("ticket_created") == 3 and kinds.count("status") == 4
      and kinds.count("note") == 1 and kinds.count("reply") == 1,
      f"audit kinds {kinds}")
import zipfile
with zipfile.ZipFile(os.path.join(EXPORT, "intake-export.zip")) as z:
    names = sorted(z.namelist())
check("C12 export zip holds every file", names == sorted(
    ["matters.json", "tickets.json", "audit.json",
     "tickets/T-001.txt", "tickets/T-002.txt", "tickets/T-003.txt"]),
    f"zip contents {names}")

# --- Owner dashboard summary (improvement, 2026-12-15) ------------------
summ = s.summary()
check("C13 dashboard summary counts match the records built above",
      summ == {"matters": 2, "tickets": 3,
               "by_status": {"New": 2, "Open": 0, "Pending": 0,
                             "Solved": 0, "Closed": 1},
               "by_channel": {"email": 1, "phone": 1, "web": 1},
               "overdue": 1, "oldest_overdue_id": "T-002",
               "audit_events": 11},
      f"summary {summ}")

# --- Starter templates ---------------------------
from intake_core import TEMPLATES
tpl_ok = (len(TEMPLATES) >= 4 and all(
    t["id"] and t["name"] and t["channel"] in ("email", "phone", "web", "walk-in")
    and t["subject"] and t["body"] and t["due_hours"] > 0 for t in TEMPLATES)
    and len({t["id"] for t in TEMPLATES}) == len(TEMPLATES))
check("C14 starter templates complete and unique", tpl_ok,
      f"{len(TEMPLATES)} templates: {[t['id'] for t in TEMPLATES]}")

# --- SLA-lite clocks (F5 remainder, 2026-12-23) -------------------------
# Own store, timestamps set by hand so the clock math is exact:
# ticket 1 created 3h ago, first reply 1h after creation (60 minutes);
# ticket 2 created 2h ago, never answered; ticket 3 closed unanswered.
SLA_DATA = os.path.join(HERE, "sla-test-data")
shutil.rmtree(SLA_DATA, ignore_errors=True)
s2 = Store(SLA_DATA)
m = s2.create_matter("SLA Client", "SLA matter")
base = datetime.now(timezone.utc).replace(microsecond=0)
x1 = s2.create_ticket(m["id"], "email", "sla@example.test",
                      "SLA: answered in an hour", "Body one.")
x2 = s2.create_ticket(m["id"], "phone", "sla@example.test",
                      "SLA: never answered", "Body two.")
x3 = s2.create_ticket(m["id"], "web", "sla@example.test",
                      "SLA: closed unanswered", "Body three.")
s2.add_entry(x1["id"], "public", "First answer on the record.")
now = datetime.now(timezone.utc)
x1 = s2.get_ticket(x1["id"]); x2 = s2.get_ticket(x2["id"]); x3 = s2.get_ticket(x3["id"])
x1["created_at"] = (base - timedelta(hours=3)).isoformat(timespec="seconds")
for e in x1["timeline"]:
    if e["kind"] == "reply":
        e["ts"] = (base - timedelta(hours=2)).isoformat(timespec="seconds")
x2["created_at"] = (base - timedelta(hours=2)).isoformat(timespec="seconds")
for step in ("Open", "Pending", "Solved", "Closed"):
    s2.set_status(x3["id"], step)
s2.save()
s2 = Store(SLA_DATA)  # reload from disk, like the real app does
sla = s2.sla()
check("C15 SLA-lite: first-reply clocks read the timelines exactly",
      Store.first_reply_at(s2.get_ticket(x1["id"]))
      == (base - timedelta(hours=2)).isoformat(timespec="seconds")
      and sla == {"awaiting_first_reply": 1, "oldest_awaiting_id": x2["id"],
                  "replied_tickets": 1, "first_reply_avg_minutes": 60.0},
      f"sla {sla}")

# --- Structured claim fields (PA fields slice, 2026-12-29) ---------------
FIELDS_DATA = os.path.join(HERE, "fields-test-data")
FIELDS_EXPORT = os.path.join(HERE, "fields-test-export")
for d in (FIELDS_DATA, FIELDS_EXPORT):
    shutil.rmtree(d, ignore_errors=True)
s3 = Store(FIELDS_DATA)
FULL = {"insured_name": "Sample, Dana (DEMO)",
        "second_insured": "Sample, Lee (DEMO)",
        "coinsured_email": "lee@sample.test", "phone": "555-0100",
        "date_of_loss": "2026-12-01", "peril": "Wind",
        "claim_number": "CLM-778899", "claim_type": "Roof / wind",
        "policy_number": "POL-12345", "mortgagee": "First Sample Bank",
        "deductible": "$1,000"}
fm = s3.create_matter("Sample, Dana (DEMO)", "Roof claim — fields",
                      fields=FULL)
s3 = Store(FIELDS_DATA)  # reload from disk, like the real app does
got = Store.matter_fields(s3.get_matter(fm["id"]))
check("C16 claim fields save and read back exact (peril normalized)",
      got == dict(FULL, peril="wind"),
      f"all 11 fields read back from a fresh load; peril 'Wind' "
      f"stored as 'wind'; fields {got}")

refusals = []
for fn in (lambda: s3.create_matter("Bad Peril", "Nope",
                                    fields={"peril": "tornado"}),
           lambda: s3.update_matter_fields(fm["id"], {"peril": "flood"})):
    try:
        fn()
        refusals.append("")
    except ValueError as e:
        refusals.append(str(e))
check("C17 peril outside the approved list refused in plain words",
      all("Peril must be one of: wind, water, fire, hail, lightning, "
          "other" in r for r in refusals)
      and Store.matter_fields(s3.get_matter(fm["id"]))["peril"] == "wind"
      and len(s3.data["matters"]) == 1,
      f"both refusals in plain words; stored peril untouched; "
      f"no matter created by the refused call. Refusals: {refusals}")

gm = s3.create_matter("Gap Client", "Gap matter",
                      fields={"claim_number": "CLM-100", "peril": "water"})
gap_before = s3.missing_facts(gm)
s3.update_matter_fields(gm["id"], {"phone": "555-0111",
                                   "date_of_loss": "2026-11-30"})
gap_after = s3.missing_facts(s3.get_matter(gm["id"]))
check("C18 gap list names the missing core facts, and shrinks as they fill",
      gap_before == ["phone", "date_of_loss", "claim_type", "mortgagee"]
      and gap_after == ["claim_type", "mortgagee"],
      f"before {gap_before}; after phone + date of loss {gap_after}")

by_num = s3.find_matter_by_claim_number("clm-778899")
in_text = s3.find_matter_by_claim_number_in_text(
    "Carrier letter re: claim CLM-778899 — please respond.")
partial = s3.find_matter_by_claim_number_in_text(
    "A note about CLM-7788 only.")
check("C19 claim-number lookup: exact, in-text, never partial",
      by_num is not None and by_num["id"] == fm["id"]
      and in_text is not None and in_text["id"] == fm["id"]
      and partial is None,
      f"exact (lowercase query) -> {by_num and by_num['id']}; "
      f"in a sentence -> {in_text and in_text['id']}; "
      f"partial number CLM-7788 -> {partial}")

MIG_DATA = os.path.join(HERE, "migration-test-data")
shutil.rmtree(MIG_DATA, ignore_errors=True)
os.makedirs(MIG_DATA)
with open(os.path.join(MIG_DATA, "store.json"), "w", encoding="utf-8") as f:
    json.dump({"matters": [{"id": "M-001", "client": "Old Client",
                            "name": "Old matter",
                            "created_at": "2026-12-01T00:00:00+00:00"}],
               "tickets": [], "audit": [], "imports": []}, f)
s4 = Store(MIG_DATA)
blank = Store.matter_fields(s4.get_matter("M-001"))
s4.update_matter_fields("M-001", {"claim_number": "CLM-OLD-1",
                                  "peril": "hail"})
s4 = Store(MIG_DATA)  # reload: the update must have persisted
after = Store.matter_fields(s4.get_matter("M-001"))
check("C20 old store.json (no fields) loads clean, defaults blank, updates persist",
      all(v == "" for v in blank.values())
      and after["claim_number"] == "CLM-OLD-1" and after["peril"] == "hail"
      and s4.missing_facts(s4.get_matter("M-001"))
      == ["phone", "date_of_loss", "claim_type", "mortgagee"],
      f"blank on load {blank}; after update + reload {after}")

s3.create_ticket(fm["id"], "email", "dana@sample.test",
                 "Fields ticket", "Body with the facts on the file.",
                 due_hours=48)
s3.export_all(FIELDS_EXPORT)
with open(os.path.join(FIELDS_EXPORT, "matters.json"), encoding="utf-8") as f:
    exp_matters = json.load(f)
with open(os.path.join(FIELDS_EXPORT, "tickets", "T-001.txt"),
          encoding="utf-8") as f:
    ftxt = f.read()
check("C21 export carries the fields (matters.json + per-ticket fact block)",
      exp_matters[0]["fields"]["claim_number"] == "CLM-778899"
      and exp_matters[0]["fields"]["mortgagee"] == "First Sample Bank"
      and "CLAIM FACTS on this file:" in ftxt
      and "Claim number: CLM-778899" in ftxt
      and "Peril — what caused the damage: wind" in ftxt
      and "Missing claim facts: none" in ftxt,
      "fields in the JSON export and spelled out in the ticket's "
      "own readable file, gap line included")

# --- Batched saves (write-speed slice, 2026-12-29) -----------------------
BATCH_DATA = os.path.join(HERE, "batch-test-data")
shutil.rmtree(BATCH_DATA, ignore_errors=True)
sb2 = Store(BATCH_DATA)
with open(sb2.path, encoding="utf-8") as f:
    disk_before = f.read()
with sb2.batch():
    bm = sb2.create_matter("Batch Client", "Batch matter")
    sb2.create_ticket(bm["id"], "email", "batch@example.test",
                      "Batch ticket", "Made inside a batch.")
    with open(sb2.path, encoding="utf-8") as f:
        disk_during = f.read()
sb2 = Store(BATCH_DATA)  # reload from disk, like the real app does
check("C22 batched changes write ONCE, at the end of the batch",
      disk_during == disk_before
      and len(sb2.data["matters"]) == 1
      and len(sb2.data["tickets"]) == 1
      and sb2.data["tickets"][0]["subject"] == "Batch ticket",
      "inside the batch the file on disk did not change at all; "
      "after it ended, a fresh load holds the matter + the ticket")
try:
    with sb2.batch():
        sb2.create_ticket(bm["id"], "phone", "batch@example.test",
                          "Batch ticket two", "Made before the error.")
        raise RuntimeError("simulated mid-batch failure")
except RuntimeError:
    pass
sb2 = Store(BATCH_DATA)
check("C23 a batch that fails midway still writes the work already done",
      len(sb2.data["tickets"]) == 2
      and sb2.data["tickets"][1]["subject"] == "Batch ticket two",
      "the ticket created before the simulated failure is on disk "
      "after a fresh load — bulk work is never silently dropped")

fails = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(fails)}/{len(results)} checks PASS"
      + (f" — FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
