"""LemIntake mail import.

Turns email files sitting in a LOCAL folder into tickets:

    python3 mail_import.py <mail_folder> [data_dir]

Reads .eml files and .mbox files from <mail_folder> — files only,
nothing is fetched from anywhere. Each message becomes one ticket on
the right matter, matched two ways, in this order:

1. CLAIM NUMBER — if the subject or body carries a claim number
   that exactly matches a claim number recorded on a matter, the
   message files onto that matter (even from a sender never seen
   before — a carrier's first letter lands on the right file).
2. SENDER — otherwise, a sender who already has a ticket here lands
   back on that same matter; a new sender starts a new matter.

Attachments ARE filed (2026-12-29): every file attached to a
message is saved, byte for byte, into the store's attachments
folder under the ticket it arrived on, listed on the ticket's page
and included in the full export. What the matcher does NOT do: it
never matches a partial claim number and never guesses from a
person's name. Every import is recorded in the store by Message-ID,
so importing the same folder twice never makes a ticket twice. A
file that cannot be read as mail is rejected politely — named in
the report and in import-log.txt in the mail folder — and the run
carries on with the next file.

This tool NEVER connects to a mailbox, an account, or the network.
It reads ordinary files in one folder on this machine. That is the
whole design: whoever runs the service saves mail files into the
folder (by hand, or from any mail program's export), then runs this.
"""
import hashlib
import mailbox
import os
import re
import sys
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intake_core import Store
from trial import enforce as trial_enforce, TrialBlocked


def _body_text(msg):
    """Plain-text body of a parsed message; HTML-only mail is reduced
    to its text so the ticket holds readable words, not tags."""
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
    except Exception:
        part = None
    if part is None:
        return ""
    try:
        text = part.get_content()
    except Exception:
        payload = part.get_payload(decode=True) or b""
        text = payload.decode("utf-8", errors="replace")
    if part.get_content_type() == "text/html":
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
    return text.strip()


def _parse_bytes(raw):
    return BytesParser(policy=policy.default).parsebytes(raw)


def _messages_in_file(path):
    """Yield (message, fallback_id_seed_bytes) for each message in a
    .eml or .mbox file. Raises on a file that cannot be opened/read."""
    if path.lower().endswith(".mbox"):
        box = mailbox.mbox(path)
        try:
            for msg in box:
                raw = msg.as_bytes()
                yield _parse_bytes(raw), raw
        finally:
            box.close()
    else:
        with open(path, "rb") as f:
            raw = f.read()
        yield _parse_bytes(raw), raw


def _safe_name(raw, fallback):
    """A filename safe to write on any disk: basename only, plain
    characters only, never empty."""
    name = os.path.basename((raw or "").strip())
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or fallback


def _file_attachments(store, msg, ticket):
    """Save every attachment on msg under the ticket it arrived on
    and record each one on the ticket. Returns the list of filed
    attachment records (possibly empty)."""
    filed = []
    try:
        parts = list(msg.iter_attachments())
    except Exception:
        return filed
    if not parts:
        return filed
    adir = os.path.join(store.data_dir, "attachments", ticket["id"])
    os.makedirs(adir, exist_ok=True)
    for i, part in enumerate(parts):
        payload = part.get_payload(decode=True)
        if payload is None:
            continue
        name = _safe_name(part.get_filename(),
                          f"attachment-{i + 1}")
        base, ext = os.path.splitext(name)
        candidate, n = name, 2
        while os.path.exists(os.path.join(adir, candidate)):
            candidate = f"{base}-{n}{ext}"
            n += 1
        with open(os.path.join(adir, candidate), "wb") as f:
            f.write(payload)
        rec = {"name": part.get_filename() or candidate,
               "file": f"attachments/{ticket['id']}/{candidate}",
               "size": len(payload),
               "content_type": part.get_content_type()}
        store.record_attachment(ticket["id"], rec["name"], rec["file"],
                                rec["size"], rec["content_type"])
        filed.append(rec)
    return filed


def import_folder(store, mail_dir):
    """Import every .eml/.mbox file in mail_dir into store.
    Returns a report dict: imported / duplicates / rejected lists.
    The whole run is one store batch: store.json is written once at
    the end, not once per message — a folder of 50 emails used to
    pay the full-file write 50+ times. If the trial gate stops the
    run, the messages already imported in it are still written."""
    with store.batch():
        return _import_folder_batched(store, mail_dir)


