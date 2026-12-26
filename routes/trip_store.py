"""SQLite reference store for A/C. One append-only revision per confirmed operation."""
import json
import sqlite3
from contextlib import closing

from .providers import natural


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
            if request["command"] == "undoTrip":
                if latest["previous"] is None or request["target"] != latest["operationId"]:
                    raise ValueError("UNDO_CONFLICT")
                restored = self._read(db, scope, latest["previous"])
                trip, previous = restored["trip"], restored["previous"]
            else:
                if (trip["owner"], trip["tripId"]) != scope or trip["route"]["baseRevision"] != base:
                    raise ValueError("INVALID_TRIP")
                previous = base
            snapshot = dict(revision=base + 1, trip=trip, previous=previous, operationId=operation)
            db.execute("INSERT INTO route_versions VALUES (?,?,?,?,?,?)",
                       (*scope, base + 1, operation, encode(request), encode(snapshot)))
            return snapshot
