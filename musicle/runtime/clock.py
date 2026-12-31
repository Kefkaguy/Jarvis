"""A full sense of time, worked out here and handed to the model as facts. Small models are poor at reckoning with dates, so they never have to."""
from datetime import date, datetime, timedelta
import time

DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


def part_of_day(now):
    h = now.hour
    return "night" if h < 5 else "early morning" if h < 8 else "morning" if h < 12 else "afternoon" if h < 17 else "evening" if h < 22 else "late evening"


def span(seconds):
    """How long, the way a person says it."""
    m = round(abs(seconds) / 60)
    if m < 1:
        return "less than a minute"
    if m < 60:
        return f"{m} minute" + "s" * (m != 1)
    if m < 48 * 60:
        h, m = divmod(m, 60)
        return f"{h} hour" + "s" * (h != 1) + (f" {m} minutes" if m and h < 6 else "")
    return f"{round(m / 1440)} days"


def named(day, today):
    off = (day - today).days
    return {0: "today", 1: "tomorrow", -1: "yesterday", 2: "the day after tomorrow"}.get(off) or (
        f"this {DAYS[day.weekday()]}" if 0 < off < 7 - today.weekday() else f"next week {DAYS[day.weekday()]}" if 0 < off < 14 - today.weekday() else "")


def days(now, ahead=21, back=2):
    """A little calendar, so that "next Friday" is looked up and not computed."""
    today = now.date()
    return [f"{d.isoformat()} {DAYS[d.weekday()]}" + (f" ({n})" if (n := named(d, today)) else "") for d in (today + timedelta(n) for n in range(-back, ahead + 1))]


def facts(now=None, last=0., started=0.):
    """last is when they spoke before, started when Jarvis was opened, both as time stamps."""
    now = now or datetime.now()
    end = date(now.year, 12, 31)
    out = dict(now=f"{now:%A} {now.day} {now:%B %Y}, {now:%H:%M}", part_of_day=part_of_day(now), week=now.isocalendar().week,
               time_zone=now.astimezone().strftime("UTC%z"), next_days=["tomorrow is " * (n == 1) + f"{d:%A} {d.day} {d:%B}" + (f" is {n} days away" if n > 1 else "") for n in range(1, 8) for d in [now + timedelta(n)]])
    left = (end - now.date()).days
    if left < 8:
        midnight = datetime(now.year + 1, 1, 1)
        out["new_year"] = f"begins tonight at midnight, in {span((midnight - now).total_seconds())}" if left == 0 else f"begins in {left + 1} days"
    if last and time.time() - last > 1200:
        out["since_last_talk"] = span(time.time() - last)
    if started:
        out["jarvis_open_for"] = span(time.time() - started)
    return out


def sentence(**more):
    """The same as a line of a prompt."""
    f = facts(**more)
    line = f"It is {f['now']}, {f['part_of_day']}, week {f['week']}, {f['time_zone']}. Counted from today: {'; '.join(f['next_days'])}. Take distances between days from this list, never count them."
    if "new_year" in f:
        line += f" The new year {f['new_year']}."
    if "since_last_talk" in f:
        line += f" You last talked {f['since_last_talk']} ago."
    return line


def gap(before, after):
    """A note between two messages when time passed between them."""
    return f"[{span(after - before)} later, {datetime.fromtimestamp(after):%A %H:%M}] " if after - before > 1500 else ""
