#!/usr/bin/env python3
"""Print the posting slots for N weeks starting on a Monday (Pacific times).
Usage: python3 tools/meta/slots.py 2027-01-04 4
Instagram: Reels Mon/Wed/Fri 12:05, carousels Tue/Thu 19:00. Facebook: the Reels only (Mon/Wed/Fri 12:05)."""
import sys
from datetime import date, timedelta
start = date.fromisoformat(sys.argv[1]); weeks = int(sys.argv[2]) if len(sys.argv) > 2 else 4
assert start.weekday() == 0, "start on a Monday"
n = 0
for w in range(weeks):
    for d, kind, t in ((0, "reel", "12:05"), (1, "carousel", "19:00"), (2, "reel", "12:05"), (3, "carousel", "19:00"), (4, "reel", "12:05")):
        day = start + timedelta(days=7 * w + d); n += 1
        plat = "ig+fb" if kind == "reel" else "ig"
        print(f"{n:02d}  {day} {day.strftime('%a')} {t} PT  {kind:8s} {plat}")
