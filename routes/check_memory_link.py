"""Local-only integration probe for the reviewed B snapshot. No checkout or shared writes."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .memory_demo import Modes
from .outing_chat import OutingSession
from .outing_memory import AgentMemory
from .providers import instant

REF = "34a7915451cde7f0713eda0b53077c1d2c6f1a20"


class DemoModes(Modes):
    cache = {}
    errors = set()

    def choices(self, a, b, at, *, walking_only=False):
        if walking_only:
            return [dict(mode="walk", minutes=5, meters=200, walkMeters=200,
                         transfers=0, feeFen=0, lines=[], queriedAt=at.isoformat())]
        return super().choices(a, b, at)


def check(service, commands):
    statement = "独自出行希望少走路"
    commands[0]["payload"]["rawText"] = statement
    claim = commands[1]["payload"]["proposals"][0]["claims"][0]
    claim.update(field="feeling", value=statement)
    claim["evidence"][0]["snippet"] = statement
    for row in commands[:3]:
        service.execute(row["command"], row["payload"])
    payload = dict(commands[3]["payload"], tripId="demo", statement=statement,
                   useScope="outing", companionScope="solo")
    service.execute("learn", payload)
    h = service.get("hypotheses", "hypothesis-1", owner="u-demo")
    binding = dict(owner="u-demo", hypothesisId=h["hypothesisId"], revision=h["revision"], feature="less_walk")
    bridge = AgentMemory(service, "u-demo", "demo", lambda: [binding])
    discovery = dict(items={"a": dict(place="合成公园", kind="park")}, reserves={},
                     now=instant("2026-12-24T13:00+08:00"), rail=True)
    intent = dict(day="明天", start="两点", deadline="五点", origin="起点", destination="终点",
                  park="must", prefer="none")
    session = OutingSession(discovery, intent, DemoModes(), memory=bridge)
    results = [session.current(), session.edit("和朋友一起", 0, "friends"),
               session.edit("撤销", 1, "back"), session.edit("延后半小时", 2, "later")]
    service.execute("correct", dict(operationId="disable", owner="u-demo", baseRevision=service.revision,
                    targetType="hypothesis", targetId=h["hypothesisId"], changes={"status": "disabled"}))
    results.append(session.current())
    results.append(session.edit("撤销", session.revision, "restore"))
    return [(r["memoryRevision"], r["suggestion"]["decision"]["source"],
             r["suggestion"]["walkMeters"]) for r in results]


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        archive = Path(tmp) / "reviewed.zip"
        subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), REF,
                        "memory", "test-fixtures/agent-week1.json"], check=True)
        with ZipFile(archive) as data:
            commands = json.loads(data.read("test-fixtures/agent-week1.json"))["commands"]
        sys.path.insert(0, str(archive))
        from memory.service import AgentService
        values = check(AgentService(), commands)
        print("synthetic B+C", values)
        if [v[1] for v in values] != ["memory", "default", "memory", "memory", "default", "default"]:
            sys.exit("unexpected preference lifecycle")
