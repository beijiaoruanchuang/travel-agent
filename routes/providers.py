"""Travel times must come from a provider, never inferred from distance."""
from datetime import datetime
from typing import Protocol


def natural(value):
    if type(value) is not int or value < 0:
        raise ValueError("expected a nonnegative integer")
    return value


def instant(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.second or dt.microsecond or dt.utcoffset().total_seconds() % 60:
        raise ValueError("expected a timezone-aware whole minute")
    return dt


class Provider(Protocol):
    source: str

    def query(self, start: str, end: str, mode: str, departure: datetime) -> dict:
        """Return minutes, meters, feeFen, queriedAt or reason."""
        ...


class FixtureProvider:
    source = "fixture"

    def __init__(self, data):
        if data["source"] != self.source:
            raise ValueError("fixture only")
        self.queried_at = instant(data["queriedAt"]).isoformat()
        self.rows = {}
        for row in data["legs"]:
            key = row["from"], row["to"], row["mode"]
            if key in self.rows:
                raise ValueError("duplicate fixture leg")
            self.rows[key] = dict(row)

    def query(self, start, end, mode, departure):
        row = self.rows.get((start, end, mode), {"reason": "missing_leg"})
        return {**row, "queriedAt": self.queried_at}


def lookup(provider, start, end, mode, departure, origin):
    result = {"from": start, "to": end, "mode": mode, "source": provider.source,
              "departure": departure.isoformat() if departure else None, "status": "unknown"}
    if departure is None:
        return dict(result, reason="unknown_departure")
    if origin == "denied":
        return dict(result, reason="location_denied")
    try:
        row = provider.query(start, end, mode, departure)
    except TimeoutError:
        return dict(result, reason="timeout")
    except PermissionError:
        return dict(result, reason="location_denied")
    if "reason" in row:
        return dict(result, reason=row["reason"], queriedAt=row.get("queriedAt"))
    return dict(result, status="known", minutes=natural(row["minutes"]),
                meters=natural(row["meters"]), feeFen=row["feeFen"],
                queriedAt=instant(row["queriedAt"]).isoformat())
