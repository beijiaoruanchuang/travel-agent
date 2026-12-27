"""Beijing AMap v5 public transport, scoped to a single comparison."""
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.client import HTTPException

from .amap import AmapWalking, _number, _point, _request, polylines
from .providers import natural

BEIJING = timezone(timedelta(hours=8))


def parse_trip(trip):
    cost = trip["cost"]
    seconds = _number(cost["duration"])
    distance = _number(trip["distance"])
    walking = _number(trip["walking_distance"])
    if not seconds or not distance or walking > distance:
        raise ValueError("invalid distance or time")
    price = str(cost.get("transit_fee"))
    fee = int(Decimal(price) * 100) if re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,2})?", price) else None
    lines = []
    paths = []
    for segment in trip["segments"]:
        if isinstance(segment.get("walking"), dict):
            paths.extend(polylines(segment["walking"].get("steps")))
        if segment.get("railway") or segment.get("taxi"):
            raise ValueError("unsupported segment")
        if not segment.get("bus"):
            if not segment.get("walking"):
                raise ValueError("unknown segment")
            continue
        choices = segment["bus"]["buslines"]
        if len(choices) != 1:
            raise ValueError("ambiguous service")
        line = choices[0]
        paths.extend(polylines([line]))
        names = [line["name"], line["departure_stop"]["name"], line["arrival_stop"]["name"]]
        if not all(isinstance(v, str) and v.strip() for v in names):
            raise ValueError("missing service or stop")
        lines.append(dict(line=names[0], board=names[1], alight=names[2]))
    if not lines:
        raise ValueError("no public transport")
    return dict(mode="transit", minutes=(seconds + 59) // 60, meters=distance, feeFen=fee,
                walkMeters=walking, transfers=len(lines) - 1, lines=lines,
                **({"polylines": paths} if paths else {}))


class BeijingModes:
    source = "amap-beijing-mixed-v5"

    def __init__(self, points, key, limit=26):
        self.walk = AmapWalking(points, key, geometry=True)
        self.points = {k: _point(p) for k, p in points.items()}
        self.key = key
        self.limit = natural(limit)
        self.cache = {}
        self.errors = set()
        self.next_request = 0
        self.retries = 0
        self.hits = 0

    def add_point(self, pid, point):
        self.points[pid] = self.walk.add_point(pid, point)

    def _load(self, a, b, at, transit):
        cache_key = (a, b, at if transit else None)
        if cache_key in self.cache:
            self.hits += 1
            return self.cache[cache_key]
        if len(self.cache) + self.retries >= self.limit:
            self.errors.add("query_limit")
            return []
        self.cache[cache_key] = rows = []
        time.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + 1.1
        if not transit:
            row = self.walk.query(a, b, "walk", at)
            if "reason" in row:
                self.errors.add(row["reason"])
            else:
                rows.append(dict(row, mode="walk", walkMeters=row["meters"], transfers=0, lines=[]))
            return rows
        local = at.astimezone(BEIJING)
        stamp = datetime.now(BEIJING).isoformat(timespec="minutes")
        try:
            data = _request(dict(origin=self.points[a], destination=self.points[b], key=self.key,
                                 city1="010", city2="010", date=local.strftime("%Y-%m-%d"),
                                 time=local.strftime("%H:%M"), show_fields="cost,polyline"), transit=True)
            if data["status"] != "1":
                self.errors.add("transit_provider_error")
                return rows
            trips = data["route"]["transits"]
            if not isinstance(trips, list):
                raise ValueError
            for trip in trips[:5]:
                try:
                    rows.append(dict(parse_trip(trip), queriedAt=stamp))
                except (AttributeError, TypeError, ValueError, KeyError, IndexError):
                    self.errors.add("unsupported_transit_result")
            if not trips:
                self.errors.add("no_transit")
        except (OSError, HTTPException):
            self.errors.add("transit_network_error")
        except (ValueError, KeyError, TypeError):
            self.errors.add("invalid_transit_response")
        return rows

    def choices(self, a, b, at, *, walking_only=False):
        if not self.key or not self.points.get(a) or not self.points.get(b):
            self.errors.add("missing_key_or_point")
            return []
        def load(transit, fallback=False):
            failures = {"transit_network_error"} if transit else {"timeout", "network_error"}
            previous = self.errors & failures
            self.errors.difference_update(failures)
            rows = self._load(a, b, at, transit)
            if (not fallback and not rows and self.errors & failures and self.retries < 2
                    and len(self.cache) + self.retries < self.limit):
                self.retries += 1
                self.cache.pop((a, b, at if transit else None), None)
                self.errors.difference_update(failures)
                rows = self._load(a, b, at, transit)
            self.errors.update(previous)
            return rows

        walk = load(False)
        return walk if walking_only else walk + load(True, bool(walk))
