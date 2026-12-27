def ids(values):
    if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError("expected a list of nonempty strings")
    return set(values)
