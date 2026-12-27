"""End-to-end smoke test with B from the merged tree, or its reviewed main archive."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .agent_runtime import agent_type
from .beijing_places import nearby
from .evidence_cli import key
from .outing_chat import OutingSession
from .outing_replay import demo_session
from .route_agent import RouteAgent
from .transit import BeijingModes
from .trip_store import TripStore
from .trip_cli import TripCommands

def beijing():
    intent = dict(origin="国家大剧院", destination="北京南站", start="两点", deadline="五点",
                  day="明天", museum="must", gallery="wish", prefer="none")
    token = key("AMAP_WEB_KEY")
    discovery = nearby(intent, token)
    if "reason" in discovery:
        raise ValueError(discovery["reason"])
    points = dict(discovery["anchors"])
    points.update({k: row["point"] for k, row in discovery["items"].items()})
    return OutingSession(discovery, intent, BeijingModes(points, token, limit=32))


def verify(service, db, session):
    args = dict(owner="demo-user", tripId="demo-trip")
    agent = RouteAgent.from_outing(service, TripStore(db), session, "demo-user", "demo-trip")
    base = dict(**args, baseRevision=service.revision, tripRevision=0)
    first = agent.execute("suggest", dict(base, operationId="suggest-1"))["data"]["proposal"]
    print("map (provider polylines, navigation URI)", [(len(x["polylines"]), bool(x["navigationUri"]))
                                                        for x in first["map"]["legs"]])
    print("suggest", [s["place"] for s in first["stops"]], first["route"]["source"],
          first["route"]["slack"], first["budget"])
    optional = [s for s in first["stops"] if not s["locked"]]
    if not optional:
        raise ValueError("no optional stop for test")
    change = dict(op="remove", candidateId=optional[0]["candidateId"])
    data = agent.execute("revisePlan", dict(base, operationId="revise-1", proposalId=first["proposalId"],
                                            changes=[change]))["data"]
    revised = data["proposal"]
    print("revisePlan", data["delta"], revised["budget"])
    request = dict(base, operationId="adopt-1", proposalId=revised["proposalId"],
                   confirmationId=revised["confirmationId"], adopt=True, acknowledgeUnknowns=True)
    receipt = agent.execute("revisePlan", request)
    reopened = RouteAgent(type(service)(), TripStore(db), agent.plan, agent.factory)
    saved = reopened.current()
    if (saved["revision"] != 1 or saved["trip"] != receipt["data"]["trip"]
            or reopened.execute("revisePlan", request) != receipt):
        raise AssertionError("reopen or retry mismatch")
    print("adopt and reopen", saved["revision"], saved["trip"]["order"], saved["trip"]["status"])
    undo = reopened.execute("undoTrip", dict(args, operationId="undo-1", tripRevision=1, target="adopt-1"))
    if undo["data"]["tripRevision"] != 2 or TripStore(db).read(*agent.scope)["trip"] is not None:
        raise AssertionError("undo mismatch")
    print("undo OK, revision 2")
    commands = TripCommands(service, agent.store, session, *agent.scope)
    commands.run("采纳行程")
    commands.run("确认采纳")
    session.edit("逛完第一站，晚了15分钟", session.revision, "leave")
    resumed = TripCommands.resume(type(service)(), TripStore(db), *agent.scope, session.provider)
    print("resumed", resumed.session.current()["progress"])
    resumed.session.edit("确认直接返程", 0, "back")
    resumed.run("采纳行程")
    print(resumed.run("确认采纳"))
    resumed.session.edit("16:55到达终点", 1, "finish")
    print(resumed.run("查看已存行程"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    print("Real AMap with test times and unknown venue fees" if args.live else "Synthetic transport")
    with TemporaryDirectory() as tmp, agent_type() as service:
        verify(service(), Path(tmp) / "test.sqlite", beijing() if args.live else demo_session())
