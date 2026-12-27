"""Run the synthetic delay example from the repository root."""
import json
from pathlib import Path

from .providers import FixtureProvider
from .replan import RouteSession


def replay(data):
    session = RouteSession(data["plan"], FixtureProvider(data))
    initial = session.preview()["before"]
    event = data["delay"]
    session.observe_queue("delay", initial["baseRevision"], event["stopId"], event["queue"])
    proposal = session.preview()
    adopted = session.adopt("accept", proposal)
    restored = session.undo("restore", adopted["baseRevision"], "accept")
    return {"initial": initial, "proposal": proposal, "adopted": adopted, "restored": restored}


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "test-fixtures/route-delay.json"
    print(json.dumps(replay(json.loads(path.read_text(encoding="utf-8"))), indent=2))
