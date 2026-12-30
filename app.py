"""LemIntake screens. Run: python3 app.py [port] [data_dir]
Open http://127.0.0.1:8790/ — big text, phone-friendly, one job per screen.
Click X, get X: every button does exactly what its label says.
LemIntake never sends anything. A "reply to client" is a saved record.
"""
import html
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

try:
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover - very old Python
    LOCAL_TZ = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from intake_core import (Store, ALLOWED, TEMPLATES, CLAIM_FIELDS,
                         FIELD_LABELS, PERILS)
from trial import status as trial_status, enforce as trial_enforce, TrialBlocked

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
DATA = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data")
# The free-trial gate guards NEW matters/tickets only. Reading,
# working existing tickets, and exporting are never gated.
store = Store(DATA, write_gate=lambda: trial_enforce(DATA))

CHANNEL_WORDS = {"email": "Email", "phone": "Phone", "web": "Website",
                 "walk-in": "Walk-in"}

CSS = """
*{box-sizing:border-box}
body{font-family:system-ui,Arial,sans-serif;font-size:21px;line-height:1.5;
margin:0;background:#f4f6f8;color:#14202b}
.wrap{margin:0 auto;max-width:720px;padding:0 16px 32px}
header{background:#14202b;color:#fff;margin:0 -16px;padding:14px 16px 10px}
header .brand{font-size:27px;font-weight:800;letter-spacing:.2px}
header .brand span{color:#7fd1a8}
nav{margin-top:8px}
nav a{display:inline-block;color:#fff;text-decoration:none;font-size:19px;
padding:8px 12px;margin:0 6px 6px 0;border:1px solid #44586c;border-radius:8px}
nav a:hover{background:#22384c}
h1{font-size:29px;margin:20px 0 4px}
h2{font-size:24px;margin:24px 0 6px}
.sub{color:#44586c;margin:0 0 10px}
a.btn,button{display:block;width:100%;text-align:center;font-size:22px;
font-weight:700;padding:16px;margin:10px 0;border-radius:12px;
border:2px solid #14202b;background:#14202b;color:#fff;text-decoration:none;
cursor:pointer}
a.btn.light,button.light{background:#fff;color:#14202b}
a.btn:hover,button:hover{opacity:.88}
.card{background:#fff;border:1px solid #d5dde4;border-radius:12px;
padding:14px 16px;margin:10px 0;box-shadow:0 1px 3px rgba(20,32,43,.08)}
.card a{color:#0b5cad}
.pill{display:inline-block;font-weight:700;font-size:18px;padding:2px 12px;
border-radius:999px;background:#e8edf1;color:#14202b}
.pill.New{background:#dbeafe}.pill.Open{background:#fef3c7}
.pill.Pending{background:#ede9fe}.pill.Solved{background:#dcfce7}
.pill.Closed{background:#e5e7eb;color:#555}
.badge{display:inline-block;font-weight:800;font-size:18px;padding:2px 12px;
border-radius:999px;background:#b00020;color:#fff}
.internal{background:#fff8d6;border-color:#d9b23a}
.public{background:#e9f9ee;border-color:#4caf6d}
.system{background:#f4f6f8;color:#44586c}
input,select,textarea{font-size:21px;width:100%;padding:12px;margin:6px 0 16px;
border:2px solid #93a5b5;border-radius:10px;background:#fff}
input:focus,select:focus,textarea:focus{outline:3px solid #7fb3e0;border-color:#0b5cad}
label{font-weight:700}
.hint{font-weight:400;color:#44586c;font-size:19px;margin:-8px 0 14px}
.stat{display:inline-block;background:#fff;border:1px solid #d5dde4;
border-radius:12px;padding:12px 18px;margin:6px 8px 6px 0;min-width:130px;
text-align:center;box-shadow:0 1px 3px rgba(20,32,43,.08)}
.stat b{display:block;font-size:32px}
footer{color:#66788a;font-size:18px;margin-top:28px;border-top:1px solid #d5dde4;
padding-top:10px}
.err{background:#fdecec;border:2px solid #b00020;border-radius:12px;
padding:12px 16px;color:#7a0016}
.trial{background:#e9f9ee;border:2px solid #4caf6d;border-radius:12px;
padding:12px 16px;margin:14px 0 0;font-weight:700}
.trial.over{background:#fff8d6;border-color:#d9b23a}
"""


