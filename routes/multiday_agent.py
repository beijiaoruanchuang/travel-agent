"""C host adapter for dated, priced itineraries. Inputs are supplied by the host."""
from copy import deepcopy
from time import monotonic
from uuid import uuid4

from .multiday import optimize
from .day_edits import arrange, impact
from .day_progress import resume_day
from .providers import natural, instant


def finish_day(trip, request):
    """Record a reported overnight arrival, never infer visited places."""
    if not trip or trip.get("kind") != "multiday" or trip["status"] == "finished":
        raise ValueError("NO_ACTIVE_DAY")
    progress = trip.setdefault("progress", [])
    days = trip["route"]["days"]
    day = days[len(progress)]
    arrival = instant(request["arrival"])
    log = trip.get("dayProgress", [])
    if (request["date"] != day["date"] or request["anchor"] != day["steps"][-1]["destination"]
            or progress and arrival <= instant(progress[-1]["arrival"])
            or arrival <= instant(day["start"]) or log and arrival <= instant(log[-1]["departure"])):
        raise ValueError("INVALID_DAY_ARRIVAL")
    visited = request["visited"]
    reported = [event["stopId"] for event in log]
    offered = {s["destination"] for s in day["steps"] if "place" in s} | set(reported)
    if not isinstance(visited, list) or not set(visited) <= offered or len(set(visited)) != len(visited):
        raise ValueError("INVALID_VISITS")
    ready = request.get("readyAt", request["arrival"])
    if instant(ready) < arrival:
        raise ValueError("INVALID_READY_TIME")
    if log and not log[-1]["variableFenEstimated"] and request["spentFen"] < log[-1]["variableFen"]:
        raise ValueError("DECREASING_DAY_TOTAL")
    progress.append(dict(date=day["date"], arrival=request["arrival"], readyAt=ready, anchor=request["anchor"],
                         visited=list(dict.fromkeys(reported + visited)), stops=log, spentFen=natural(request["spentFen"])))
    trip.pop("dayProgress", None)
    done = len(progress) == len(days)
    trip["status"] = "finished" if done else "active"
    trip["route"]["status"] = "finished" if done else "refresh_required"
    trip["actualFen"] = sum(e["spentFen"] for e in progress)
    return trip


