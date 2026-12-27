"""Android host adapter: B's in-memory AgentService and C's dated itineraries.

Development only. Both datasets are synthetic fixtures; B's state is lost when
the process stops. The bridge must stay bound to 127.0.0.1 because it has no
authentication (phones reach it with ``adb reverse``).
"""
import json
import tempfile
from pathlib import Path
from threading import RLock
from uuid import uuid4

from memory import AgentError, AgentService

from .multiday_agent import MultiDayAgent
from .trip_store import TripStore

FIXTURES = Path(__file__).resolve().parents[1] / "test-fixtures"
OWNER = "local"


def _text(data, key, limit=500):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"INVALID_{key.upper()}")
    return value.strip()


class AppHost:
    def __init__(self, database=None):
        self.lock = RLock()
        self.service = AgentService()
        self.trip = json.loads((FIXTURES / "trip.json").read_text(encoding="utf-8"))
        self.alias = {}  # fixture episodeId -> B episodeId
        self._seed()
        if database is None:
            self._temp = tempfile.TemporaryDirectory()
            database = Path(self._temp.name) / "trips.db"
        route = json.loads((FIXTURES / "route-multiday.json").read_text(encoding="utf-8"))
        self.days = MultiDayAgent(self.service, TripStore(database), OWNER, "multiday", route)

    def _run(self, command, operation_id=None, **payload):
        payload.setdefault("baseRevision", self.service.revision)
        return self.service.execute(command, dict(payload, operationId=operation_id or uuid4().hex, owner=OWNER))

    def _seed(self):
        trip_id = self.trip["tripId"]
        for episode in self.trip["episodes"]:
            source = self._run(
                "capture", tripId=trip_id, rawText=episode["place"],
                assets=[dict(assetId=episode["assetId"], kind="image",
                             uri="fixture://" + episode["assetId"], hash="fixture-" + episode["episodeId"])],
            )["data"]["source"]["sourceId"]
            made = self._run(
                "reconstruct", tripId=trip_id, sourceIds=[source],
                proposals=[dict(place=episode["place"], assetId=episode["assetId"], claims=[
                    dict(field="place", value=episode["place"],
                         evidence=[dict(kind="quote", sourceId=source, snippet=episode["place"])])])],
            )
            target = next(c["id"] for c in made["changed"] if c["type"] == "episode")
            self.alias[episode["episodeId"]] = target
            changes = {key: episode[key] for key in ("status", "share", "tip", "privateNote") if key in episode}
            self._run("correct", targetType="episode", targetId=target, changes=changes)

    def state(self):
        snapshot = self.service.snapshot(self.trip["tripId"], city=self.trip["city"], include_private=True)
        known = {b: a for a, b in self.alias.items()}
        for episode in snapshot["episodes"]:
            episode["episodeId"] = known.get(episode["episodeId"], episode["episodeId"])
            episode["tip"] = episode.get("tip") or ""
            episode["privateNote"] = episode.get("privateNote") or ""
        hypotheses = [dict(id=key, statement=row["statement"], status=row["status"])
                      for key, row in self.service._objects["hypotheses"].items()
                      if row.get("owner") == OWNER and row.get("status") != "denied"]
        return dict(revision=self.service.revision, trip=snapshot, hypotheses=hypotheses)

    def memory(self, action, data):
        if action == "state":
            return self.state()
        operation_id = _text(data, "operationId", 80)
        base = data.get("baseRevision")
        common = dict(operation_id=operation_id, baseRevision=base)
        result = None
        if action == "capture":
            payload = dict(rawText=_text(data, "rawText", 4000))
            if data.get("url"):
                payload["url"] = _text(data, "url", 2000)
            if data.get("tripId"):
                payload["tripId"] = _text(data, "tripId", 80)
            result = self._run("capture", **common, **payload)
        elif action in ("verdict", "note"):
            target = self.alias.get(_text(data, "episodeId", 80))
            if target is None:
                raise ValueError("UNKNOWN_EPISODE")
            if action == "note":
                changes = dict(privateNote=_text(data, "text"))
            else:
                status = dict(confirm="visited", dispute="unknown").get(data.get("verdict"))
                if status is None:
                    raise ValueError("INVALID_VERDICT")
                changes = dict(status=status)
            result = self._run("correct", **common, targetType="episode", targetId=target, changes=changes)
        elif action == "learn":
            # The user's own sentence is the basis, so it is captured first.
            statement = _text(data, "statement", 200)
            if base != self.service.revision:
                raise AgentError("REVISION_CONFLICT", "state changed")
            source = self._run("capture", operation_id + ":basis", rawText=statement)["data"]["source"]["sourceId"]
            result = self._run("learn", operation_id, statement=statement, sourceIds=[source],
                               explicit=True, confirmed=True, scope="this_trip")
        elif action == "forget":
            result = self._run("forget", **common, targetType="hypothesis", targetId=_text(data, "id", 80))
        elif action == "compose":
            audience = data.get("audience")
            if audience not in ("private", "friends"):
                raise ValueError("INVALID_AUDIENCE")
            result = self._run("compose", **common, tripId=self.trip["tripId"], audience=audience, format="zine")
        else:
            raise ValueError("NOT_FOUND")
        return dict(self.state(), result=result["data"])

    def dated(self, action, data):
        """Synthetic two-day itinerary: preview, edit, explicit adoption, undo."""
        current = self.days.current()
        if action == "state":
            return dict(tripRevision=current["revision"], trip=current["trip"])
        scope = dict(owner=OWNER, tripId="multiday", operationId=_text(data, "operationId", 80),
                     tripRevision=data.get("tripRevision"), baseRevision=self.service.revision)
        if action == "suggest":
            return self.days.execute("suggest", scope)["data"]
        if action in ("edit", "adopt"):
            scope["proposalId"] = _text(data, "proposalId", 80)
            if action == "adopt":
                scope.update(confirmationId=_text(data, "confirmationId", 80), adopt=True)
            else:
                scope["arrange"] = data.get("arrange")
            return self.days.execute("revisePlan", scope)["data"]
        if action == "undo":
            if not current["trip"]:
                raise ValueError("NOTHING_TO_UNDO")
            scope["target"] = current["operationId"]
            return self.days.execute("undoTrip", scope)["data"]
        raise ValueError("NOT_FOUND")

    def handle(self, path, data):
        """Return (status, body) for ``/api/app/<area>/<action>``."""
        parts = path.split("/")
        areas = dict(memory=self.memory, days=self.dated)
        if len(parts) != 5 or parts[3] not in areas:
            return 404, dict(ok=False, error="NOT_FOUND")
        with self.lock:
            try:
                return 200, dict(ok=True, data=areas[parts[3]](parts[4], data))
            except AgentError as error:
                return 409 if error.code == "REVISION_CONFLICT" else 400, dict(ok=False, error=error.code)