def _import_folder_batched(store, mail_dir):
    report = {"imported": [], "duplicates": [], "rejected": [],
              "blocked": []}
    names = sorted(n for n in os.listdir(mail_dir)
                   if n.lower().endswith((".eml", ".mbox")))
    for name in names:
        path = os.path.join(mail_dir, name)
        try:
            msgs = list(_messages_in_file(path))
        except Exception as e:
            report["rejected"].append(
                {"file": name, "reason": f"could not be read as mail ({e})"})
            continue
        if not msgs:
            report["rejected"].append(
                {"file": name, "reason": "no message found in the file"})
            continue
        for msg, raw in msgs:
            from_name, from_addr = parseaddr(str(msg.get("From", "")))
            subject = str(msg.get("Subject", "")).strip() or "(no subject)"
            body = _body_text(msg)
            if not from_addr:
                report["rejected"].append(
                    {"file": name,
                     "reason": "no sender address — cannot file it "
                               "on anyone's matter"})
                continue
            mid = str(msg.get("Message-ID", "")).strip()
            if not mid:
                mid = "sha256:" + hashlib.sha256(raw).hexdigest()
            if store.import_seen(mid):
                report["duplicates"].append(
                    {"file": name, "message_id": mid})
                continue
            by_claim = store.find_matter_by_claim_number_in_text(
                subject + "\n" + body)
            matter = by_claim or store.find_matter_by_email(from_addr)
            via = "claim number" if by_claim else "sender"
            try:
                if matter is None:
                    matter = store.create_matter(
                        from_name or from_addr, subject)
                ticket = store.create_ticket(
                    matter["id"], "email",
                    f"{from_name} <{from_addr}>" if from_name else from_addr,
                    subject, body or "(no body text in the email)",
                    due_hours=48)
                filed = _file_attachments(store, msg, ticket)
            except TrialBlocked:
                # Trial ended: no new ticket, and NOT recorded as
                # imported — the same file imports cleanly once the
                # subscription is on. Records already here are untouched.
                report["blocked"].append(
                    {"file": name, "message_id": mid,
                     "reason": "free trial has ended — no new tickets "
                               "until the subscription is on "
                               "($69 a month)"})
                continue
            store.record_import(mid, ticket["id"], name)
            report["imported"].append(
                {"file": name, "ticket": ticket["id"],
                 "matter": matter["id"], "message_id": mid, "via": via,
                 "attachments": [a["name"] for a in filed]})
    return report


def write_log(mail_dir, report):
    log_path = os.path.join(mail_dir, "import-log.txt")
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    lines = [f"--- import run {ts} ---"]
    for r in report["imported"]:
        line = (f"IMPORTED  {r['file']} -> {r['ticket']} "
                f"on {r['matter']} (message-id {r['message_id']}); "
                f"filed by {r.get('via', 'sender')}")
        if r.get("attachments"):
            line += ("; attachments filed: "
                     + ", ".join(r["attachments"]))
        lines.append(line)
    for r in report["duplicates"]:
        lines.append(f"SKIPPED   {r['file']} — already imported before "
                     f"(message-id {r['message_id']}); no second ticket made")
    for r in report["rejected"]:
        lines.append(f"REJECTED  {r['file']} — {r['reason']}")
    for r in report.get("blocked", []):
        lines.append(f"BLOCKED   {r['file']} — {r['reason']}; "
                     f"not imported, run this again after subscribing")
    if not any((report["imported"], report["duplicates"],
                report["rejected"], report.get("blocked", []))):
        lines.append("No .eml or .mbox files in the folder — nothing to do.")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return log_path


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    mail_dir = argv[1]
    data_dir = argv[2] if len(argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "data")
    if not os.path.isdir(mail_dir):
        print(f"That folder is not here: {mail_dir}")
        return 2
    store = Store(data_dir,
                  write_gate=lambda: trial_enforce(data_dir))
    report = import_folder(store, mail_dir)
    log_path = write_log(mail_dir, report)
    print(f"Imported:  {len(report['imported'])} new ticket(s)")
    for r in report["imported"]:
        line = (f"  {r['file']} -> {r['ticket']} on matter {r['matter']} "
                f"(filed by {r.get('via', 'sender')})")
        if r.get("attachments"):
            line += ("; attachments filed: "
                     + ", ".join(r["attachments"]))
        print(line)
    print(f"Skipped:   {len(report['duplicates'])} already imported before")
    print(f"Rejected:  {len(report['rejected'])} file(s) could not be used")
    if report.get("blocked"):
        print(f"Blocked:   {len(report['blocked'])} file(s) — free trial "
              f"has ended; no new tickets until the subscription is on "
              f"($69 a month). Nothing was lost: run this again after "
              f"subscribing and they import then.")
    for r in report["rejected"]:
        print(f"  {r['file']} — {r['reason']}")
    print(f"Full log:  {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
