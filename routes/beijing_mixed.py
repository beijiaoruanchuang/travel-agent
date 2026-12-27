"""Public landmark to railway station demo, no personal location."""
import getpass
import json
import os
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta

from .check_beijing import locate, search
from .mixed import compare_modes
from .transit import BEIJING, BeijingModes


def station(key):
    matches = [p for p in search("北京南站", key) or [] if p.get("name") == "北京南站"
               and p.get("adcode") == "110106" and "火车站" in p.get("type", "")]
    if len(matches) != 1:
        return None
    lon, lat = map(float, matches[0]["location"].split(","))
    if 116.35 < lon < 116.40 and 39.84 < lat < 39.89:
        return dict(crs="GCJ-02", lon=lon, lat=lat)


def demo(key):
    points = {}
    for name in ("银锭桥", "万宁桥", "北京南站"):
        time.sleep(1.1)
        points[name] = station(key) if name == "北京南站" else locate(name, key)
        if not points[name]:
            return dict(status="unmatched", place=name)
    provider = BeijingModes(points, key, limit=5)
    start = (datetime.now(BEIJING) + timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
    plan = dict(version=1, tripId="mixed-demo", baseRevision=0, mode="mixed", origin="manual",
                completed=[], order=list(points), departure=start.isoformat(), budgetFen=None,
                deadline=(start + timedelta(minutes=120)).isoformat(), buffer=30,
                stops=[dict(stopId=k, locked=True, openingKnown=False, feeFen=None, queue=0,
                            stay=15 if k == "万宁桥" else 0) for k in points])
    fast = compare_modes(plan, provider)
    easy = compare_modes(plan, provider, prefer="less_walk")
    return dict(status="preview_only", fast=fast, lessWalk=easy, queries=len(provider.cache),
                errors=sorted(provider.errors), assumptions=dict(departure=plan["departure"],
                deadline=plan["deadline"], stationBuffer=30, stay=15, queue=0, synthetic=True))


if __name__ == "__main__":
    key = os.getenv("AMAP_WEB_KEY") or (getpass.getpass("AMap Web key: ") if sys.stdin.isatty() else "")
    if not key.strip():
        sys.exit("missing key")
    with redirect_stdout(sys.stderr):
        result = demo(key.strip())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("fast", {}).get("suggestion"):
        sys.exit(1)
