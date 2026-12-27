"""Research catalog and private, on-demand recall. Neither confirms a visit."""
import json
from datetime import date, timedelta
from pathlib import Path

from .identifiers import ids
from .providers import instant
from .recommend import recommend


def beijing():
    catalog = json.loads(Path(__file__).with_name("beijing.json").read_text(encoding="utf-8"))
    date.fromisoformat(catalog["reviewedOn"])
    seen = set()
    for row in catalog["places"]:
        key = row["placeId"]
        sources = ids(row["sourceIds"])
        if (not ids([key, row["place"], row["action"]]) or key in seen
                or not sources or not sources <= catalog["sources"].keys()
                or not ids(row["features"])):
            raise ValueError("invalid catalog entry")
        seen.add(key)
    return catalog


def discover(catalog, context, hypotheses, bindings, *, zone=None):
    """Return a research lead, never a scheduled stop."""
    places = {p["placeId"]: p for p in catalog["places"] if zone is None or p["zone"] == zone}
    matches = ids(context["goals"])
    pool = [dict(candidateId=k, place=p["place"], sourceIds=p["sourceIds"],
                 features=p["features"], intentIds=[], constraints="unknown", detour=None)
            for k, p in places.items()]
    pick = recommend(context, pool, hypotheses, bindings)["suggestion"]
    if not pick or not (pick["preferences"] or matches.intersection(pick["goals"])):
        return None
    row = places[pick["candidateId"]]
    return {"status": "research_only", "placeId": row["placeId"], "place": row["place"],
            "action": row["action"], "goals": pick["goals"], "preferences": pick["preferences"],
            "sources": [catalog["sources"][s]["url"] for s in row["sourceIds"]],
            "unknowns": ["opening", "fee", "entrance", "route"]}


def recall(catalog, saved, *, owner, place_id, at, origin, dismissed=()):
    """Only return one explicitly saved action for the selected place and time."""
    if (not isinstance(owner, str) or not owner.strip() or origin not in ("manual", "location")
            or place_id not in {p["placeId"] for p in catalog["places"]}):
        return None
    now = instant(at)
    if now.utcoffset() != timedelta(hours=8):
        raise ValueError("expected Beijing local time")
    eligible = []
    for item in saved:
        if (item.get("owner") != owner or item.get("placeId") != place_id
                or item.get("active") is not True or item.get("allowRecall") is not True
                or item.get("kind") not in ("viewpoint", "pose", "dish")
                or item.get("savedId") in dismissed):
            continue
        if not all(isinstance(item.get(k), str) and item[k].strip()
                   for k in ("savedId", "action", "sourceId")):
            continue
        start, end = instant(item["from"]), instant(item["until"])
        if start <= now < end:
            eligible.append(item)
    if not eligible:
        return None
    chosen = max(eligible, key=lambda s: (instant(s["from"]), s["savedId"]))
    return {k: chosen[k] for k in ("savedId", "kind", "action", "sourceId")}


if __name__ == "__main__":
    data = beijing()
    context = {"owner": "fixture", "tripId": "demo", "at": "2026-12-23T14:00+08:00",
               "use": "photography", "companions": "solo", "goals": ["lettering", "architecture"],
               "wishIds": []}
    print(json.dumps(discover(data, context, [], [], zone="鼓楼"), ensure_ascii=False, indent=2))
