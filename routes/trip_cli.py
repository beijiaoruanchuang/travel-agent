"""Explicit interactive confirmation and offline reading of accepted plans."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from .route_agent import RouteAgent
from .trip_store import TripStore


def summary(snapshot):
    trip = snapshot["trip"]
    if not trip:
        return f"行程版本 {snapshot['revision']} · 尚无已采纳路线"
    names = {s["stopId"]: s.get("place", s["stopId"]) for s in trip["stops"]}
    return f"已保存版本 {snapshot['revision']} · " + " → ".join(names[k] for k in trip["order"])


class TripCommands:
    commands = {"采纳行程", "确认采纳", "查看已存行程", "撤销采纳"}

    def __init__(self, service, store, session, owner, trip_id):
        self.service, self.store, self.session = service, store, session
        self.scope = owner, trip_id
        self.pending = None
        self.seen = store.read(*self.scope)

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
            self.pending = None
            return summary(self.seen)
        if text == "采纳行程":
            self.pending = None
            agent = RouteAgent.from_outing(self.service, self.store, self.session, *self.scope)
            response = agent.execute("suggest", args)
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
        agent.execute("revisePlan", dict(args, adopt=True, proposalId=proposal["proposalId"],
                                        confirmationId=proposal["confirmationId"], acknowledgeUnknowns=True))
        self.seen = agent.current()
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