def fmt_dt(iso):
    """'2026-12-19T15:04:00+00:00' -> 'Dec 19, 2026 · 10:04 AM ET'."""
    try:
        dt = datetime.fromisoformat(iso)
        if LOCAL_TZ is not None and dt.tzinfo is not None:
            dt = dt.astimezone(LOCAL_TZ)
        return dt.strftime("%b %d, %Y · %I:%M %p").replace(" 0", " ")
    except Exception:
        return iso


def fmt_date(iso):
    """'2026-12-19' -> 'Dec 19, 2026' (a plain calendar date)."""
    try:
        return datetime.fromisoformat(iso).strftime("%b %d, %Y").replace(" 0", " ")
    except Exception:
        return iso


def fact_value(key, value):
    if not value:
        return "<i>not recorded yet</i>"
    if key == "date_of_loss":
        return html.escape(fmt_date(value))
    return html.escape(value)


def fact_block(m):
    """The claim facts on one client's file, as a clean block —
    plus the gap list naming the core facts still missing."""
    mf = Store.matter_fields(m)
    rows = "".join(
        f"<b>{html.escape(label)}:</b> {fact_value(k, mf[k])}<br>"
        for k, label in CLAIM_FIELDS)
    miss = store.missing_facts(m)
    if miss:
        gap = ("<p><b>Missing claim facts:</b> "
               + ", ".join(html.escape(FIELD_LABELS[k]) for k in miss)
               + " — fill them in below as they come in.</p>")
    else:
        gap = "<p><b>All core claim facts are on this file.</b></p>"
    return f"<div class='card'><h2>Claim facts</h2>{rows}{gap}</div>"


def field_inputs(values):
    """One labelled input per claim fact, pre-filled from values.
    Peril is a pick-list — the approved list only."""
    out = ""
    for k, label in CLAIM_FIELDS:
        v = html.escape(values.get(k, ""), quote=True)
        if k == "peril":
            opts = "<option value=''>— not recorded —</option>" + "".join(
                f"<option{' selected' if p == values.get(k) else ''}>{p}</option>"
                for p in PERILS)
            out += f"<label>{html.escape(label)}</label><select name='f_{k}'>{opts}</select>"
        elif k == "date_of_loss":
            out += (f"<label>{html.escape(label)}</label>"
                    f"<input type='date' name='f_{k}' value='{v}'>")
        elif k == "coinsured_email":
            out += (f"<label>{html.escape(label)}</label>"
                    f"<input type='email' name='f_{k}' value='{v}'>")
        elif k == "phone":
            out += (f"<label>{html.escape(label)}</label>"
                    f"<input type='tel' name='f_{k}' value='{v}'>")
        else:
            out += (f"<label>{html.escape(label)}</label>"
                    f"<input name='f_{k}' value='{v}'>")
    return out


def page(title, body):
    ts = trial_status(DATA)
    banner = (f"<div class='trial{' over' if not ts['active'] else ''}'>"
              f"{html.escape(ts['banner'])}</div>")
    return (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)} · LemIntake</title>"
            f"<style>{CSS}</style></head><body><div class='wrap'>"
            f"<header><div class='brand'>Lem<span>Intake</span></div>"
            f"<nav><a href='/'>Tickets</a><a href='/new'>New Ticket</a>"
            f"<a href='/dashboard'>Dashboard</a><a href='/chase'>Chase List</a>"
            f"<a href='/export'>Export</a></nav></header>"
            f"{banner}"
            f"{body}"
            f"<footer>LemIntake runs on this machine only. Your records stay "
            f"here — nothing is sent anywhere by this app.</footer>"
            f"</div></body></html>")


