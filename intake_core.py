"""LemIntake — local-first intake and ticket records, ordinary files only.

One ticket record per contact, linked to a matter/client, full audit
timeline, status lifecycle, internal-note vs public-reply split,
overdue chase list, one-click full export. No cloud, no network,
no sends. Storage is one JSON file the owner can read with any
text editor: <data_dir>/store.json
"""
import json
import os
import re
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

STATUSES = ["New", "Open", "Pending", "Solved", "Closed"]
ALLOWED = {
    "New": ["Open"],
    "Open": ["Pending", "Solved"],
    "Pending": ["Open", "Solved"],
    "Solved": ["Closed", "Open"],   # Closed locks; Solved may reopen
    "Closed": [],
}


# ---- structured claim fields (PA fields slice, 2026-12-29) ----------
# The claim facts as real fields on the matter — not free text in a
# ticket body. Insured name is the name of record: exactly as it
# appears on the policy. Peril is a controlled list ONLY (Bill's
# approved list, 2026-12-23): wind / water / fire / hail / lightning /
# other — anything else is refused in plain words, never stored.
PERILS = ["wind", "water", "fire", "hail", "lightning", "other"]

CLAIM_FIELDS = [
    ("insured_name", "Insured name (exactly as on the policy)"),
    ("second_insured", "Second insured / joint name"),
    ("coinsured_email", "Co-insured email"),
    ("phone", "Phone"),
    ("date_of_loss", "Date of loss"),
    ("peril", "Peril — what caused the damage"),
    ("claim_number", "Claim number"),
    ("claim_type", "Claim type"),
    ("policy_number", "Policy number"),
    ("mortgagee", "Mortgagee (the bank or lender on the policy)"),
    ("deductible", "Deductible"),
]
FIELD_LABELS = dict(CLAIM_FIELDS)

# The core facts the gap check watches (Bill's pre-send gap-check
# list): a matter page and the dashboard name which of these are
# still blank. The list never blocks anything — it is always visible.
CORE_FACTS = ["phone", "date_of_loss", "peril", "claim_type",
              "claim_number", "mortgagee"]


def _clean_claim_fields(fields):
    """Validate + normalize a dict of claim fields. Returns only the
    keys given, cleaned. Raises ValueError in plain words for an
    unknown field name or a peril that is not on the approved list."""
    out = {}
    for key, value in (fields or {}).items():
        if key not in FIELD_LABELS:
            raise ValueError(
                f"Unknown claim fact '{key}'. The claim facts are: "
                + ", ".join(k for k, _ in CLAIM_FIELDS) + ".")
        v = str(value or "").strip()
        if key == "peril" and v:
            v = v.lower()
            if v not in PERILS:
                raise ValueError(
                    "Peril must be one of: wind, water, fire, hail, "
                    f"lightning, other. You gave '{value}' — pick the "
                    "closest one on the list.")
        out[key] = v
    return out


