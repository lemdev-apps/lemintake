# LemIntake — Start Here (one page)

**Every contact on the right client's file, chased and provable, on
your own machine.** For the owner or office manager of a small firm
who loses money when a contact isn't written down.

**What it is:** every contact your office gets becomes one ticket, on the
right client's file, with a due time — so nothing gets lost and you can
prove what happened, in order. It runs on your own machine. Nothing is
sent anywhere by this app; a "reply to client" is a saved record you can
read back, not a message that goes out.

## The free trial (the whole deal, in plain words)
**Free for 3 days. Then $69.00 a month, flat for your whole firm.
Cancel before day 3 and you pay nothing.** The clock starts the first
time you run it, and every screen shows how many free days are left.
On day 4 the app stops taking *new* tickets — but everything you
already recorded stays fully open: read it, work it, export all of
it, free, forever. Your records are never held hostage. To start the
$69 month, use the payment link at store.lemdev.com (the same 3 free
days are on the link) — a person sets you up the same day. Questions:
desk@lemdev.com. Check the trial itself: `python3 test_trial.py`
(15 checks).

## Run it
1. You need Python 3 on the machine (Mac and most Linux have it;
   Windows: python.org — this is the one setup step, said plainly).
2. Copy this folder anywhere, e.g. your Documents folder.
3. Start it one step: double-click **Start-LemIntake.command**
   (Mac) or **Start-LemIntake.bat** (Windows), or run
   `bash start-lemintake.sh` (Linux). Your browser opens on the
   app by itself. (Mac: if it warns the file is from an
   unidentified developer, right-click the file and choose Open,
   once.) By hand instead: in that folder run `python3 app.py`,
   then open http://127.0.0.1:8790/ yourself.
4. The first screen is a short **Start here** card — three steps
   and you're working. It steps aside once your first ticket
   exists.
5. Stop it: close the starter window / Ctrl-C. Your records are in
   `data/store.json` — one file you can open and read yourself.

## The seven screens
- **Tickets** (home) — everything on the desk, newest first. One tap
  takes you to any ticket. Two filters at the top: find by claim
  number, or by peril.
- **New Ticket** — one form per contact. Pick a starter (first call,
  damage reported, documents needed, client asking for an update) to
  pre-fill it, or just type. Pick the client's file, or type a new
  client to start a new file — and fill in the claim facts you
  already know (you can add the rest later, on the client's file).
- **Ticket** — the whole story of one contact: what they said, the
  status buttons, your private notes (never sent) kept apart from
  replies to the client (saved here — the app does not send), any
  files that arrived attached to its email (listed by name and
  size — tap one to download it back), and the
  timeline of everything that happened, in order. When a ticket is
  Closed it locks — nobody can quietly rewrite it.
- **Client File** — one client's page: the claim facts as real
  fields (insured name exactly as on the policy, date of loss,
  peril, claim number, policy, mortgagee, deductible, and more), a
  "Missing claim facts" list naming which core facts are still
  blank, a form to record or fix the facts, and every ticket on the
  file. Peril is picked from a short list only: wind, water, fire,
  hail, lightning, other. Filling in facts on a file you already
  have works even after the free days end — facts are your data,
  never locked.
- **Chase List** — what is overdue, oldest first. Work it top to bottom.
- **Dashboard** — the whole desk on one screen: how many files, how
  many tickets, what is overdue, who is still waiting for a
  first reply (and how long first replies take), which files are
  missing claim facts, how people reach you.
- **Export** — one click downloads a zip with every record as plain
  readable files, claim facts and attachment files included. Your
  data is yours: take it and leave any time.

## Honest limits (said up front)
- Email arrives as files: save `.eml`/`.mbox` files into a folder and
  run `python3 mail_import.py <folder>` — each message becomes a
  ticket on the right client's file, its attachments are filed on
  the ticket (the carrier's letter and the damage photos land with
  the message, byte for byte), and importing twice never makes
  a ticket twice. It does not log into any mailbox by itself.
- There is no password or user accounts yet: run it on a machine and
  network you control.
- One data file: proven fast at the sizes measured in `load_test.py`
  (run it yourself: `python3 load_test.py`).

## Check it yourself
```
python3 test_core.py   # 23 checks on the engine
python3 cold_run.py    # 14 checks: a first-time user's exact taps
python3 test_trial.py  # 15 checks on the free-trial rules above
python3 test_mail.py   # 15 checks: email files become tickets,
                       # attachments filed
```
