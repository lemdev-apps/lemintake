"""Load test for the single-file store. Run: python3 load_test.py
Measures, with real numbers: creating tickets one by one (the way the
app does — every save rewrites the whole store.json), then single-save,
reload, chase list and dashboard-summary times at 1,000 and 10,000
tickets. Synthetic data only, in a throwaway folder. Prints everything.
"""
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intake_core import Store

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "load-data")
shutil.rmtree(DATA, ignore_errors=True)

s = Store(DATA)
m = s.create_matter("Load Test Client", "Scale check — synthetic")

# Phase 1: create 1,000 tickets the real way (save on every create)
t0 = time.time()
for i in range(1000):
    s.create_ticket(m["id"], "email", f"load{i}@example.test",
                    f"Load ticket {i + 1}", "Synthetic load body.",
                    due_hours=48)
t1000 = time.time() - t0
size1000 = os.path.getsize(s.path)
print(f"CREATE 1,000 tickets one by one: {t1000:.2f} s total, "
      f"{t1000:.2f} ms each avg | store.json {size1000:,} bytes")

# Phase 2: pad in memory to 10,000 tickets, then time ONE save at scale
proto = dict(s.data["tickets"][0])
for i in range(1000, 10000):
    t = dict(proto)
    t["id"] = f"T-{i + 1:03d}"
    t["subject"] = f"Load ticket {i + 1}"
    t["timeline"] = list(proto["timeline"])
    s.data["tickets"].append(t)
t0 = time.time()
s.save()
save10k = (time.time() - t0) * 1000
size10k = os.path.getsize(s.path)
print(f"AT 10,000 tickets: store.json {size10k:,} bytes | "
      f"one save (every change pays this): {save10k:.1f} ms")

t0 = time.time()
s2 = Store(DATA)
load10k = (time.time() - t0) * 1000
print(f"Reload the whole store from disk: {load10k:.1f} ms "
      f"({s2.summary()['tickets']} tickets)")

t0 = time.time()
chase = s2.chase_list()
chase_ms = (time.time() - t0) * 1000
t0 = time.time()
summ = s2.summary()
summ_ms = (time.time() - t0) * 1000
print(f"Chase list at 10,000 tickets: {chase_ms:.1f} ms "
      f"({len(chase)} overdue) | dashboard summary: {summ_ms:.1f} ms")
print(f"Projected one-by-one create cost at the 1,000-ticket rate: "
      f"~{save10k:.0f} ms per save at 10k — creating ticket #10,000 "
      f"through the app costs about one save, not the whole file's age.")

# Phase 3: the same 1,000 creates, batched — the way mail import
# runs since 2026-12-29 (one file write for the whole bulk job).
BDATA = os.path.join(HERE, "load-data-batch")
shutil.rmtree(BDATA, ignore_errors=True)
sb = Store(BDATA)
mb = sb.create_matter("Load Test Client", "Batch check — synthetic")
t0 = time.time()
with sb.batch():
    for i in range(1000):
        sb.create_ticket(mb["id"], "email", f"load{i}@example.test",
                         f"Load ticket {i + 1}", "Synthetic load body.",
                         due_hours=48)
tbatch = time.time() - t0
print(f"CREATE 1,000 tickets BATCHED (one write at the end): "
      f"{tbatch:.2f} s total — vs {t1000:.2f} s one by one above. "
      f"Same records; the only change is the number of file writes "
      f"(1 instead of 1,000+).")
shutil.rmtree(BDATA, ignore_errors=True)
shutil.rmtree(DATA, ignore_errors=True)
