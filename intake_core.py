"""LemIntake — local-first intake and ticket records, ordinary files only.

One ticket record per contact, linked to a matter/client, full audit
timeline, status lifecycle, internal-note vs public-reply split,
overdue chase list, one-click full export. No cloud, no network,
no sends. Storage is one JSON file the owner can read with any
text editor: <data_dir>/store.json
"""
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

STATUSES = ["New", "Open", "Pending", "Solved", "Closed"]
ALLOWED = {
    "New": ["Open"],
    "Open": ["Pending", "Solved"],
    "Pending": ["Open", "Solved"],
    "Solved": ["Closed", "Open"],   # Closed locks; Solved may reopen
    "Closed": [],
}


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

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def _audit(self, kind, ticket_id, text):
        self.data["audit"].append(
            {"ts": now_iso(), "kind": kind, "ticket": ticket_id, "text": text})

    def _next_id(self, prefix, rows):
        return f"{prefix}-{len(rows) + 1:03d}"

    # ---- matters -------------------------------------------------
    def create_matter(self, client, name):
        if self._write_gate is not None:
            self._write_gate()
        m = {"id": self._next_id("M", self.data["matters"]),
             "client": client, "name": name, "created_at": now_iso()}
        self.data["matters"].append(m)
        self._audit("matter_created", None, f"{m['id']}: {client} — {name}")
        self.save()
        return m

    def get_matter(self, matter_id):
        for m in self.data["matters"]:
            if m["id"] == matter_id:
                return m
        raise KeyError(f"no matter {matter_id}")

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
             "timeline": []}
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
            lines = [f"Ticket {t['id']} — {t['subject']}",
                     f"Matter {m['id']}: {m['client']} — {m['name']}",
                     f"Channel: {t['channel']}  From: {t['from']}  Status: {t['status']}",
                     f"Created: {t['created_at']}  Due: {t['due_at']}", "", "BODY:", t["body"], "", "TIMELINE:"]
            for e in t["timeline"]:
                tag = {"internal": "INTERNAL NOTE", "public": "PUBLIC REPLY",
                       "system": "SYSTEM"}[e["visibility"]]
                lines.append(f"[{e['ts']}] {tag}: {e['text']}")
            p = os.path.join(tdir, f"{t['id']}.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            files.append(p)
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
