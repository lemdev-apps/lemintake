# LemIntake

**Every contact on the right client's file, chased and provable, on
your own machine.**
For the owner or office manager of a small firm who loses money
when a contact isn't written down.

**Free for 3 days. Then $69.00 a month, flat for your whole firm.
Cancel before day 3 and you pay nothing.**

Day 4: new tickets stop — your records stay readable and exportable
forever. Start the $69 month: the payment link is at
[store.lemdev.com](https://store.lemdev.com) — a person sets you up
the same day. Questions: desk@lemdev.com.

LemIntake is a small intake and ticket tracker for small firms. It
runs on your own machine. Your client records never leave it: there
is no cloud account, no upload, and the app never sends anything by
itself — a "reply to client" is a saved record, not a message that
escapes.

Published by **LemDev** — [lemdev.com](https://lemdev.com) ·
Questions: desk@lemdev.com

---

## The call you didn't write down is the claim you can't prove.

Every small firm loses the same money the same way: a call, an
email, a walk-in — and later nobody can prove who said what, when,
or whether anyone chased it. LemIntake turns every contact into one
ticket on the right client's file: a due time, a timeline that
proves the order of events, a private-notes side your client never
sees, and a lock when the ticket closes so the record can't be
quietly rewritten. It runs on your own machine. Your client records
never sit on a stranger's server, and there is no per-seat meter
running — one flat price covers the firm.

**Free for 3 days. Then $69.00 a month, flat for your whole firm.
Cancel before day 3 and you pay nothing.**

Three days is short on purpose: put real contacts through it and
the desk proves itself or it doesn't. On day 4, if you do nothing,
new tickets stop — everything you recorded stays open to read and
export, free, forever. Your records are never the hostage. To start
the $69 month, use the payment link at
[store.lemdev.com](https://store.lemdev.com) (the same 3 free days
are on the link) — a person sets you up the same day. Questions
first: desk@lemdev.com.

**The honest limits, before money:** contacts are typed in, or
arrive as email files saved into one folder (it does not log into
your mailbox — but every file attached to an email IS filed on
its ticket, byte for byte). No user
accounts or passwords yet. No installer — it runs where Python 3
already lives, and we stand it up with you. Comfortable for a small
firm's daily volume; not built for thousands of edits a day
(measured, not guessed — the numbers are below).

## What it does

- **Intake → ticket:** one form per contact, filed on the client's
  matter, with a due time so it gets chased.
- **A timeline that proves the order of events** on every ticket.
- **Private notes kept apart from client replies** — the note side is
  labeled "never sent," because it isn't.
- **A chase list:** what's overdue, oldest first.
- **A lock when a ticket closes** — a closed record can't be quietly
  rewritten.
- **One-click export of everything** as plain, readable files, any
  time. Exit whenever you like; your records go with you.
- **Four starter templates** for the contacts a small firm gets every
  week, so nobody starts from a blank page.
- **First-reply clocks:** every ticket shows how long it waited for
  its first answer, and the dashboard counts the tickets still
  waiting — the list where new business quietly dies, in the open.
- **Email files become tickets:** save `.eml` or `.mbox` files into a
  folder, run one command, and each message files itself on the right
  client's matter — a message carrying a claim number recorded on a
  file lands on that file (even from a sender never seen before),
  a known sender lands back on their existing file, a new sender
  starts one, and importing the same mail twice never makes a
  ticket twice. **Files attached to an email are filed on the
  ticket too** — the carrier's letter, the damage photos — saved
  byte for byte, listed on the ticket's page with a download link,
  and carried in the full export.
- **The claim facts live on the file, as fields:** insured name
  (exactly as on the policy), second insured, co-insured email,
  phone, date of loss, peril, claim number, claim type, policy
  number, mortgagee, deductible. Peril is picked from a short list
  only — wind, water, fire, hail, lightning, other. Every file page
  names the core facts still missing, the dashboard lists them for
  the whole desk, and the ticket list filters by claim number and
  by peril. The full export carries the fields.

## Run it

You need Python 3 (Mac and most Linux machines already have it;
Windows: python.org). Nothing else to install — LemIntake uses only
Python's standard library.

**One step:** double-click **Start-LemIntake.command** (Mac) or
**Start-LemIntake.bat** (Windows), or run `bash start-lemintake.sh`
(Linux) — the app starts and your browser opens on it. The first
screen you meet is a short "Start here" card: three steps, then
you're working. (Mac note: if the Mac warns the file is from an
unidentified developer, right-click it and choose Open, once.)

Or by hand:

```
python3 app.py
```

Then open **http://127.0.0.1:8790/** in your browser. Stop it with
Ctrl-C. Your records live in `data/store.json` — one file you can
open and read yourself. Full one-page guide: [START-HERE.md](START-HERE.md).

## Honest limits — said up front, not after you pay

- **Email arrives as files, not by itself.** LemIntake does not log
  into any mailbox. You (or whoever runs it for you) save email files
  into a folder and run `python3 mail_import.py <folder>`; the
  message text becomes the ticket, and its attachments are filed on
  the ticket — the files themselves, byte for byte.
- **No passwords or user accounts yet.** Run it on a machine and a
  network you control.
- **One data file.** Measured, not guessed (`python3 load_test.py`):
  at 10,000 tickets the file is about 5.9 MB and reads are fast, but
  each single save rewrites the file — comfortable for a small
  firm's daily volume, not built for thousands of edits a day. Bulk
  work doesn't pay that per record: a mail import writes once at
  the end of the run (measured 2026-12-29: 1,000 records batched
  took under a second, against 24–33 seconds one by one, on the
  machine at hand — `load_test.py` prints your machine's numbers).
- **No installer yet.** It runs where Python 3 already lives.
- **It is not a claims platform, a CRM, or an AI receptionist.** It
  does the intake-and-proof job, on your machine, for one flat price.
  If you need e-signatures, carrier phone calls, or a phone app
  today, the bigger cloud platforms sell those — for bigger prices,
  with your records on their servers.

## Check it yourself

Every claim above is tested by scripts in this folder:

```
python3 test_core.py    # 23 checks: the engine, end to end,
                        # incl. the structured claim fields
                        # and batched saves
python3 cold_run.py     # 14 checks: a first-time user's exact taps,
                        # incl. the first-run Start-here card
python3 test_trial.py   # 15 checks: the trial rules, incl. day 4
python3 test_mail.py    # 15 checks: email files -> tickets, incl.
                        # no duplicates, claim-number filing,
                        # attachments filed byte for byte,
                        # and the day-4 gate
python3 load_test.py    # the scale numbers, measured on your machine
```

## License

LemDev license — see [LICENSE](LICENSE). Short version: free for
your own firm's use during the 3-day trial; a subscription covers
continued use after that; don't redistribute or resell it.

---

LemIntake is a LemDev product · [lemdev.com](https://lemdev.com) ·
desk@lemdev.com
