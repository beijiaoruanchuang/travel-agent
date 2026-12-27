"""Opt-in Beijing walk. Real directed walking estimates, hypothetical schedule."""
import getpass
import json
import os
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

from .amap import AmapWalking
from .beijing_preview import WalkingSnapshot
from .check_beijing import locate
from .experiences import beijing
from .multistop import optimize


def demo(key):
    names = {p["placeId"]: p["place"] for p in beijing()["places"]}
    order = ["bj-wan", "bj-pipe", "bj-lotus", "bj-guang", "bj-silver"]
    points = {}
    for k in order:
        time.sleep(1.1)
        points[k] = locate(names[k], key)
        if not points[k]:
            return dict(status="unmatched", place=names[k])
    snapshot = WalkingSnapshot(AmapWalking(points, key), limit=13)
    start = (datetime.now(timezone(timedelta(hours=8))) + timedelta(days=1)).replace(
        hour=14, minute=0, second=0, microsecond=0)
    stops = [dict(stopId=k, place=names[k], stay=0 if k in (order[0], order[-1]) else 15,
                  queue=0, locked=k in (order[0], order[-1]), feeFen=None, openingKnown=False,
                  intentIds=["heritage"] if k == "bj-guang" else []) for k in order]
    plan = dict(version=1, tripId="beijing-demo", baseRevision=0, completed=[], order=order,
                mode="walk", origin="manual", budgetFen=None, buffer=10, departure=start.isoformat(),
                deadline=(start + timedelta(minutes=105)).isoformat(), stops=stops,
                requiredIntentIds=["heritage"])
    initial = optimize(plan, snapshot)
    if not initial["suggestion"]:
        return dict(status="no_initial_route", initial=initial, walkingQueries=len(snapshot.rows))
    delayed = optimize(dict(plan, baseRevision=1, order=initial["suggestion"]["route"]["order"],
                            stops=[dict(s, queue=35) if s["stopId"] == "bj-guang" else s
                                   for s in stops]), snapshot)
    return dict(status="preview_only", initial=initial, delayed=delayed,
                walkingQueries=len(snapshot.rows), assumptions=dict(
                    synthetic=True, departure=plan["departure"], deadline=plan["deadline"],
                    stay=15, buffer=10, queue=0, delayedQueue=35, required="广福观",
                    unverified=["entrance", "hours", "fees", "queue"]))


if __name__ == "__main__":
    token = os.getenv("AMAP_WEB_KEY") or (getpass.getpass("AMap Web key: ") if sys.stdin.isatty() else "")
    if not token.strip():
        sys.exit("missing key")
    with redirect_stdout(sys.stderr):
        result = demo(token.strip())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("initial", {}).get("suggestion"):
        sys.exit(1)
