"""Explicit interactive confirmation and offline reading of accepted plans."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from .route_agent import RouteAgent
from .trip_store import TripStore
from .providers import instant


def summary(snapshot):
    trip = snapshot["trip"]
    if not trip:
        return f"行程版本 {snapshot['revision']} · 尚无已采纳路线"
    if trip.get("kind") == "multiday":
        if trip["status"] == "finished":
            return f"行程已结束 · 实际支出 {trip['actualFen']/100:g} 元"
        if trip["route"]["status"] == "refresh_required":
            if trip.get("dayProgress"):
                last = trip["dayProgress"][-1]
                return f"{last['departure'][11:16]} 已离开{last['place']} · 后续路线待重算"
            return f"已结束 {len(trip['progress'])} 天 · 后续路线待重算"
        return f"已保存版本 {snapshot['revision']} · {len(trip['route']['days'])} 天 · 预计 {trip['route']['spentFen']/100:g} 元"
    if trip["status"] == "finished":
        return f"行程已结束 · {trip['arrival']}"
    names = {s["stopId"]: s.get("place", s["stopId"]) for s in trip["stops"]}
    return f"已保存版本 {snapshot['revision']} · " + " → ".join(names[k] for k in trip["order"])


class TripCommands:
    @staticmethod
    def multiday(service, store, owner, trip_id, data, **options):
        from .multiday_agent import MultiDayAgent
        return MultiDayAgent(service, store, owner, trip_id, data, **options)

    commands = {"采纳行程", "确认采纳", "查看已存行程", "撤销采纳"}

    def __init__(self, service, store, session, owner, trip_id):
        self.service, self.store, self.session = service, store, session
        self.scope = owner, trip_id
        if session.recall_index and session.recall_index.scope != self.scope:
            raise ValueError("MEMORY_SCOPE_MISMATCH")
        self.pending = None
        self.seen = store.read(*self.scope)
        self.instance = uuid4().hex
        self.agent = None
        self.agent_revision = None

    def execute(self, command, payload):
        """Scoped host entry. Preserve B's own envelope for non-route commands."""
        if (payload.get("owner"), payload.get("tripId")) != self.scope:
            raise ValueError("SCOPE_MISMATCH")
        try:
            if command == "atStop":
                return dict(ok=True, data=dict(inspiration=self.session.at_stop(
                    payload["stopId"], payload["at"], dismiss=payload.get("dismiss"))))
            if command not in ("suggest", "revisePlan", "undoTrip"):
                return self.service.execute(command, payload)
            if self.agent is None or (command == "suggest" and self.agent_revision != self.session.revision):
                self.agent = RouteAgent.from_outing(self.service, self.store, self.session, *self.scope)
                self.agent_revision = self.session.revision
            response = self.agent.execute(command, payload)
            if command == "undoTrip" or response["data"].get("adopted"):
                self.seen = self.agent.current()
                self.session.persist = self._progress if self.seen["trip"] else None
            return response
        except Exception as exc:
            if not hasattr(exc, "code"):
                raise
            raise ValueError(f"Agent 请求未执行（{exc.code}），请核对版本、锁定站和候选。") from None

    def _progress(self, operation_id, event, state):
        request = dict(command="progress", tripRevision=self.seen["revision"], event=event,
                       maxWalk=state["maxWalk"], prefer=state["intent"]["prefer"])
        self.seen = self.store.commit(*self.scope, self.instance + operation_id, request)
        self.pending = None

    @classmethod
    def resume(cls, service, store, owner, trip_id, provider, **options):
        from .outing_chat import OutingSession
        from .beijing_outing import LocalWalk
        from .outing_memory import AgentMemory
        agent = RouteAgent.reopen(service, store, owner, trip_id, lambda: LocalWalk(provider))
        p = agent.plan
        if options.get("memory") is None and p.get("dependencies"):
            links = [dict(d, owner=owner) for d in p["dependencies"]]
            options["memory"] = AgentMemory(service, owner, trip_id, lambda: links)
        stops = agent.catalog
        items = {k: stops[k] for k in p["order"][1:-1]}
        if any("kind" not in v for v in items.values()) or p.get("budgetFen") is not None:
            raise ValueError("请通过 RouteAgent.reopen 重新核验此行程的约束。")
        intent = dict(origin=stops[agent.start]["place"], destination=stops[agent.end]["place"],
                      prefer=p["prefer"] if p.get("preferenceSource") == "explicit" else "none")
        for v in items.values():
            intent[v["kind"]] = "must" if v["locked"] and not v.get("reserved") else v.get("requested", "wish")
        discovery = dict(items=items, reserves={}, rail=p["buffer"] == 30,
                         anchors={k: v.get("point") for k, v in stops.items()})
        restored = dict(start=instant(p["departure"]), deadline=instant(p["deadline"]),
                        progress=p.get("progress", []), companions=p.get("companions","solo"),
                        maxWalk=p.get("maxWalk"), sequence=tuple(p.get("sequence", [])),
                        queues={k:v["queue"] for k,v in items.items()},
                        stays={v["kind"]:v["stay"] for v in items.values()},
                        bookings={k:tuple(map(instant,v["admission"])) for k,v in items.items() if v.get("admission")},
                        hours={k:tuple(map(instant,v["manualHours"])) for k,v in items.items() if v.get("manualHours")})
        session = OutingSession(discovery, intent, provider, restored=restored, **options)
        if session.snapshot and (session.snapshot.owner, session.snapshot.trip_id) != (owner, trip_id):
            raise ValueError("MEMORY_SCOPE_MISMATCH")
        commands = cls(service, store, session, owner, trip_id)
        agent.check_session()
        session.persist = commands._progress
        return commands

    def run(self, text):
        owner, trip_id = self.scope
        args = dict(owner=owner, tripId=trip_id, operationId=uuid4().hex,
                    baseRevision=self.service.revision, tripRevision=self.seen["revision"])
        if text == "查看已存行程":
            self.seen = self.store.read(*self.scope)
            self.pending = None
            return summary(self.seen)
        if text == "撤销采纳":
            if not self.seen["trip"]:
                raise ValueError("暂无可撤销的采纳。")
            request = dict(args, command="undoTrip", target=self.seen["operationId"])
            self.seen = self.store.commit(*self.scope, args["operationId"], request)
            self.session.persist = self._progress if self.seen["trip"] else None
            self.pending = None
            return summary(self.seen)
        if text == "采纳行程":
            self.pending = None
            self.agent = None
            response = self.execute("suggest", args)
            agent = self.agent
            proposal = response["data"]["proposal"]
            if not response["data"]["canAdopt"]:
                raise ValueError("路线不可采纳，请重新规划。")
            self.pending = agent, proposal
            route = proposal["route"]
            names = " → ".join(agent.catalog[k]["place"] for k in route["order"])
            costs = proposal["budget"]["knownFen"] / 100
            warning = "存在待核项（营业、费用或地点依据），" if response["unknowns"] else ""
            return (f"{names}，预计 {route['timeline'][-1]['arrival'][11:16]} 到达，"
                    f"已知费用 {costs:g} 元。{warning}请核对后输入“确认采纳”。")
        if text != "确认采纳" or not self.pending:
            raise ValueError("请先输入“采纳行程”复核当前路线。")
        agent, proposal = self.pending
        self.pending = None
        self.execute("revisePlan", dict(args, adopt=True, proposalId=proposal["proposalId"],
                                         confirmationId=proposal["confirmationId"], acknowledgeUnknowns=True))
        self.seen = agent.current()
        self.session.persist = self._progress
        return summary(self.seen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trip-db", type=Path, required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--trip-id", required=True)
    args = parser.parse_args()
    if not args.trip_db.is_file():
        parser.error("database file not found")
    print(json.dumps(TripStore(args.trip_db).read(args.owner, args.trip_id), ensure_ascii=False, indent=2))
