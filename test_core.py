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

fails = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(fails)}/{len(results)} checks PASS"
      + (f" — FAILED: {fails}" if fails else ""))
sys.exit(1 if fails else 0)
