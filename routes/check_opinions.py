"""Test evidence inference on synthetic inputs or one public search."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

from .evidence_cli import add_options, configure
from .opinions import contributed, interpret
from .source_review import review_route


def example(today):
    return [dict(branchId="fixture", contributionId=str(i), publicTip=sentence,
                 allowModel=True, allowQuote=True, active=True, moderated=True,
                 status="visited", observedOn=today.isoformat())
            for i, sentence in enumerate(["周二上午靠窗很安静。", "周末下午靠窗很吵。", "今天没有排队。"])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    add_options(parser)
    parser.add_argument("--public", nargs=2, metavar=("CITY", "PLACE"))
    args = parser.parse_args()
    token, model = configure(parser, args, check=True)
    today = datetime.now(timezone(timedelta(hours=8))).date()
    if args.public:
        city, name = args.public
        trip = {"suggestion": {"sourceIds": ["public"], "visits": [{"place": name}]}}
        result = review_route(trip, city, token, today, model=model)
    else:
        result = interpret("合成体验店", contributed(example(today), "fixture", today), model)
        result["input"] = "synthetic"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("status") in ("unavailable", "partial", "missing_key") or any(
            s.get("interpretation", {}).get("status") == "unavailable"
            for s in result.get("stops", [])):
        sys.exit(1)
