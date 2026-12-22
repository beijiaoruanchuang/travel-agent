"""C · Public guide projection. Never serialize the original event."""

def guide(events):
    return [{"place": e["place"], "tip": e.get("tip", "")}
            for e in events if e["share"] is True and e["status"] == "visited"]
