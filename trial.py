"""LemIntake free-trial clock.

Terms (set by the owner, 2026-12-18): free for the first 3 days,
then $69 a month. The clock starts on the first run and is kept in
one small file the owner can read: <data_dir>/trial.json

The rule that matters: when the trial ends, the app stops taking
NEW tickets — but reading every record and exporting everything
keeps working forever. A firm's records are never held hostage.
"""
import json
import math
import os
from datetime import datetime, timedelta, timezone

TRIAL_DAYS = 3
TERMS_LINE = "Free for 3 days. Then $69 a month."
CANCEL_LINE = "Cancel before day 3 and you pay nothing."


class TrialBlocked(Exception):
    """Raised when a write is attempted after the free trial ends."""


def _path(data_dir):
    return os.path.join(data_dir, "trial.json")


def _start(data_dir, at):
    """Trial start time; written on first call, then never moved."""
    p = _path(data_dir)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            started = datetime.fromisoformat(json.load(f)["started_at"])
    else:
        started = at
        os.makedirs(data_dir, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"started_at": started.isoformat(timespec="seconds"),
                       "trial_days": TRIAL_DAYS}, f, indent=2)
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return started


def status(data_dir, at=None):
    """Where the trial stands, in plain words. `at` is injectable so
    tests can set the clock to day 1, day 3, day 4."""
    at = at or datetime.now(timezone.utc)
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    started = _start(data_dir, at)
    ends = started + timedelta(days=TRIAL_DAYS)
    seconds_left = (ends - at).total_seconds()
    if seconds_left > 0:
        days_left = max(1, math.ceil(seconds_left / 86400))
        active = True
    else:
        days_left = 0
        active = False
    if active and days_left > 1:
        banner = (f"Free trial: {days_left} days left. {TERMS_LINE} "
                  f"{CANCEL_LINE}")
    elif active:
        banner = (f"Free trial: 1 day left — this is the last free day. "
                  f"Then $69 a month. {CANCEL_LINE}")
    else:
        banner = ("Your free trial has ended. Every record you made is "
                  "still here — read it or export all of it any time, "
                  "free, forever. Taking new tickets needs the "
                  "subscription: $69 a month.")
    return {"started_at": started.isoformat(timespec="seconds"),
            "ends_at": ends.isoformat(timespec="seconds"),
            "days_left": days_left, "active": active, "banner": banner}


def enforce(data_dir, at=None):
    """The write gate. Raises TrialBlocked after day 3; silent while
    the trial is live. Reads and exports never call this."""
    st = status(data_dir, at)
    if not st["active"]:
        raise TrialBlocked(
            "The free trial has ended, so no new tickets can be taken. "
            "Your records are untouched: open any ticket, read "
            "everything, or export all of it — that always works.")
    return st