def start_here_card():
    """The first-run card: shown only while the store is completely
    empty (no client files, no tickets). Three steps, plain words —
    the screen a brand-new owner meets instead of a blank list."""
    if store.data["matters"] or store.data["tickets"]:
        return ""
    return """<div class='card'><h2>Start here — your first three steps</h2>
<p><b>1. Someone contacts you?</b> Tap <b>New Ticket</b> below. One
form puts the contact on that client's file — with the claim facts
you know now; anything missing is named on the file until you fill
it in.</p>
<p><b>2. Work the Chase List.</b> Every ticket carries a due time.
Anything overdue shows up there and on this screen with a red
OVERDUE badge, so nothing waits in the dark.</p>
<p><b>3. Your records are yours.</b> Tap <b>Export All Data</b> any
time for a full copy of everything — every file, every ticket,
every attachment. Nothing here is ever sent anywhere.</p></div>"""


def home(claim="", peril=""):
    chase = store.chase_list()
    filtering = bool(claim or peril)
    rows = ""
    for t in reversed(store.data["tickets"]):
        m = store.get_matter(t["matter_id"])
        mf = Store.matter_fields(m)
        if claim and claim.lower() not in mf["claim_number"].lower():
            continue
        if peril and mf["peril"] != peril:
            continue
        od = " <span class='badge'>OVERDUE</span>" if t in chase else ""
        rows += (f"<div class='card'><a href='/ticket/{t['id']}'>"
                 f"<b>{t['id']} — {html.escape(t['subject'])}</b></a>{od}<br>"
                 f"{html.escape(m['client'])} · "
                 f"<span class='pill {t['status']}'>{t['status']}</span> · "
                 f"Due {fmt_dt(t['due_at'])}</div>")
    if not rows:
        if filtering:
            rows = ("<div class='card'><b>No tickets match that filter.</b><br>"
                    "<a href='/'>Show everything</a></div>")
        else:
            rows = ("<div class='card'><b>No tickets yet.</b><br>When someone "
                    "contacts you, tap <b>New Ticket</b> and it lands here — on "
                    "that client's file, with a due time so nothing gets lost.</div>")
    peril_opts = "<option value=''>Any peril</option>" + "".join(
        f"<option{' selected' if p == peril else ''}>{p}</option>"
        for p in PERILS)
    filter_form = f"""
<form method='get' action='/'>
<label>Find by claim number</label>
<input name='claim' value="{html.escape(claim, quote=True)}">
<label>Find by peril</label><select name='peril'>{peril_opts}</select>
<button type='submit'>Filter the list</button></form>"""
    if trial_status(DATA)["active"]:
        new_btn = "<a class='btn' href='/new'>New Ticket</a>"
    else:
        new_btn = ("<div class='card'><b>The free trial has ended, so new "
                   "tickets are off.</b><br>Everything you already recorded "
                   "is below — open it, work it, or export all of it any "
                   "time. To take new tickets again: $69 a month.</div>")
    return page("Tickets", f"""
<h1>LemIntake — Tickets</h1>
<p class='sub'>Every contact becomes one ticket, on the right client's file.</p>
{filter_form}
{new_btn}
<a class='btn light' href='/dashboard'>Dashboard (the whole desk)</a>
<a class='btn light' href='/chase'>Chase List ({len(chase)} overdue)</a>
<a class='btn light' href='/export'>Export All Data (one click)</a>
{start_here_card()}
{rows}""")