# ---- starter templates ----------------------
# Plain starting points for the contacts a small firm gets every week.
# Picking one pre-fills the New Ticket form; nothing is sent, ever.
TEMPLATES = [
    {"id": "new-lead", "name": "New lead — first call", "channel": "phone",
     "subject": "New lead: first contact",
     "body": "Name: \nPhone: \nWhat they need: \nWhen it happened: ",
     "due_hours": 24},
    {"id": "damage-report", "name": "New damage reported", "channel": "email",
     "subject": "New damage reported",
     "body": "What happened: \nWhere: \nWhen: \nPhotos taken: ",
     "due_hours": 48},
    {"id": "docs-needed", "name": "Waiting on documents", "channel": "email",
     "subject": "Documents still needed",
     "body": "We still need:\n- \n- \nAsked on: ",
     "due_hours": 72},
    {"id": "status-ask", "name": "Client asks: what's happening?",
     "channel": "web", "subject": "Client asked for an update",
     "body": "Client asked for a status update.\nLast thing we told them: ",
     "due_hours": 24},
]


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir, write_gate=None):
        # write_gate: optional zero-argument callable, called before a
        # NEW matter or ticket is created (the free-trial gate lives
        # here). It never blocks reading, working an existing ticket,
        # or exporting — a firm's records are never held hostage.
        self._write_gate = write_gate
        self.data_dir = data_dir
        self._batch_depth = 0
        self._batch_dirty = False
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "store.json")
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        else:
            self.data = {"matters": [], "tickets": [], "audit": [],
                         "imports": []}
            self.save()
        self.data.setdefault("imports", [])
        # Migration: a store.json written before the claim-fields
        # slice has matters with no "fields" at all. They load clean —
        # every field reads back blank until someone fills it in.
        for m in self.data.get("matters", []):
            m["fields"] = self.matter_fields(m)

    def save(self):
        # Inside a batch, a save just marks the store dirty — the
        # one real write happens when the batch ends (see batch()).
        if self._batch_depth > 0:
            self._batch_dirty = True
            return
        self._write()

    def _write(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    @contextmanager
    def batch(self):
        """Do many changes, write the file ONCE at the end.

        Every single change in this app rewrites the whole
        store.json — right for one tap on a screen, wasteful for a
        bulk job: importing 50 emails one save at a time pays the
        full file cost 50+ times. Inside `with store.batch():`,
        changes pile up in memory and land in one write when the
        block ends. If the block raises (say the free-trial gate
        stops a bulk import halfway), the changes already made are
        still written before the error travels on — work that
        happened is never silently dropped."""
        self._batch_depth += 1
        try:
            yield self
        finally:
            self._batch_depth -= 1
            if self._batch_depth == 0 and self._batch_dirty:
                self._batch_dirty = False
                self._write()

    def _audit(self, kind, ticket_id, text):
        self.data["audit"].append(
            {"ts": now_iso(), "kind": kind, "ticket": ticket_id, "text": text})

    def _next_id(self, prefix, rows):
        return f"{prefix}-{len(rows) + 1:03d}"

    # ---- matters -------------------------------------------------
    @staticmethod
    def matter_fields(matter):
        """The matter's claim fields as a complete dict — every known
        field present, blank when never recorded. Old matters (saved
        before these fields existed) read back all blank."""
        f = {k: "" for k, _ in CLAIM_FIELDS}
        for k, v in (matter.get("fields") or {}).items():
            if k in f:
                f[k] = v
        return f

    def create_matter(self, client, name, fields=None):
        clean = _clean_claim_fields(fields)
        if self._write_gate is not None:
            self._write_gate()
        m = {"id": self._next_id("M", self.data["matters"]),
             "client": client, "name": name, "created_at": now_iso(),
             "fields": {**{k: "" for k, _ in CLAIM_FIELDS}, **clean}}
        self.data["matters"].append(m)
        self._audit("matter_created", None, f"{m['id']}: {client} — {name}")
        self.save()
        return m

    def get_matter(self, matter_id):
        for m in self.data["matters"]:
            if m["id"] == matter_id:
                return m
        raise KeyError(f"no matter {matter_id}")

    def update_matter_fields(self, matter_id, fields):
        """Set claim facts on a matter that already exists. Only the
        keys given change. This is data about an existing file, NOT
        the creation of anything — so the free-trial gate never
        applies here: filling in a file's facts after day 3 works."""
        m = self.get_matter(matter_id)
        clean = _clean_claim_fields(fields)
        cur = self.matter_fields(m)
        cur.update(clean)
        m["fields"] = cur
        named = [FIELD_LABELS[k] for k, v in clean.items() if v]
        self._audit("matter_facts", None,
                    f"{m['id']}: claim facts recorded — "
                    + (", ".join(named) if named else "cleared"))
        self.save()
        return m

    def missing_facts(self, matter):
        """Core claim facts still blank on this matter, in the
        gap-check order. The pre-send rule, on screen: never
        blocking, always visible."""
        f = self.matter_fields(matter)
        return [k for k in CORE_FACTS if not f[k]]

    def find_matter_by_claim_number(self, number):
        """The matter whose recorded claim number is exactly this
        number (case-insensitive), or None."""
        want = (number or "").strip().lower()
        if not want:
            return None
        for m in self.data["matters"]:
            have = self.matter_fields(m)["claim_number"].strip().lower()
            if have and have == want:
                return m
        return None

    def find_matter_by_claim_number_in_text(self, text):
        """The first matter whose recorded claim number appears in
        the text as a whole token, or None. Matches the exact number
        only — a partial number or a different number never matches,
        and names are never guessed at."""
        if not text:
            return None
        for m in self.data["matters"]:
            num = self.matter_fields(m)["claim_number"].strip()
            if num and re.search(
                    r"(?<![A-Za-z0-9])" + re.escape(num) + r"(?![A-Za-z0-9])",
                    text, re.IGNORECASE):
                return m
        return None

    # ---- mail import ------------------------
    def find_matter_by_email(self, addr):
        """The matter that already holds a ticket from this email
        address, or None. Matching is by the address inside each
        ticket's 'from' field, case-insensitive."""
        from email.utils import parseaddr
        want = (addr or "").strip().lower()
        if not want:
            return None
        for t in self.data["tickets"]:
            have = parseaddr(t.get("from", ""))[1].strip().lower()
            if have and have == want:
                return self.get_matter(t["matter_id"])
        return None

    def import_seen(self, message_id):
        return any(r["message_id"] == message_id
                   for r in self.data.get("imports", []))

    def record_import(self, message_id, ticket_id, source_name):
        self.data.setdefault("imports", []).append(
            {"message_id": message_id, "ticket": ticket_id,
             "source": source_name, "ts": now_iso()})
        self._audit("mail_import", ticket_id,
                    f"email imported from {source_name} -> {ticket_id}")
        self.save()

    # ---- tickets -------------------------------------------------
    def create_ticket(self, matter_id, channel, contact_from, subject,
                      body, due_hours=48):
        if self._write_gate is not None:
            self._write_gate()
        self.get_matter(matter_id)
        created = datetime.now(timezone.utc)
        t = {"id": self._next_id("T", self.data["tickets"]),
             "matter_id": matter_id, "channel": channel,
             "from": contact_from, "subject": subject, "body": body,
             "status": "New", "created_at": created.isoformat(timespec="seconds"),
             "due_at": (created + timedelta(hours=due_hours)).isoformat(timespec="seconds"),
             "timeline": [], "attachments": []}
        t["timeline"].append({"ts": t["created_at"], "kind": "created",
                              "visibility": "system",
                              "text": f"Intake via {channel} from {contact_from}: {subject}"})
        self.data["tickets"].append(t)
        self._audit("ticket_created", t["id"],
                    f"{t['id']} on {matter_id} via {channel}: {subject}")
        self.save()
        return t

    def get_ticket(self, ticket_id):
        for t in self.data["tickets"]:
            if t["id"] == ticket_id:
                return t
        raise KeyError(f"no ticket {ticket_id}")

    def set_status(self, ticket_id, new_status):
        t = self.get_ticket(ticket_id)
        if new_status not in ALLOWED[t["status"]]:
            raise ValueError(
                f"cannot move {ticket_id} from {t['status']} to {new_status}; "
                f"allowed: {ALLOWED[t['status']] or 'none (locked)'}")
        old = t["status"]
        t["status"] = new_status
        t["timeline"].append({"ts": now_iso(), "kind": "status",
                              "visibility": "system",
                              "text": f"Status {old} -> {new_status}"})
        self._audit("status", ticket_id, f"{old} -> {new_status}")
        self.save()
        return t

    def add_entry(self, ticket_id, visibility, text, actor="staff"):
        """visibility is 'internal' (note, never sent) or 'public' (reply)."""
        if visibility not in ("internal", "public"):
            raise ValueError("visibility must be 'internal' or 'public'")
        t = self.get_ticket(ticket_id)
        e = {"ts": now_iso(), "kind": "note" if visibility == "internal" else "reply",
             "visibility": visibility, "text": text, "actor": actor}
        t["timeline"].append(e)
        self._audit(e["kind"], ticket_id,
                    f"{visibility} entry by {actor}: {text[:60]}")
        self.save()
        return e

    # ---- attachments (mail-attachments slice, 2026-12-29) ----------
    def record_attachment(self, ticket_id, name, rel_path, size,
                          content_type):
        """File one attachment on a ticket. The bytes live in an
        ordinary folder under the data dir (attachments/<ticket>/);
        the ticket records the original name, where the file sits
        (path relative to the data dir), its size and its type."""
        t = self.get_ticket(ticket_id)
        t.setdefault("attachments", []).append(
            {"name": name, "file": rel_path, "size": size,
             "content_type": content_type})
        self._audit("attachment", ticket_id,
                    f"attachment filed on {ticket_id}: {name} "
                    f"({size} bytes)")
        self.save()
        return t

    # ---- chase list ----------------------------------------------
    def chase_list(self, at=None):
        at = at or datetime.now(timezone.utc)
        out = []
        for t in self.data["tickets"]:
            if t["status"] in ("Solved", "Closed"):
                continue
            due = datetime.fromisoformat(t["due_at"])
            if due < at:
                out.append(t)
        return sorted(out, key=lambda t: t["due_at"])

    # ---- SLA-lite clocks (F5 remainder, 2026-12-23) -------------------
    @staticmethod
    def first_reply_at(ticket):
        """Timestamp of the first public reply on a ticket, or None.
        A reply in this app is a saved record (never a send) — the
        clock measures how fast the office first answered on the
        record, which is the number intake lives or dies by."""
        for e in ticket["timeline"]:
            if e["kind"] == "reply":
                return e["ts"]
        return None

    def awaiting_first_reply(self):
        """Open tickets nobody has answered yet, oldest first — the
        list where new business quietly dies."""
        out = []
        for t in self.data["tickets"]:
            if t["status"] in ("Solved", "Closed"):
                continue
            if self.first_reply_at(t) is None:
                out.append(t)
        return sorted(out, key=lambda t: t["created_at"])

    def sla(self):
        """First-reply clocks for the dashboard. Computed from the
        same timelines the screens show — no separate numbers."""
        awaiting = self.awaiting_first_reply()
        waits = []
        for t in self.data["tickets"]:
            fr = self.first_reply_at(t)
            if fr is not None:
                created = datetime.fromisoformat(t["created_at"])
                answered = datetime.fromisoformat(fr)
                waits.append((answered - created).total_seconds() / 60.0)
        return {"awaiting_first_reply": len(awaiting),
                "oldest_awaiting_id": awaiting[0]["id"] if awaiting else None,
                "replied_tickets": len(waits),
                "first_reply_avg_minutes": (round(sum(waits) / len(waits), 1)
                                            if waits else None)}

    # ---- owner summary (dashboard) ---------------------------------
    def summary(self, at=None):
        """Counts for the owner dashboard. Computed from the same records
        the screens show — no separate numbers anywhere."""
        at = at or datetime.now(timezone.utc)
        by_status = {s: 0 for s in STATUSES}
        by_channel = {}
        for t in self.data["tickets"]:
            by_status[t["status"]] += 1
            by_channel[t["channel"]] = by_channel.get(t["channel"], 0) + 1
        chase = self.chase_list(at)
        return {"matters": len(self.data["matters"]),
                "tickets": len(self.data["tickets"]),
                "by_status": by_status,
                "by_channel": by_channel,
                "overdue": len(chase),
                "oldest_overdue_id": chase[0]["id"] if chase else None,
                "audit_events": len(self.data["audit"])}

    # ---- export ----------------------------------------------------
    def export_all(self, export_dir):
        """Writes every record as ordinary files + a zip. Returns (files, counts)."""
        os.makedirs(export_dir, exist_ok=True)
        tdir = os.path.join(export_dir, "tickets")
        os.makedirs(tdir, exist_ok=True)
        files = []
        for name, rows in (("matters.json", self.data["matters"]),
                           ("tickets.json", self.data["tickets"]),
                           ("audit.json", self.data["audit"])):
            p = os.path.join(export_dir, name)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(rows, f, indent=2, ensure_ascii=False)
            files.append(p)
        for t in self.data["tickets"]:
            m = self.get_matter(t["matter_id"])
            mf = self.matter_fields(m)
            facts = ["", "CLAIM FACTS on this file:"] + [
                f"{label}: {mf[k] or '(not recorded)'}"
                for k, label in CLAIM_FIELDS]
            miss = self.missing_facts(m)
            facts.append("Missing claim facts: "
                         + (", ".join(FIELD_LABELS[k] for k in miss)
                            if miss else "none — all core facts recorded"))
            atts = t.get("attachments") or []
            att_lines = []
            if atts:
                att_lines = ["", "ATTACHMENTS FILED WITH THIS TICKET:"] + [
                    f"- {a['name']} ({a['size']} bytes) — "
                    f"attachments/{t['id']}/{os.path.basename(a['file'])}"
                    for a in atts]
            lines = [f"Ticket {t['id']} — {t['subject']}",
                     f"Matter {m['id']}: {m['client']} — {m['name']}",
                     f"Channel: {t['channel']}  From: {t['from']}  Status: {t['status']}",
                     f"Created: {t['created_at']}  Due: {t['due_at']}"] \
                + facts + att_lines + ["", "BODY:", t["body"], "", "TIMELINE:"]
            for e in t["timeline"]:
                tag = {"internal": "INTERNAL NOTE", "public": "PUBLIC REPLY",
                       "system": "SYSTEM"}[e["visibility"]]
                lines.append(f"[{e['ts']}] {tag}: {e['text']}")
            p = os.path.join(tdir, f"{t['id']}.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            files.append(p)
            # The attachment files themselves ride along in the export.
            for a in t.get("attachments") or []:
                src = os.path.join(self.data_dir, a["file"])
                if not os.path.exists(src):
                    continue
                dst = os.path.join(export_dir, "attachments", t["id"],
                                   os.path.basename(a["file"]))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(src, "rb") as fsrc, open(dst, "wb") as fdst:
                    fdst.write(fsrc.read())
                files.append(dst)
        zpath = os.path.join(export_dir, "intake-export.zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p, os.path.relpath(p, export_dir))
        files.append(zpath)
        counts = {"matters": len(self.data["matters"]),
                  "tickets": len(self.data["tickets"]),
                  "audit_events": len(self.data["audit"]),
                  "files": len(files)}
        return files, counts
