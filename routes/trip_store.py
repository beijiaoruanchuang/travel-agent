"""SQLite reference store for A/C. One append-only revision per confirmed operation."""
import json
import sqlite3
from contextlib import closing

from .providers import instant, natural


def progress_event(trip, request):
    if trip and trip.get("kind") == "multiday":
        raise ValueError("MULTIDAY_PROGRESS_UNSUPPORTED")
    if not trip or trip["status"] == "finished":
        raise ValueError("TRIP_NOT_ACTIVE")
    event = request["event"]
    if "arrival" in event:
        if instant(event["arrival"]) <= instant(trip["departure"]):
            raise ValueError("INVALID_ARRIVAL")
        trip.update(status="finished", arrival=event["arrival"])
        return trip
    pid = event["sourceId"]
    if pid not in trip["order"][1:-1] or instant(event["departure"]) <= instant(trip["departure"]):
        raise ValueError("请先采纳当前改线再记录离站。")
    progress = trip.setdefault("progress", [])
    progress.append(event)
    remaining = [k for k in trip["order"][1:] if k != pid]
    trip.update(status="active", order=[pid, *remaining], completed=[p["sourceId"] for p in progress[:-1]],
                sequence=[k for k in trip.get("sequence", []) if k != pid],
                departure=event["departure"], maxWalk=request["maxWalk"],
                route=dict(status="refresh_required"), budget=dict(status="refresh_required"))
    if request.get("prefer") != "none":
        trip.update(prefer=request["prefer"], preferenceSource="explicit")
    return trip


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


class TripStore:
    def __init__(self, path):
        self.path = str(path)
        if not self.path or self.path == ":memory:":
            raise ValueError("persistent database path required")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS route_versions (
                owner TEXT NOT NULL, trip TEXT NOT NULL, revision INTEGER NOT NULL,
                operation TEXT NOT NULL, request TEXT NOT NULL, snapshot TEXT NOT NULL,
                PRIMARY KEY(owner,trip,revision), UNIQUE(owner,trip,operation))""")

    @staticmethod
    def _read(db, scope, revision=None):
        query = "SELECT snapshot FROM route_versions WHERE owner=? AND trip=?"
        if revision is not None:
            query += " AND revision=?"
            scope = (*scope, revision)
        row = db.execute(query + " ORDER BY revision DESC LIMIT 1", scope).fetchone()
        return json.loads(row[0]) if row else dict(revision=0, trip=None, previous=None)

    def read(self, owner, trip_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self._read(db, (owner, trip_id))

    @staticmethod
    def _receipt(db, scope, operation, request):
        prior = db.execute("SELECT request,snapshot FROM route_versions WHERE owner=? AND trip=? AND operation=?",
                           (*scope, operation)).fetchone()
        if prior and prior[0] != encode(request):
            raise ValueError("OPERATION_ID_REUSED")
        return json.loads(prior[1]) if prior else None

    def receipt(self, owner, trip_id, operation, request):
        with closing(sqlite3.connect(self.path)) as db:
            return self._receipt(db, (owner, trip_id), operation, request)

    def commit(self, owner, trip_id, operation, request, *, trip=None):
        scope = owner, trip_id
        base = natural(request["tripRevision"])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = self._receipt(db, scope, operation, request)
            if prior:
                return prior
            latest = self._read(db, scope)
            if latest["revision"] != base:
                raise ValueError("TRIP_REVISION_CONFLICT")
            if request["command"] == "leaveStop":
                from .day_progress import leave_stop
                trip, previous = leave_stop(latest["trip"], request), None
            elif request["command"] == "finishDay":
                from .multiday_agent import finish_day
                trip, previous = finish_day(latest["trip"], request), None
            elif request["command"] == "progress":
                trip, previous = progress_event(latest["trip"], request), None
            elif request["command"] == "undoTrip":
                if latest["previous"] is None or request["target"] != latest["operationId"]:
                    raise ValueError("UNDO_CONFLICT")
                restored = self._read(db, scope, latest["previous"])
                trip, previous = restored["trip"], restored["previous"]
            else:
                if latest["trip"] and latest["trip"].get("kind") != trip.get("kind"):
                    raise ValueError("TRIP_KIND_CONFLICT")
                if latest["trip"] and (latest["trip"]["status"] == "finished" or
                        latest["trip"].get("progress", []) != trip.get("progress", []) or
                        latest["trip"].get("dayProgress", []) != trip.get("dayProgress", [])):
                    raise ValueError("PROGRESS_CONFLICT")
                if (trip["owner"], trip["tripId"]) != scope or trip["route"]["baseRevision"] != base:
                    raise ValueError("INVALID_TRIP")
                previous = base
            snapshot = dict(revision=base + 1, trip=trip, previous=previous, operationId=operation)
            db.execute("INSERT INTO route_versions VALUES (?,?,?,?,?,?)",
                       (*scope, base + 1, operation, encode(request), encode(snapshot)))
            return snapshot
