"""Pure, deterministic ranking of scoped, pre-screened experience candidates."""
from datetime import datetime

from .identifiers import ids
from .providers import instant, natural


def applicable(h, context, at):
    if (h.get("owner") != context["owner"] or h.get("status") != "enabled"
            or h.get("confirmed") is not True or h.get("useScope") != context["use"]
            or h.get("companionScope") not in ("any", context["companions"])):
        return False
    if h.get("scope") != "global" and not (
            h.get("scope") == "this_trip" and h.get("tripId") == context["tripId"]):
        return False
    if h.get("validUntil") is not None:
        expiry = datetime.fromisoformat(h["validUntil"])
        if expiry.tzinfo is None or expiry <= at:
            return False
    return any(ids(h.get(key, [])) for key in ("evidenceIds", "basisClaimIds", "feedbackIds"))


def confirmed_features(context, hypotheses, bindings):
    """Resolve the latest scoped bindings without reading free-form statements."""
    for key in ("owner", "tripId", "use", "companions"):
        if not isinstance(context[key], str) or not context[key].strip():
            raise ValueError("missing context")
    at = instant(context["at"])
    active = set()
    seen = set()
    for h in hypotheses:
        if h.get("owner") != context["owner"]:
            continue
        key = h["hypothesisId"]
        if key in seen:
            raise ValueError("ambiguous hypothesis snapshot")
        seen.add(key)
        if applicable(h, context, at):
            active.add((key, natural(h["revision"])))
    features = {}
    for b in bindings:
        if b["owner"] == context["owner"] and (b["hypothesisId"], natural(b["revision"])) in active:
            features[b["feature"]] = {k: b[k] for k in ("feature", "label", "hypothesisId", "revision")}

    return features


def recommend(context, candidates, hypotheses, bindings):
    """Return a single suggestion. No writeback or inference from past visits."""
    features = confirmed_features(context, hypotheses, bindings)
    goals, wishes = ids(context["goals"]), ids(context["wishIds"])
    required = ids(context.get("requiredIntentIds", []))
    seen = set()
    ranked, excluded = [], []
    for c in candidates:
        key = c["candidateId"]
        if key in seen or not isinstance(key, str) or not key.strip():
            raise ValueError("invalid candidate ID")
        seen.add(key)
        if c["constraints"] not in ("pass", "fail", "unknown"):
            raise ValueError("unexpected constraint status")
        if c["constraints"] == "fail":
            excluded.append({"candidateId": key, "reason": "hard_constraint"})
            continue
        sourced = bool(ids(c["sourceIds"]))
        supported = ids(c["intentIds"]) if sourced else set()
        if not required <= supported:
            excluded.append({"candidateId": key, "reason": "required_intent",
                             "intentIds": sorted(required - supported)})
            continue
        tags = ids(c["features"]) if sourced else set()
        matches = sorted(tags & goals)
        wanted = sorted(supported & wishes)
        reasons = [dict(features[t]) for t in sorted(tags & features.keys())]
        detour = c["detour"]
        if detour is not None:
            natural(detour)
        unknowns = []
        if not sourced:
            unknowns.append("source")
        if c["constraints"] == "unknown":
            unknowns.append("constraints")
        if detour is None:
            unknowns.append("detour")
        score = (bool(unknowns), -len(matches), -len(wanted), -len(reasons),
                 detour is None, detour or 0, len(unknowns), key)
        ranked.append((score, {"candidateId": key, "place": c["place"],
                               "sourceIds": list(c["sourceIds"]), "goals": matches,
                               "intentIds": sorted(supported), "wishIds": wanted,
                               "preferences": reasons,
                               "detour": detour, "unknowns": unknowns}))
    ranked.sort(key=lambda pair: pair[0])
    return {"suggestion": ranked[0][1] if ranked else None, "excluded": excluded}


def compare(data):
    """Replay independent memory snapshots, without invoking B's write commands."""
    context = data["context"]

    def rank(ctx, hypotheses):
        return recommend(ctx, data["candidates"], hypotheses, data["bindings"])["suggestion"]

    memory = data["hypotheses"]
    return {"source": data["source"], "before": rank(context, []),
            "corrected": rank(context, memory),
            "undo": rank(context, [dict(h, status="disabled") for h in memory]),
            "otherCompanions": rank(dict(context, companions="parents"), memory)}


if __name__ == "__main__":
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "test-fixtures/route-memory.json"
    print(json.dumps(compare(json.loads(path.read_text(encoding="utf-8"))), indent=2))
