"""Read-only C adapter for scoped memory snapshots. No raw notes go to maps."""
from .mixed import compare_modes
from .multistop import optimize
from .providers import instant
from .recommend import confirmed_features

TRANSPORT = {"less_walk", "few_transfers", "fast"}


def _resolve(plan, context, hypotheses, bindings):
    if (plan["tripId"] != context["tripId"] or plan.get("owner") != context["owner"]):
        raise ValueError("route context mismatch")
    # Ignore preferences that will expire before this departure.
    at = max(instant(context["at"]), instant(plan["departure"]))
    features = confirmed_features(dict(context, at=at.isoformat()), hypotheses, bindings)
    return {tag: {k: row[k] for k in ("feature", "hypothesisId", "revision")}
            for tag, row in features.items()}


def transport(plan, provider, context, hypotheses, bindings, *, prefer=None,
              max_walk=None, max_transfers=None):
    """Current instruction wins. Conflicting memory alone cannot set a priority."""
    features = _resolve(plan, context, hypotheses, bindings)
    priorities = TRANSPORT.intersection(features)
    if prefer is not None:
        selection = "explicit"
    elif len(priorities) == 1:
        prefer = next(iter(priorities))
        selection = "memory"
    else:
        prefer = "fast"
        selection = "conflict_default" if priorities else "default"
    result = compare_modes(plan, provider, prefer=prefer, max_walk=max_walk,
                           max_transfers=max_transfers)
    result["decision"] = dict(source=selection, preference=prefer,
                              basis=features[prefer] if selection == "memory" else None)
    return result


def walk(plan, provider, context, hypotheses, bindings):
    """When stops must be omitted, prefer keeping sourced experiences."""
    features = _resolve(plan, context, hypotheses, bindings)
    interests = features.keys() - TRANSPORT
    result = optimize(plan, provider, interests=interests)
    for option in (result["suggestion"], result["alternative"]):
        if option is not None:
            used = {tag for tags in option.get("matches", {}).values() for tag in tags}
            option["basis"] = [features[tag] for tag in sorted(used)]
    return result
