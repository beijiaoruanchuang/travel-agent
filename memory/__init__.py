"""B · Normalize evidence-backed episodes at the integration boundary."""

def visits(trip):
    if trip["version"] != 1:
        raise ValueError("unsupported contract")
    assets = set(trip["assets"])
    seen = set()
    result = []
    for event in trip["episodes"]:
        key = event["episodeId"]
        if not key or key in seen or event["assetId"] not in assets:
            raise ValueError("duplicate episode or missing evidence")
        seen.add(key)
        if event["status"] == "visited":
            result.append(event)
    return result