def new_form(error="", tpl=None):
    opts = "".join(
        f"<option value='{m['id']}'>{m['id']} — {html.escape(m['client'])} · "
        f"{html.escape(m['name'])}</option>" for m in store.data["matters"])
    starters = "".join(
        f"<a class='btn light' href='/new?template={t['id']}'>"
        f"{html.escape(t['name'])}</a>" for t in TEMPLATES)
    chan = tpl["channel"] if tpl else "email"
    chans = "".join(
        f"<option{' selected' if c == chan else ''}>{c}</option>"
        for c in ("email", "phone", "web", "walk-in"))
    return page("New Ticket", f"""
<h1>New Ticket</h1>
<p class='sub'>One contact, one ticket. Pick a starter to pre-fill the form,
or just type.</p>
{starters}
{('<div class=err>'+html.escape(error)+'</div>') if error else ''}
<form method='post' action='/new'>
<label>Client's file</label>
<select name='matter_id'>{opts}</select>
<p class='hint'>Pick the client's file above — or start a new one:</p>
<label>New file — client name</label><input name='new_client'>
<label>New file — what it is about</label><input name='new_name'>
<p class='hint'>Claim facts for the new file — fill in what you know
now. Anything left blank is named on the client's file page as still
missing, and you can add it there any time:</p>
{field_inputs({})}
<label>How they reached us</label><select name='channel'>{chans}</select>
<label>Who contacted us</label><input name='contact_from' required>
<label>Subject</label><input name='subject' required
 value="{html.escape(tpl['subject']) if tpl else ''}">
<label>What they said</label><textarea name='body' rows='4'>"""
            f"{html.escape(tpl['body']) if tpl else ''}</textarea>"
            f"""
<label>Chase this if no answer in (hours)</label>
<input name='due_hours' value='{tpl['due_hours'] if tpl else 48}'>
<button type='submit'>Create Ticket</button></form>
<a class='btn light' href='/'>Back to Tickets</a>""")


def fmt_size(n):
    """Bytes as plain words: 850 bytes / 12 KB / 1.2 MB."""
    if n < 1024:
        return f"{n} bytes"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def fmt_span(minutes):
    """Minutes as plain words: 45m / 2h 05m / 1d 3h."""
    m = int(round(minutes))
    if m < 60:
        return f"{m}m"
    if m < 60 * 24:
        return f"{m // 60}h {m % 60:02d}m"
    return f"{m // (60 * 24)}d {(m % (60 * 24)) // 60}h"


def first_reply_line(t):
    """The SLA-lite clock for one ticket, in plain words."""
    fr = store.first_reply_at(t)
    created = datetime.fromisoformat(t["created_at"])
    if fr is not None:
        mins = (datetime.fromisoformat(fr) - created).total_seconds() / 60.0
        return f"First reply after {fmt_span(mins)}"
    if t["status"] in ("Solved", "Closed"):
        return "No first reply was recorded"
    wait = (datetime.now(timezone.utc) - created).total_seconds() / 60.0
    return f"Not yet — waiting {fmt_span(wait)} so far"


def attachments_card(t):
    """Files that arrived with this ticket (mail attachments), each
    one a tap-to-download link. The files live on this machine, in
    the data folder — nothing is uploaded anywhere."""
    atts = t.get("attachments") or []
    if not atts:
        return ""
    rows = "".join(
        f"<br><a href='/files/{t['id']}/"
        f"{html.escape(os.path.basename(a['file']), quote=True)}'>"
        f"{html.escape(a['name'])}</a> ({fmt_size(a['size'])})"
        for a in atts)
    return (f"<div class='card'><b>Attachments filed with this "
            f"ticket:</b>{rows}<br><small>Saved on this machine, "
            f"with this ticket. Tap a name to download the file."
            f"</small></div>")


