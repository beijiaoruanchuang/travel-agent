"""C host adapter for dated, priced itineraries. Inputs are supplied by the host."""
from copy import deepcopy
from time import monotonic
from uuid import uuid4

from .multiday import optimize
from .providers import natural


class MultiDayAgent:
    def __init__(self, service, store, owner, trip_id, data, *, provider_factory=lambda: None,
                 memory=None, clock=monotonic):
        if not all(isinstance(s, str) and s.strip() for s in (owner, trip_id)):
            raise ValueError("INVALID_SCOPE")
        self.service, self.store, self.scope = service, store, (owner, trip_id)
        self.data, self.factory, self.memory = deepcopy(data), provider_factory, memory
        self.clock, self.pending = clock, None

    def current(self):
        return self.store.read(*self.scope)

    def _memory(self):
        if self.memory:
            view = self.memory.read()
            if (view.owner, view.trip_id) != self.scope:
                raise ValueError("MEMORY_SCOPE_MISMATCH")
            return view

    def execute(self, command, payload):
        p = deepcopy(payload)
        if (p.get("owner"), p.get("tripId")) != self.scope:
            raise ValueError("SCOPE_MISMATCH")
        if command not in ("suggest", "revisePlan", "undoTrip"):
            return self.service.execute(command, p)
        op = p["operationId"]
        if not isinstance(op, str) or not op.strip():
            raise ValueError("INVALID_OPERATION_ID")
        request = dict(p, command=command)
        base = natural(p["tripRevision"])
        common = {"owner", "tripId", "operationId", "tripRevision", "baseRevision"}
        undo = command == "undoTrip"
        adopt = command == "revisePlan" and p.get("adopt") is True
        extra = ({"target"} if undo else {"proposalId", "confirmationId", "adopt"} if adopt
                 else {"proposalId", "budgetFen", "move"} if command == "revisePlan" else set())
        if p.keys() - common - extra:
            raise ValueError("UNSUPPORTED_MULTIDAY_EDIT")
        response = dict(ok=True, command=command, operationId=op, revision=self.service.revision,
                        unknowns=[], changed=[], nextActions=["review_proposal"])
        if adopt or undo:
            saved = self.store.receipt(*self.scope, op, request)
            if saved:
                return self._saved(response, saved, adopt)
        current = self.current()
        if current["trip"] and current["trip"].get("kind") != "multiday":
            raise ValueError("TRIP_KIND_CONFLICT")
        if current["revision"] != base:
            raise ValueError("TRIP_REVISION_CONFLICT")
        if natural(p["baseRevision"]) != self.service.revision:
            raise ValueError("MEMORY_REVISION_CONFLICT")
        if undo:
            saved = self.store.commit(*self.scope, op, request)
            self.pending = None
            return self._saved(response, saved, False)
        memory = self._memory()
        data = deepcopy(self.data)
        if command == "suggest" and current["trip"]:
            saved = current["trip"]
            data["budgetFen"] = saved["route"]["budgetFen"]
            for move in saved.get("moves", []):
                move_visit(data, move)
            if locks(data) != saved.get("locks"):
                raise ValueError("MULTIDAY_LOCKS_CHANGED")
        if command == "revisePlan":
            if not self.pending:
                raise ValueError("UNKNOWN_OR_STALE_PROPOSAL")
            proposal, prior, created, snapshot = self.pending
            if (proposal["proposalId"] != p.get("proposalId") or proposal["tripRevision"] != base
                    or proposal["baseRevision"] != p["baseRevision"] or snapshot != memory
                    or self.clock()-created > 300):
                raise ValueError("UNKNOWN_OR_STALE_PROPOSAL")
            if adopt and (proposal["confirmationId"] != p.get("confirmationId") or
                          proposal["route"]["status"] != "preview_only"):
                raise ValueError("REVIEW_BEFORE_ADOPTION")
            data = deepcopy(prior)
            if "budgetFen" in p:
                data["budgetFen"] = natural(p["budgetFen"])
            if "move" in p:
                move_visit(data, p["move"])
        route = optimize(data, provider=self.factory(), memory=self.memory)
        if (memory != self._memory() or p["baseRevision"] != self.service.revision
                or base != self.current()["revision"]):
            raise ValueError("STALE_PREVIEW")
        route["baseRevision"] = base
        if adopt:
            if route != proposal["route"] or self.clock()-created > 300:
                raise ValueError("ROUTE_CHANGED_REVIEW_AGAIN")
            route["status"] = "planned"
            trip = dict(kind="multiday", status="planned", owner=self.scope[0], tripId=self.scope[1],
                        locks=locks(data), moves=[dict(id=v["id"], date=d["start"][:10])
                            for d in data["days"] for v in d["visits"] if v.get("selectedDate")],
                        route=route, proposalId=p["proposalId"], memoryRevision=p["baseRevision"])
            saved = self.store.commit(*self.scope, op, request, trip=trip)
            self.pending = None
            return self._saved(response, saved, True)
        proposal = dict(proposalId=uuid4().hex, confirmationId=uuid4().hex, baseRevision=p["baseRevision"],
                        tripRevision=base, owner=self.scope[0], tripId=self.scope[1], route=route,
                        budget=dict(limitFen=route["budgetFen"], knownFen=route.get("spentFen"),
                                    remainingFen=route.get("remainingFen")))
        self.pending = deepcopy(proposal), data, self.clock(), memory
        response["data"] = dict(proposal=proposal, adopted=False, canAdopt=route["status"] == "preview_only")
        return response

    @staticmethod
    def _saved(response, saved, adopted):
        return dict(response, changed=["trip"], nextActions=["open_trip"],
                    data=dict(adopted=adopted, tripRevision=saved["revision"], trip=saved["trip"]))


def locks(data):
    return dict(required=sorted(data.get("required", [])),
                days=[dict(start=d["start"], end=d["end"], origin=d["from"], destination=d["to"],
                           buffer=d["buffer"], visits={v["id"]: v.get("appointment") for v in d["visits"]
                                                       if v.get("must") or v.get("appointment")})
                      for d in data["days"]])


def move_visit(data, move):
    """Only move to a dated option the host has already verified."""
    pid = move["id"]
    rows = [(day, v) for day in data["days"] for v in day["visits"] if v["id"] == pid]
    targets = [v for day, v in rows if day["start"][:10] == move["date"]]
    if len(targets) != 1 or any(v.get("appointment") or v.get("must") for _, v in rows):
        raise ValueError("UNAVAILABLE_OR_LOCKED_DATE")
    for _, visit in rows:
        visit["selectedDate"] = visit is targets[0]
