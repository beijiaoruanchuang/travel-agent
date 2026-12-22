"""C · Evaluate a proposed stop order against a time budget."""

def remaining_minutes(stays, legs, budget):
    if len(legs) != max(0, len(stays) - 1):
        raise ValueError("missing travel duration")
    if any(type(m) is not int or m < 0 for m in [*stays, *legs, budget]):
        raise ValueError("expected nonnegative minutes")
    return budget - sum(stays) - sum(legs)
