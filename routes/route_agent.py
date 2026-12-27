"""C's composition root over the unchanged B AgentService and a scoped trip store."""
from copy import deepcopy
from time import monotonic
from uuid import uuid4

from .mixed import compare_modes
from .planner import evaluate
from .providers import instant, natural
from .beijing_outing import LocalWalk, outing_plan
from .outing_windows import apply_window
from .route_view import map_view, change_card
from .recommend import applicable
from .route_risks import forecast


def calculate(plan, provider):
    cap = plan["budgetFen"]
    if cap is not None:
        natural(cap)
    if plan["mode"] == "mixed":
        result = compare_modes(plan, provider, max_walk=plan.get("maxWalk"), prefer=plan.get("prefer", "fast"))
        if not result["suggestion"]:
            rejected = dict(result["rejected"])
            budget = "over" if "budget" in rejected and set(rejected) == {"budget"} else "unverified"
            return (dict(status="blocked", reason=result["reason"], rejected=rejected,
                         source=provider.source, baseRevision=plan["baseRevision"]),
                    dict(status=budget, limitFen=cap))
        route = result["suggestion"]["route"]
    else:
        route = evaluate(plan, provider)
    incomplete = any(u["reason"] == "fees" for u in route["unknowns"]) or route["slack"] is None
    known = route["knownFen"]
    route["travelStatus"] = "computed" if route["slack"] is not None else "unavailable"
    route["risk"] = forecast(route, plan["stops"])
    status = ("over" if cap is not None and known > cap else "partial" if incomplete else
              "within" if cap is not None else "priced")
    budget = dict(status=status, limitFen=cap, knownFen=known,
                  remainingFen=None if incomplete or cap is None else cap - known)
    return route, budget