def ticket_page(tid):
    t = store.get_ticket(tid)
    m = store.get_matter(t["matter_id"])
    chase = store.chase_list()
    od = " <span class='badge'>OVERDUE</span>" if t in chase else ""
    events = ""
    for e in t["timeline"]:
        label = {"internal": "PRIVATE NOTE — never sent",
                 "public": "REPLY TO CLIENT — saved here, not sent",
                 "system": "RECORD"}[e["visibility"]]
        events += (f"<div class='card {e['visibility']}'><span class='pill'>{label}</span><br>"
                   f"{html.escape(e['text'])}<br><small>{fmt_dt(e['ts'])}</small></div>")
    nxt = ALLOWED[t["status"]]
    buttons = "".join(
        f"<form method='post' action='/ticket/{tid}/status'>"
        f"<input type='hidden' name='status' value='{s}'>"
        f"<button type='submit'>Move to {s}</button></form>" for s in nxt)
    if not buttons:
        buttons = ("<div class='card'><b>Closed. This ticket is locked</b> — "
                   "a closed ticket cannot be changed or quietly rewritten.</div>")
    return page(tid, f"""
<h1>{t['id']} — {html.escape(t['subject'])}</h1>
<div class='card'><b>Client file:</b> <a href='/matter/{m['id']}'>{m['id']} — {html.escape(m['client'])} · {html.escape(m['name'])}</a><br>
<b>Status:</b> <span class='pill {t['status']}'>{t['status']}</span>{od} ·
<b>How:</b> {CHANNEL_WORDS.get(t['channel'], html.escape(t['channel']))}<br>
<b>From:</b> {html.escape(t['from'])} · <b>Due:</b> {fmt_dt(t['due_at'])}<br>
<b>First reply:</b> {first_reply_line(t)}</div>
<div class='card'><b>What they said:</b><br>{html.escape(t['body'])}</div>
{attachments_card(t)}
{buttons}
<h2>Add to this ticket</h2>
<form method='post' action='/ticket/{tid}/add'>
<label>Kind</label><select name='visibility'>
<option value='internal'>Private note (office only, never sent)</option>
<option value='public'>Reply to client (saved here — this app does not send)</option></select>
<label>Write it here</label><textarea name='text' rows='3' required></textarea>
<button type='submit'>Add Entry</button></form>
<h2>Timeline — everything that happened, in order</h2>
{events}
<a class='btn light' href='/'>Back to Tickets</a>""")


def matter_page(mid):
    m = store.get_matter(mid)
    mf = Store.matter_fields(m)
    tickets = "".join(
        f"<div class='card'><a href='/ticket/{t['id']}'><b>{t['id']} — "
        f"{html.escape(t['subject'])}</b></a> · "
        f"<span class='pill {t['status']}'>{t['status']}</span></div>"
        for t in reversed(store.data["tickets"])
        if t["matter_id"] == mid)
    return page(f"Client file {mid}", f"""
<h1>{mid} — {html.escape(m['client'])}</h1>
<p class='sub'>{html.escape(m['name'])}</p>
{fact_block(m)}
<h2>Record or fix the claim facts</h2>
<form method='post' action='/matter/{mid}/facts'>
{field_inputs(mf)}
<button type='submit'>Save the claim facts</button></form>
<h2>Tickets on this file</h2>
{tickets or "<div class='card'>No tickets on this file yet.</div>"}
<a class='btn light' href='/'>Back to Tickets</a>""")


