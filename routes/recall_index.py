"""Private, revocable branch links. Never send a saved action to a route provider."""
from .experiences import recall


class RecallIndex:
    def __init__(self, owner, trip_id, read_saved, *, service=None):
        if not owner or not trip_id:
            raise ValueError("MISSING_SCOPE")
        self.scope = owner, trip_id
        self.read_saved, self.service = read_saved, service
        self.dismissed = set()

    def match(self, places, at, companions):
        owner, trip = self.scope
        try:
            rows = self.read_saved()
            history, grouped = {}, {}
            for row in rows:
                pid = row.get("placeId")
                if (pid not in places or row.get("owner") != owner or row.get("active") is not True
                        or row.get("allowRecall") is not True or row.get("savedId") in self.dismissed
                        or row.get("companionScope") not in ("any", companions)
                        or row.get("tripId") != trip and row.get("scope") != "global"):
                    continue
                if "episodeId" in row or "historyTrip" in row:
                    source = row["historyTrip"]
                    if source not in history:
                        history[source] = self.service.snapshot(source, owner=owner)["episodes"]
                    if not any(e["episodeId"] == row["episodeId"] and e["status"] == "visited"
                               and e["place"] == places[pid]["place"] and e["assetId"] == row["sourceId"]
                               for e in history[source]):
                        continue
                    try:
                        asset = self.service.get("assets", row["sourceId"], owner=owner)
                    except Exception as exc:
                        if getattr(exc, "code", None) == "NOT_FOUND":
                            continue
                        return {}
                    if asset.get("owner") != owner or asset.get("status") != "available":
                        continue
                grouped.setdefault(pid, []).append(row)
            result = {}
            for pid, items in grouped.items():
                tip = recall({"places": [{"placeId": pid}]}, items, owner=owner, place_id=pid,
                             at=at, origin="manual")
                if tip:
                    result[pid] = tip
            return result
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            return {}
