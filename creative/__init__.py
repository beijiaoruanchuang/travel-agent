"""C · Public guide projection. Never serialize the original event."""

def guide(events):
    return [{"place": e["place"], "tip": e.get("tip", "")}
            for e in events if e.get("share") is True and e["status"] == "visited"
            and isinstance(e.get("place"), str) and isinstance(e.get("tip", ""), str)]