def remaining(data, saved, factory, memory):
    events = saved.get("progress", []) if saved else []
    log = saved.get("dayProgress", []) if saved else []
    if not events and not log:
        return optimize(data, provider=factory(), memory=memory)
    work = deepcopy(data)
    work["days"] = work["days"][len(events):]
    spent = sum(e["spentFen"] for e in events)
    seen = {pid for e in events for pid in e["visited"]}
    seen.update(e["stopId"] for e in log)
    work["required"] = sorted(set(work.get("required", [])) - seen)
    work["budgetFen"] -= spent
    next_day = work["days"][0]
    if log:
        resume_day(next_day, log)
    elif instant(events[-1]["readyAt"]) > instant(next_day["start"]):
        next_day["start"] = events[-1]["readyAt"]
    if work["budgetFen"] < 0 or instant(next_day["start"]) >= instant(next_day["end"]):
        reason = "trip_budget" if work["budgetFen"] < 0 else "missed_day"
        return dict(status="blocked", rejected={reason: 1}, budgetFen=data["budgetFen"])
    for day in work["days"]:
        already = {e["stopId"] for e in log} if day is next_day else set()
        if any(v["id"] in seen - already and (v.get("must") or v.get("appointment")) for v in day["visits"]):
            return dict(status="blocked", rejected={"locked_repeat": 1}, budgetFen=data["budgetFen"])
        day["visits"] = [v for v in day["visits"] if v["id"] not in seen]
    result = optimize(work, provider=factory(), memory=memory)
    result.update(budgetFen=data["budgetFen"], actualFen=spent, completedDays=len(events))
    if "days" in result:
        if log:
            result["days"][0]["reportedStops"] = log
        result["days"] = saved["route"]["days"][:len(events)] + result["days"]
        result["spentFen"] += spent
    return result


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
        if command not in ("suggest", "revisePlan", "undoTrip", "finishDay", "leaveStop"):
            return self.service.execute(command, p)
        op = p["operationId"]
        if not isinstance(op, str) or not op.strip():
            raise ValueError("INVALID_OPERATION_ID")
        request = dict(p, command=command)
        base = natural(p["tripRevision"])
        common = {"owner", "tripId", "operationId", "tripRevision", "baseRevision"}
        undo = command == "undoTrip"
        finish = command == "finishDay"
        leave = command == "leaveStop"
        adopt = command == "revisePlan" and p.get("adopt") is True
        extra = ({"stopId", "departure"} if leave else
                 {"date", "anchor", "arrival", "visited", "spentFen"} if finish else
                 {"target"} if undo else {"proposalId", "confirmationId", "adopt"} if adopt
                 else {"proposalId", "budgetFen", "move", "arrange"} if command == "revisePlan" else set())
        optional = {"variableFen", "walkMeters"} if leave else {"readyAt"} if finish else set()
        if p.keys() - common - extra - optional:
            raise ValueError("UNSUPPORTED_MULTIDAY_EDIT")
        response = dict(ok=True, command=command, operationId=op, revision=self.service.revision,
                        unknowns=[], changed=[], nextActions=["review_proposal"])
        if adopt or undo or finish or leave:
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
        if undo or finish or leave:
            if (finish or leave) and not extra <= p.keys():
                raise ValueError("MISSING_DAY_FACTS")
            if (finish and current["trip"] and not current["trip"].get("dayProgress")
                    and current["trip"]["route"]["status"] == "refresh_required"):
                raise ValueError("REPLAN_BEFORE_NEXT_DAY")
            saved = self.store.commit(*self.scope, op, request)
            self.pending = None
            return self._saved(response, saved, False)
        memory = self._memory()
        progress = (current["trip"] or {}).get("progress", [])
        log = (current["trip"] or {}).get("dayProgress", [])
        if current["trip"] and current["trip"]["status"] == "finished":
            raise ValueError("TRIP_FINISHED")
        data = deepcopy(self.data)
        before = (current["trip"] or {}).get("route", {})
        if command == "suggest" and current["trip"]:
            saved = current["trip"]
            data["budgetFen"] = saved["route"]["budgetFen"]
            for move in saved.get("moves", []):
                move_visit(data, move)
            if locks(data) != saved.get("locks"):
                raise ValueError("MULTIDAY_LOCKS_CHANGED")
            for day in data["days"]:
                edit = saved.get("arrangements", {}).get(day["start"][:10])
                if edit:
                    day["arrangement"] = edit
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
            before = proposal["route"]
            if "arrange" in p:
                if "move" in p:
                    raise ValueError("AMBIGUOUS_DAY_EDIT")
                if p["arrange"] == "reset":
                    for day in data["days"][len(progress):]:
                        day.pop("arrangement", None)
                else:
                    arrange(data, before, p["arrange"], len(progress))
            if "budgetFen" in p:
                data["budgetFen"] = natural(p["budgetFen"])
            if "move" in p:
                if any(p["move"]["id"] == e["stopId"] for e in log):
                    raise ValueError("STOP_COMPLETED")
                if any("arrangement" in day for day in data["days"][len(progress):]):
                    raise ValueError("USE_ARRANGE_OR_RESET")
                if any(p["move"]["date"] <= e["date"] or p["move"]["id"] in e["visited"] for e in progress):
                    raise ValueError("DAY_COMPLETED")
                move_visit(data, p["move"])
        route = remaining(data, current["trip"], self.factory, self.memory)
        if (memory != self._memory() or p["baseRevision"] != self.service.revision
                or base != self.current()["revision"]):
            raise ValueError("STALE_PREVIEW")
        route["baseRevision"] = base
        if adopt:
            if route != proposal["route"] or self.clock()-created > 300:
                raise ValueError("ROUTE_CHANGED_REVIEW_AGAIN")
            route["status"] = "active" if progress or log else "planned"
            trip = dict(kind="multiday", status=route["status"], progress=progress, dayProgress=log,
                        owner=self.scope[0], tripId=self.scope[1],
                        arrangements={d["start"][:10]: d["arrangement"] for d in data["days"] if "arrangement" in d},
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
        if route["status"] == "blocked" and before.get("days") and command == "revisePlan":
            response["data"] = dict(proposal=deepcopy(self.pending[0]), adopted=False, canAdopt=False,
                                    rejectedEdit=route, preserved=True)
            return response
        self.pending = deepcopy(proposal), data, self.clock(), memory
        response["data"] = dict(proposal=proposal, adopted=False, canAdopt=route["status"] == "preview_only")
        response["data"]["dayChanges"] = impact(before, route)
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
