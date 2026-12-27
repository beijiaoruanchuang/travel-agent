"""Small in-memory branch -> activity -> feature -> source index."""
from collections import defaultdict
import re
from datetime import date
from unicodedata import normalize

from .web_evidence import SOURCES


def canonical(value):
    return "".join(normalize("NFKC", value or "").split())


def street(value):
    """Strip only a trailing metro walking hint, preserving store and floor numbers."""
    return re.sub(r"\([^()]*地铁站[^()]*步行\d+米\)$", "", canonical(value))


class ExperienceGraph:
    def __init__(self, records):
        self.branches = defaultdict(list)
        for edge in records:
            self.branches[canonical(edge["place"])].append(dict(edge))

    def lookup(self, item, day):
        district = canonical(item.get("district"))
        address = street(item.get("address"))
        blocked, supported, conflicts = [], {}, set()
        for edge in self.branches.get(canonical(item["place"]), []):
            if district and district != edge["district"]:
                continue
            exact = district == edge["district"] and address in {
                edge["address"], district + edge["address"], "北京市" + district + edge["address"]}
            feature = edge["feature"]
            if edge["state"] == "conflict":
                # A conflict is a hold for review, never a claim about today's business.
                if exact or not address or canonical(edge["address"]) in address:
                    conflicts.add(feature)
                    if feature == item.get("kind"):
                        blocked.append(edge["url"])
            elif (exact and edge["state"] == "reviewed"
                  and date.fromisoformat(edge["reviewed"]) <= day < date.fromisoformat(edge["expires"])):
                supported[feature] = {k: edge[k] for k in
                                      ("feature", "activity", "url", "reviewed", "expires")}
        return {"hold": blocked, "evidence": [e for k, e in supported.items() if k not in conflicts]}

    def places_for(self, feature, day):
        """Only public names with a currently reviewed branch can seed a map lookup."""
        for records in self.branches.values():
            for row in records:
                if row["feature"] == feature and any(
                        e["feature"] == feature for e in self.lookup(row, day)["evidence"]):
                    yield row["place"]
                    break

    def reference(self, item, day):
        """Display-only leads. Never add these to the rankable features."""
        address = street(item.get("address"))
        for edge in self.branches.get(canonical(item["place"]), []):
            if (edge["state"] == "check" and edge["district"] == canonical(item.get("district"))
                    and address == edge["address"]
                    and date.fromisoformat(edge["reviewed"]) <= day < date.fromisoformat(edge["expires"])):
                return {k: edge[k] for k in ("url", "activity", "reviewed", "expires")}
        return None


GRAPH = ExperienceGraph(SOURCES)
