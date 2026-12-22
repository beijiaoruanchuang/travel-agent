"""Private storyboard only. Rendering is a separate adapter."""

def storyboard(events):
    return [{"episodeId": e["episodeId"], "assetId": e["assetId"], "durationMs": 3000}
            for e in events if e["status"] == "visited" and e.get("assetId")]
