"""Pure proposals and a single-session reference for the client's transaction rules."""
from copy import deepcopy

from .planner import evaluate
from .providers import natural
from .identifiers import ids
from .placement import place


def propose(plan, provider):
    before = evaluate(plan, provider)
    result = {"before": before, "candidate": None, "blocked": []}
    if not before["conflicts"]:
        return result
    stops = {s["stopId"]: s for s in plan["stops"]}
    order = plan["order"]
    required = ids(plan.get("requiredIntentIds", []))
    coverage = {k: ids(stops[k].get("intentIds", [])) for k in order[1:]} if required else {}
    choices = []
    for i in range(1, len(order) - 1):
        key = order[i]
        stop = stops[key]
        if stop["locked"] or "appointment" in stop:
            result["blocked"].append({"stopId": key, "reason": "protected"})
            continue
        remaining = order[:i] + order[i+1:]
        if required:
            missing = required.difference(*(coverage[k] for k in remaining[1:]))
            if missing:
                result["blocked"].append({"stopId": key, "reason": "required_intent",
                                          "intentIds": sorted(missing)})
                continue
        after = evaluate(dict(plan, order=remaining), provider)
        if after["status"] != "within_constraints":
            result["blocked"].append({"stopId": key, "reason": after["status"],
                                      "unknowns": after["unknowns"], "conflicts": after["conflicts"]})
            continue
        choices.append({"skip": key, "affected": order[i:], "after": after,
                        "reason": before["conflicts"]})
    if choices:
        result["candidate"] = max(choices, key=lambda c: c["after"]["minSlack"])
    return result


class RouteSession:
    """One trip, one writer, in memory. Never writes episodes or user preferences."""

    def __init__(self, plan, provider, *, placement_inputs=None):
        self._plan = deepcopy(plan)
        self._provider = provider
        self._receipts = {}
        self._undo = []
        self._inputs = deepcopy(placement_inputs)

    def preview(self):
        return propose(self._plan, self._provider)

    def preview_multistop(self):
        """Compare the current remaining order without creating an adoptable edit."""
        from .multistop import optimize
        return optimize(self._plan, self._provider)

    def preview_edit(self, replace=None):
        if self._inputs is None:
            raise ValueError("MISSING_CANDIDATES")
        unavailable = set(self._plan["order"] + self._plan["completed"])
        inputs = dict(self._inputs)
        inputs["candidates"] = [c for c in inputs["candidates"] if c["stopId"] not in unavailable]
        return place(self._plan, self._provider, **inputs, replace=replace)

    def _apply(self, operation_id, revision, command, change):
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("INVALID_OPERATION_ID")
        request = (natural(revision), command)
        if operation_id in self._receipts:
            previous, receipt = self._receipts[operation_id]
            if previous != request:
                raise ValueError("OPERATION_ID_REUSED")
            return deepcopy(receipt)
        if revision != self._plan["baseRevision"]:
            raise ValueError("REVISION_CONFLICT")
        plan, history = deepcopy(self._plan), self._undo.copy()
        change(plan, history)
        plan["baseRevision"] += 1
        receipt = evaluate(plan, self._provider)
        self._receipts[operation_id] = deepcopy((request, receipt))
        self._plan, self._undo = plan, history
        return receipt

    def observe_queue(self, operation_id, revision, stop_id, queue):
        def update(plan, history):
            for stop in plan["stops"]:
                if stop["stopId"] == stop_id:
                    stop["queue"] = natural(queue)
                    return
            raise ValueError("UNKNOWN_STOP")

        return self._apply(operation_id, revision, ("queue", stop_id, natural(queue)), update)

    def adopt(self, operation_id, proposal):
        def update(plan, history):
            if self._provider.source != "fixture":
                raise ValueError("PREVIEW_ONLY")
            if not proposal.get("candidate"):
                raise ValueError("INVALID_PROPOSAL")
            expected = (self.preview_edit(proposal["candidate"]["replace"])
                        if "trials" in proposal else self.preview())
            if proposal != expected:
                raise ValueError("INVALID_PROPOSAL")
            history.append((operation_id, plan["order"]))
            plan["order"] = list(proposal["candidate"]["after"]["order"])

        return self._apply(operation_id, proposal["before"]["baseRevision"],
                           ("adopt", proposal), update)

    def undo(self, operation_id, revision, target):
        def update(plan, history):
            if not history or history[-1][0] != target:
                raise ValueError("UNDO_CONFLICT")
            plan["order"] = history.pop()[1]

        return self._apply(operation_id, revision, ("undo", target), update)