def dashboard_page():
    s = store.summary()
    sla = store.sla()
    if sla["awaiting_first_reply"]:
        awaiting = (f"<p><span class='badge'>{sla['awaiting_first_reply']} "
                    f"WAITING FOR A FIRST REPLY</span> Oldest is "
                    f"<a href='/ticket/{sla['oldest_awaiting_id']}'>"
                    f"{sla['oldest_awaiting_id']}</a>.</p>")
    else:
        awaiting = "<p>Every open ticket has a first reply. Good.</p>"
    if sla["first_reply_avg_minutes"] is not None:
        awaiting += (f"<p>First replies so far average "
                     f"<b>{fmt_span(sla['first_reply_avg_minutes'])}</b> "
                     f"across {sla['replied_tickets']} answered ticket(s).</p>")
    if s["overdue"]:
        overdue = (f"<p><span class='badge'>{s['overdue']} OVERDUE</span> "
                   f"Oldest is <a href='/ticket/{s['oldest_overdue_id']}'>"
                   f"{s['oldest_overdue_id']}</a>.</p>"
                   f"<a class='btn' href='/chase'>Open the Chase List</a>")
    else:
        overdue = "<p>Nothing overdue. You're caught up.</p>"
    gap_rows = ""
    for m in store.data["matters"]:
        miss = store.missing_facts(m)
        if miss:
            gap_rows += (
                f"<div class='card'><a href='/matter/{m['id']}'>"
                f"<b>{m['id']} — {html.escape(m['client'])}</b></a><br>"
                f"Missing claim facts: "
                f"{', '.join(html.escape(FIELD_LABELS[k]) for k in miss)}</div>")
    if store.data["matters"] and not gap_rows:
        gap_rows = ("<div class='card'>Every client's file has its core "
                    "claim facts. Good.</div>")
    gaps = f"<h2>Missing claim facts</h2>{gap_rows}" if store.data["matters"] else ""
    status_rows = "".join(
        f"<div class='card'><span class='pill {k}'></span> <b>{k}:</b> {v}</div>"
        for k, v in s["by_status"].items())
    channel_rows = "".join(
        f"<div class='card'><b>{CHANNEL_WORDS.get(k, html.escape(k))}:</b> {v}</div>"
        for k, v in sorted(s["by_channel"].items())) or "<p>No tickets yet.</p>"
    return page("Dashboard", f"""
<h1>Dashboard — the whole desk on one screen</h1>
<div class='card'><b>{s['matters']}</b> matters · <b>{s['tickets']}</b> tickets ·
<b>{s['audit_events']}</b> audit events logged</div>
<h2>Needs chasing</h2>
{overdue}
<h2>Waiting for a first reply</h2>
{awaiting}
{gaps}
<h2>Tickets by status</h2>
{status_rows}
<h2>Tickets by how people reach you</h2>
{channel_rows}
<a class='btn light' href='/'>Back to Tickets</a>""")


