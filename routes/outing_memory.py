"""Read-only projection of B's owner-scoped hypothesis API into C route inputs."""
import json
from dataclasses import dataclass

from .providers import natural

FIELDS = ("hypothesisId", "owner", "revision", "confirmed", "status", "scope", "tripId",
          "useScope", "companionScope", "validUntil", "evidenceIds", "basisClaimIds", "feedbackIds")


@dataclass(frozen=True)
class RouteMemory:
    owner: str
    trip_id: str
    revision: int
    hypotheses: tuple
    bindings: tuple


class AgentMemory:
    """The caller supplies the current, reviewed, versioned feature bindings."""
    def __init__(self, service, owner, trip_id, bindings):
        if not all(isinstance(v, str) and v.strip() for v in (owner, trip_id)):
            raise ValueError("missing owner or trip")
        self.service = service
        self.owner = owner
        self.trip_id = trip_id
        self.bindings = bindings

    def read(self):
        for _ in range(2):
            revision = natural(self.service.revision)
            rows, links = {}, []
            for link in self.bindings():
                if link.get("owner") != self.owner:
                    continue
                hid, feature = link["hypothesisId"], link["feature"]
                if not all(isinstance(v, str) and v.strip() for v in (hid, feature)):
                    raise ValueError("invalid feature binding")
                if hid not in rows:
                    try:
                        raw = self.service.get("hypotheses", hid, owner=self.owner)
                    except Exception as error:
                        if getattr(error, "code", None) == "NOT_FOUND":
                            continue
                        raise ValueError("MEMORY_UNAVAILABLE") from None
                    if raw.get("owner") != self.owner or raw.get("hypothesisId") != hid:
                        raise ValueError("MEMORY_SCOPE_MISMATCH")
                    rows[hid] = {k: raw[k] for k in FIELDS if k in raw}
                if natural(link["revision"]) == rows[hid]["revision"]:
                    links.append(dict(owner=self.owner, hypothesisId=hid, revision=link["revision"],
                                      feature=feature, label=feature))
            if self.service.revision == revision:
                return RouteMemory(self.owner, self.trip_id, revision, tuple(rows.values()), tuple(links))
        raise ValueError("MEMORY_CHANGED")


class FileMemory:
    """Optional local adapter for an explicitly exported, owner-scoped snapshot."""
    def __init__(self, path, owner, trip_id):
        self.path, self.owner, self.trip_id = path, owner, trip_id

    def read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            if data["owner"] != self.owner or data["tripId"] != self.trip_id:
                raise ValueError
            rows = data["hypotheses"]
            links = data["bindings"]
            if not isinstance(rows, list) or not isinstance(links, list):
                raise ValueError
            records = {h["hypothesisId"]: h for h in rows if h["owner"] == self.owner}
            if len(records) != len(rows):
                raise ValueError

            class Snapshot:
                revision = natural(data["revision"])

                @staticmethod
                def get(collection, hid, *, owner):
                    return records[hid]

            current = [b for b in links if b["hypothesisId"] in records]
            return AgentMemory(Snapshot(), self.owner, self.trip_id, lambda: current).read()
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            raise ValueError("本地记忆快照不可用，请核对归属、版本和绑定。") from None