class RouteAgent:
    """Single writer per B service. The host supplies a trusted catalog and fresh provider factory."""
    def __init__(self, service, store, plan, provider_factory, *, clock=monotonic):
        self.service, self.store, self.factory, self.clock = service, store, provider_factory, clock
        self.plan = deepcopy(plan)
        self.scope = plan["owner"], plan["tripId"]
        self.catalog = {s["stopId"]: s for s in self.plan["stops"]}
        self.start, self.end = plan["order"][0], plan["order"][-1]
        self.preview = {}
        self.operations = {}
        self.check_session = None
        self.refresh_required = False
        if (not all(isinstance(x, str) and x.strip() for x in self.scope)
                or len(self.catalog) != len(plan["stops"]) or self.start == self.end):
            raise ValueError("INVALID_SCOPE_OR_CATALOG")

    @classmethod
    def from_outing(cls, service, store, session, owner, trip_id, *, budget_fen=None, fees=None):
        view = session.current()
        pick = view["suggestion"]
        if not pick:
            raise ValueError("NO_CURRENT_ROUTE")
        if session.snapshot and (session.snapshot.owner, session.snapshot.trip_id, session.snapshot.revision) != (
                owner, trip_id, service.revision):
            raise ValueError("MEMORY_SCOPE_MISMATCH")
        state = session.state
        order = pick["route"]["order"]
        items = {k: session.catalog[k] for k in state["active"]}
        points = dict(session.discovery.get("anchors", {}))
        points.update({k: item.get("point") for k, item in session.catalog.items()})
        plan, _ = outing_plan(session.discovery, items, state["start"], state["deadline"])
        plan.update(owner=owner, tripId=trip_id, order=order, budgetFen=budget_fen, maxWalk=state["maxWalk"],
                    prefer=pick["decision"]["preference"], completed=[p["sourceId"] for p in view["progress"][:-1]])
        plan["stops"][0].update(stopId=order[0], place=pick["names"][0])
        plan["stops"][-1].update(place=pick["names"][-1], feeFen=0, openingKnown=True)
        basis = list(pick["basis"])
        if pick["decision"]["basis"]:
            basis.append(pick["decision"]["basis"])
        plan.update(progress=view["progress"], companions=state["companions"], dependencies=basis,
                    preferenceSource=pick["decision"]["source"], sequence=list(state["sequence"]))
        for stop in plan["stops"]:
            stop["point"] = points.get(stop["stopId"])
        for stop in plan["stops"][1:-1]:
            key = stop["stopId"]
            item = items[key]
            kind = item["kind"]
            stop.update(place=item["place"], kind=kind, stay=state["stays"].get(kind, 20),
                        district=item.get("district"), address=item.get("address"),
                        requested=state["intent"].get(kind, "none"),
                        manualHours=[v.isoformat() for v in state["hours"].get(key, ())],
                        hours=item.get("hours"), hoursDate=item.get("hoursDate"),
                        locked=state["intent"].get(kind) == "must" or key in state["bookings"],
                        reserved=key in state["bookings"], feeFen=(fees or {}).get(key))
            if key in state["bookings"]:
                stop["admission"] = [v.isoformat() for v in state["bookings"][key]]
            apply_window(stop, state)
        plan["stops"].extend(dict(stopId=p["sourceId"], place=p["place"]) for p in view["progress"][:-1])
        agent = cls(service, store, plan, lambda: LocalWalk(session.provider), clock=session.clock)

        def check():
            if session.finished or session.revision != view["revision"] or session.clock() >= session.created + 600:
                raise ValueError("STALE_OUTING")
            if session.memory and session.memory.read() != session.snapshot:
                raise ValueError("MEMORY_REVISION_CONFLICT")
        agent.check_session = check
        return agent

    def current(self):
        return self.store.read(*self.scope)

    @classmethod
    def reopen(cls, service, store, owner, trip_id, provider_factory):
        """Start a new proposal chain. Never reuse saved travel estimates as fresh data."""
        saved = store.read(owner, trip_id)
        trip = saved["trip"]
        if trip and trip.get("kind") == "multiday":
            raise ValueError("USE_MULTIDAY_AGENT")
        if not trip or (trip["owner"], trip["tripId"]) != (owner, trip_id):
            raise ValueError("TRIP_NOT_FOUND")
        if trip["status"] == "finished":
            raise ValueError("TRIP_FINISHED")
        revision = service.revision
        plan = {k: v for k, v in trip.items() if k not in (
            "route", "budget", "proposalId", "memoryRevision", "status")}
        valid = []
        for dep in trip.get("dependencies", []):
            try:
                row = service.get("hypotheses", dep["hypothesisId"], owner=owner)
            except Exception as exc:
                if getattr(exc, "code", None) != "NOT_FOUND":
                    raise ValueError("MEMORY_UNAVAILABLE") from None
                continue
            ctx = dict(owner=owner, tripId=trip_id, companions=trip["companions"], use="outing")
            if (row.get("hypothesisId") == dep["hypothesisId"] and row["revision"] == dep["revision"]
                    and applicable(row, ctx, instant(plan["departure"]))):
                valid.append(dep)
        invalid = valid != trip.get("dependencies", []) or (
            "dependencies" not in trip and trip["memoryRevision"] != revision)
        if invalid and trip.get("preferenceSource") != "explicit" and not any(
                d["feature"] == trip.get("prefer") for d in valid):
            plan.update(prefer="fast", preferenceSource="default")
        plan["dependencies"] = valid
        agent = cls(service, store, plan, provider_factory)
        agent.refresh_required = invalid
        def check():
            if agent.current()["revision"] != saved["revision"]:
                raise ValueError("TRIP_REVISION_CONFLICT")
            if service.revision != revision:
                raise ValueError("MEMORY_REVISION_CONFLICT")
        agent.check_session = check
        return agent

    def candidates(self):
        return [dict(candidateId=k, place=self.catalog[k]["place"], stayMinutes=self.catalog[k]["stay"],
                     locked=self.catalog[k]["locked"], intentIds=self.catalog[k].get("intentIds", []))
                for k in self.plan["order"][1:-1]]

    def _bind(self, proposal, revision):
        plan = deepcopy(self.plan)
        catalog = {s["stopId"]: s for s in plan["stops"]}
        order = [self.start]
        for candidate in proposal["stops"]:
            key = candidate["candidateId"]
            stop = catalog.get(key)
            if (not stop or key in order or key == self.end or key in plan["completed"]
                    or stop["place"] != candidate["place"]):
                raise ValueError("INVALID_ROUTE_STOP")
            if candidate["stayMinutes"] is not None:
                if stop.get("admission") and candidate["stayMinutes"] != stop["stay"]:
                    raise ValueError("REFRESH_ADMISSION_WINDOW")
                stop["stay"] = natural(candidate["stayMinutes"])
            stop["locked"] = candidate["locked"]
            stop["intentIds"] = candidate["basis"]["intentIds"]
            stop["candidateId"] = key
            order.append(key)
        order.append(self.end)
        protected = [k for k in self.plan["order"][1:-1]
                     if self.catalog[k].get("appointment") or self.catalog[k].get("reserved")]
        if not set(protected).issubset(order):
            raise ValueError("RESERVED_STOP")
        if proposal["parentProposalId"] is None:
            locked = [k for k in self.plan["order"][1:-1] if self.catalog[k]["locked"]]
            if [k for k in order if k in locked] != locked or any(not catalog[k]["locked"] for k in locked):
                raise ValueError("LOCKED_STOP")
        covered = {i for k in order[1:] for i in catalog[k].get("intentIds", [])}
        if not set(plan.get("requiredIntentIds", [])).issubset(covered):
            raise ValueError("MISSING_REQUIRED_INTENT")
        plan.update(order=order, baseRevision=revision)
        return plan

    @staticmethod
    def _snapshot(plan, proposal):
        stops = {s["stopId"]: s for s in plan["stops"]}
        fields = ("owner", "tripId", "departure", "deadline", "buffer", "mode", "order", "completed",
                  "budgetFen", "prefer", "maxWalk", "requiredIntentIds", "version", "origin",
                  "dependencies", "companions", "preferenceSource", "progress", "sequence")
        stop_fields = ("stopId", "candidateId", "place", "locked", "intentIds", "openingKnown", "feeFen",
                       "queue", "stay", "opensAt", "closesAt", "appointment", "admission", "reserved",
                       "kind", "point", "district", "address", "requested", "hours", "hoursDate", "manualHours")
        return dict({k: plan[k] for k in fields if k in plan},
                    stops=[{f: stops[k][f] for f in stop_fields if f in stops[k]}
                           for k in plan["completed"] + plan["order"]],
                    proposalId=proposal["proposalId"], memoryRevision=proposal["baseRevision"],
                    route=proposal["route"], budget=proposal["budget"],
                    status="active" if plan.get("progress") else "planned")

    def execute(self, command, payload):
        if command not in ("suggest", "revisePlan", "undoTrip"):
            raise ValueError("INVALID_ROUTE_COMMAND")
        if (payload.get("owner"), payload.get("tripId")) != self.scope:
            raise ValueError("SCOPE_MISMATCH")
        operation = payload["operationId"]
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("INVALID_OPERATION_ID")
        revision = natural(payload["tripRevision"])
        adopt = payload.get("adopt", False)
        if type(adopt) is not bool or "proposal" in payload:
            raise ValueError("INVALID_REQUEST")
        if adopt or command == "undoTrip":
            if operation in self.operations:
                raise ValueError("OPERATION_ID_REUSED")
            return self._commit(command, payload)
        if self.current()["revision"] != revision:
            raise ValueError("TRIP_REVISION_CONFLICT")
        if self.check_session:
            self.check_session()
        if natural(payload["baseRevision"]) != self.service.revision:
            raise ValueError("MEMORY_REVISION_CONFLICT")
        self.store.receipt(*self.scope, operation, {"command": command})
        if operation in self.operations:
            old, response = self.operations[operation]
            if old != (command, payload):
                raise ValueError("OPERATION_ID_REUSED")
            if self.clock() - self.preview[response["data"]["proposalId"]]["started"] >= 600:
                raise ValueError("PREVIEW_EXPIRED")
            return deepcopy(response)
        parent = None
        if command == "revisePlan":
            parent = self._get(payload)
        request = {k: v for k, v in payload.items() if k != "tripRevision"}
        if command == "suggest":
            request.setdefault("candidates", self.candidates())
            for field, key in (("startAt", "departure"), ("endAt", "deadline"), ("budgetFen", "budgetFen")):
                if field in request.get("demand", {}) and request["demand"][field] != self.plan[key]:
                    raise ValueError("DEMAND_MISMATCH")
        if command == "suggest" and request["candidates"] == [] and len(self.plan["order"]) == 2:
            pid = "direct-" + uuid4().hex
            direct = dict(proposalId=pid, owner=self.scope[0], tripId=self.scope[1], stops=[],
                          parentProposalId=None, baseRevision=self.service.revision, status="proposal", locks=[])
            result = dict(ok=True, command=command, operationId=operation, revision=self.service.revision,
                          changed=[], unknowns=[], data=dict(proposalId=pid, proposal=direct))
        else:
            result = deepcopy(self.service.execute(command, request))
        proposal = result["data"]["proposal"]
        if (proposal["owner"], proposal["tripId"]) != self.scope:
            raise ValueError("SCOPE_MISMATCH")
        plan = self._bind(proposal, revision)
        started = self.clock()
        route, budget = calculate(plan, self.factory())
        if self.service.revision != proposal["baseRevision"] or self.current()["revision"] != revision:
            raise ValueError("STALE_PREVIEW")
        token = uuid4().hex
        proposal.update(route=route, budget=budget, tripRevision=revision, confirmationId=token)
        proposal["map"] = map_view(route, plan["stops"])
        allowed = (route["status"] in ("within_constraints", "unknown") and route.get("slack") is not None
                   and budget["status"] != "over" and not (plan["budgetFen"] is not None and
                                                            budget["status"] == "partial"))
        result["unknowns"] = [u for u in result["unknowns"] if u["type"] != "route"]
        if self.refresh_required:
            result["unknowns"].append(dict(type="memory", reason="重新核对偏好，已忽略失效依据"))
        for stop in proposal["stops"]:
            if stop["basis"]["status"] == "unknown" and not any(
                    u.get("id") == stop["candidateId"] for u in result["unknowns"]):
                result["unknowns"].append(dict(type="candidate", id=stop["candidateId"], field="basis"))
        result["unknowns"].extend(dict(type="route", **u) for u in route.get("unknowns", []))
        result["data"].update(adopted=False, canAdopt=allowed)
        result["nextActions"] = ["review_proposal", "revisePlan"] if allowed else ["revisePlan"]
        if parent:
            before = parent["result"]["data"]["proposal"]["route"]
            if route.get("slack") is not None and before.get("slack") is not None:
                result["data"]["delta"] = change_card(before, route, plan["stops"], plan.get("dependencies", []))
        entry = dict(plan=plan, result=deepcopy(result), started=started)
        self.preview[proposal["proposalId"]] = entry
        self.operations[operation] = deepcopy((command, payload)), entry["result"]
        return result

    def _get(self, payload):
        entry = self.preview.get(payload.get("proposalId"))
        if not entry or entry["plan"]["baseRevision"] != payload["tripRevision"]:
            raise ValueError("UNKNOWN_OR_STALE_PROPOSAL")
        if entry["result"]["revision"] != self.service.revision:
            raise ValueError("MEMORY_REVISION_CONFLICT")
        return entry

    def _commit(self, command, payload):
        operation = payload["operationId"]
        request = dict(payload, command=command)
        allowed = {"command", "owner", "tripId", "tripRevision", "operationId", "baseRevision"}
        allowed |= {"target"} if command == "undoTrip" else {"adopt", "proposalId", "confirmationId",
                                                            "acknowledgeUnknowns"}
        if command == "suggest" or request.keys() - allowed:
            raise ValueError("REVIEW_BEFORE_ADOPTION")
        prior = self.store.receipt(*self.scope, operation, request)
        if prior:
            return self._response(request, prior)
        trip = None
        if command == "revisePlan":
            entry = self._get(payload)
            if self.check_session:
                self.check_session()
            data = entry["result"]["data"]
            proposal = data["proposal"]
            if natural(payload["baseRevision"]) != self.service.revision:
                raise ValueError("MEMORY_REVISION_CONFLICT")
            if payload.get("confirmationId") != proposal["confirmationId"] or not data["canAdopt"]:
                raise ValueError("UNCONFIRMED_OR_BLOCKED")
            if self.clock() - entry["started"] >= 600:
                raise ValueError("PREVIEW_EXPIRED")
            if entry["result"]["unknowns"] and payload.get("acknowledgeUnknowns") is not True:
                raise ValueError("REVIEW_UNKNOWNS")
            trip = self._snapshot(entry["plan"], proposal)
        saved = self.store.commit(*self.scope, operation, request, trip=trip)
        return self._response(request, saved)

    @staticmethod
    def _response(request, saved):
        return dict(ok=True, command=request["command"], operationId=request["operationId"],
                    revision=request.get("baseRevision"), data=dict(adopted=request["command"] == "revisePlan",
                    tripRevision=saved["revision"], trip=saved["trip"]), nextActions=["open_trip"])
