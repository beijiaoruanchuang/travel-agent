"""Opt-in Qianfan check: synthetic consented inputs or one public place search."""
import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from functools import partial

from .opinions import contributed, interpret, qianfan
from .source_review import review_route


def example(today):
    return [dict(branchId="fixture", contributionId=str(i), publicTip=sentence,
                 allowModel=True, allowQuote=True, active=True, moderated=True,
                 status="visited", observedOn=today.isoformat())
            for i, sentence in enumerate(["周二上午靠窗很安静。", "周末下午靠窗很吵。", "今天没有排队。"])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--public", nargs=2, metavar=("CITY", "PLACE"))
    args = parser.parse_args()
    token = os.getenv("QIANFAN_API_KEY")
    if not token and sys.stdin.isatty():
        token = getpass.getpass("Qianfan API key: ")
    if not token:
        sys.exit("missing key")
    today = datetime.now(timezone(timedelta(hours=8))).date()
    model = partial(qianfan, token, args.model)
    if args.public:
        city, name = args.public
        trip = {"suggestion": {"sourceIds": ["public"], "visits": [{"place": name}]}}
        result = review_route(trip, city, token, today, model=model)
    else:
        result = interpret("合成体验店", contributed(example(today), "fixture", today), model)
        result["input"] = "synthetic"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("status") in ("unavailable", "partial") or any(
            s.get("interpretation", {}).get("status") == "unavailable"
            for s in result.get("stops", [])):
        sys.exit(1)