def chase_page():
    chase = store.chase_list()
    rows = "".join(
        f"<div class='card'><a href='/ticket/{t['id']}'><b>{t['id']} — "
        f"{html.escape(t['subject'])}</b></a> <span class='badge'>OVERDUE</span><br>"
        f"Due {fmt_dt(t['due_at'])} · Status {html.escape(t['status'])}</div>"
        for t in chase)
    return page("Chase List", f"<h1>Chase List — overdue, oldest first</h1>"
                f"<p class='sub'>These are waiting on us. Work them top to bottom.</p>"
                f"{rows or '<div class=card><b>Nothing overdue.</b> You are caught up.</div>'}"
                f"<a class='btn light' href='/'>Back to Tickets</a>")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/html", code=200, extra=None):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        try:
            if p == "/":
                q = parse_qs(u.query)
                self._send(home(claim=q.get("claim", [""])[0],
                                peril=q.get("peril", [""])[0]))
            elif p.startswith("/matter/"):
                self._send(matter_page(p.split("/")[2]))
            elif p == "/new":
                if not trial_status(DATA)["active"]:
                    self._send(page("Trial ended", """
<h1>The free trial has ended</h1>
<div class='card'>No new tickets until the subscription is on:
<b>$69 a month</b>. Nothing you recorded is locked — every ticket
still opens, and the full export below always works.</div>
<a class='btn' href='/export'>Export All Data (one click)</a>
<a class='btn light' href='/'>Back to Tickets</a>"""))
                    return
                q = parse_qs(u.query)
                tpl = None
                if q.get("template"):
                    tpl = next((t for t in TEMPLATES
                                if t["id"] == q["template"][0]), None)
                self._send(new_form(tpl=tpl))
            elif p == "/chase":
                self._send(chase_page())
            elif p == "/dashboard":
                self._send(dashboard_page())
            elif p.startswith("/ticket/"):
                self._send(ticket_page(p.split("/")[2]))
            elif p.startswith("/files/"):
                parts = p.split("/")
                t = store.get_ticket(parts[2])
                want = parts[3]
                att = next((a for a in t.get("attachments") or []
                            if os.path.basename(a["file"]) == want), None)
                if att is None:
                    raise KeyError(f"no attachment {want} on {t['id']}")
                with open(os.path.join(DATA, att["file"]), "rb") as f:
                    self._send(f.read(),
                               att["content_type"] or "application/octet-stream",
                               200, {"Content-Disposition":
                                     f"attachment; filename={want}"})
            elif p == "/export":
                edir = os.path.join(DATA, "export")
                _, counts = store.export_all(edir)
                with open(os.path.join(edir, "intake-export.zip"), "rb") as f:
                    self._send(f.read(), "application/zip", 200,
                               {"Content-Disposition":
                                "attachment; filename=intake-export.zip"})
            else:
                self._send(page("Not found",
                                "<h1>Not found</h1><p>That page is not here.</p>"
                                "<a class='btn light' href='/'>Back to Tickets</a>"),
                           code=404)
        except KeyError as e:
            self._send(page("Not found",
                            f"<h1>{html.escape(str(e))}</h1>"
                            "<a class='btn light' href='/'>Back to Tickets</a>"),
                       code=404)

    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length", 0))
        form = {k: v[0] for k, v in
                parse_qs(self.rfile.read(n).decode()).items()}
        try:
            if p == "/new":
                mid = form.get("matter_id", "")
                if form.get("new_client"):
                    fields = {k: form.get(f"f_{k}", "")
                              for k in FIELD_LABELS}
                    mid = store.create_matter(form["new_client"],
                                              form.get("new_name", ""),
                                              fields=fields)["id"]
                t = store.create_ticket(mid, form["channel"], form["contact_from"],
                                        form["subject"], form.get("body", ""),
                                        float(form.get("due_hours", 48)))
                self._send("", code=303, extra={"Location": f"/ticket/{t['id']}"})
            elif p.startswith("/matter/") and p.endswith("/facts"):
                # Filling in an existing file's facts is never gated:
                # facts are data, not a new matter or ticket.
                mid = p.split("/")[2]
                fields = {k: form.get(f"f_{k}", "") for k in FIELD_LABELS
                          if f"f_{k}" in form}
                store.update_matter_fields(mid, fields)
                self._send("", code=303, extra={"Location": f"/matter/{mid}"})
            elif p.startswith("/ticket/") and p.endswith("/status"):
                tid = p.split("/")[2]
                store.set_status(tid, form["status"])
                self._send("", code=303, extra={"Location": f"/ticket/{tid}"})
            elif p.startswith("/ticket/") and p.endswith("/add"):
                tid = p.split("/")[2]
                store.add_entry(tid, form["visibility"], form["text"])
                self._send("", code=303, extra={"Location": f"/ticket/{tid}"})
            else:
                self._send(page("Not found", "<h1>Not found</h1>"), code=404)
        except TrialBlocked as e:
            self._send(page("Trial ended",
                            f"<h1>The free trial has ended</h1><div class='err'>"
                            f"{html.escape(str(e))}</div>"
                            "<a class='btn' href='/export'>Export All Data "
                            "(one click)</a>"
                            "<a class='btn light' href='/'>Back to Tickets</a>"),
                       code=403)
        except (ValueError, KeyError) as e:
            self._send(page("Problem",
                            f"<h1>That did not work</h1><div class='err'>"
                            f"{html.escape(str(e))}</div>"
                            "<a class='btn light' href='/'>Back to Tickets</a>"),
                       code=400)


if __name__ == "__main__":
    print(f"LemIntake on http://127.0.0.1:{PORT}/  data={DATA}")
    HTTPServer(("127.0.0.1", PORT), H).serve_forever()
