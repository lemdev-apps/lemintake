# LemIntake

**Every contact your office gets becomes one ticket, on the right
client's file, with a due time — so nothing gets lost, and you can
prove what happened, in order.**

LemIntake is a small intake and ticket tracker for small firms. It
runs on your own machine. Your client records never leave it: there
is no cloud account, no upload, and the app never sends anything by
itself — a "reply to client" is a saved record, not a message that
escapes.

Published by **LemDev** — [lemdev.com](https://lemdev.com) ·
Questions: desk@lemdev.com

---

## The ask, in plain words

**Free for 3 days. Then $69 a month. Cancel before day 3 and you
pay nothing.**

- **Who it's for:** the owner or office manager of a small firm
  (roughly 3–20 people) who loses money when a call, an email, or a
  walk-in isn't written down, chased, and provable later.
- **What happens the moment you say yes:** you download this folder,
  run one command (below), and your free 3 days start. Every screen
  shows how many free days are left — no surprises. When the 3 days
  are up, keeping new tickets coming is $69 a month, flat, for the
  whole firm. No per-person meter.
- **What happens if you say nothing:** on day 4 the app stops taking
  *new* tickets. Everything you already recorded stays fully open —
  read it, work it, or export all of it in one click, free, forever.
  Your records are never held hostage to make you pay.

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
- **Email files become tickets:** save `.eml` or `.mbox` files into a
  folder, run one command, and each message files itself on the right
  client's matter — a known sender lands back on their existing file,
  a new sender starts one, and importing the same mail twice never
  makes a ticket twice.

## Run it

You need Python 3 (Mac and most Linux machines already have it;
Windows: python.org). Nothing else to install — LemIntake uses only
Python's standard library.

```
python3 app.py
```

Then open **http://127.0.0.1:8790/** in your browser. Stop it with
Ctrl-C. Your records live in `data/store.json` — one file you can
open and read yourself. Full one-page guide: [START-HERE.md](START-HERE.md).

## Honest limits — said up front, not after you pay

- **Email arrives as files, not by itself.** LemIntake does not log
  into any mailbox. You (or whoever runs it for you) save email files
  into a folder and run `python3 mail_import.py <folder>`; attachments
  are not filed yet — the message text is.
- **No passwords or user accounts yet.** Run it on a machine and a
  network you control.
- **One data file.** Measured, not guessed (`python3 load_test.py`):
  at 10,000 tickets the file is about 5.7 MB and reads are fast, but
  each save rewrites the file — comfortable for a small firm's daily
  volume, not built for thousands of edits a day.
- **No installer yet.** It runs where Python 3 already lives.
- **It is not a claims platform, a CRM, or an AI receptionist.** It
  does the intake-and-proof job, on your machine, for one flat price.
  If you need e-signatures, carrier phone calls, or a phone app
  today, the bigger cloud platforms sell those — for bigger prices,
  with your records on their servers.

## Check it yourself

Every claim above is tested by scripts in this folder:

```
python3 test_core.py    # 14 checks: the engine, end to end
python3 cold_run.py     # 9 checks: a first-time user's exact taps
python3 test_trial.py   # 14 checks: the trial rules, incl. day 4
python3 test_mail.py    # 11 checks: email files -> tickets, incl.
                        # no duplicates and the day-4 gate
python3 load_test.py    # the scale numbers, measured on your machine
```

## License

LemDev license — see [LICENSE](LICENSE). Short version: free for
your own firm's use during the 3-day trial; a subscription covers
continued use after that; don't redistribute or resell it.

---

LemIntake is a LemDev product · [lemdev.com](https://lemdev.com) ·
desk@lemdev.com
