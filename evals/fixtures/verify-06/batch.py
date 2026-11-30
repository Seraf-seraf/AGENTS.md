"""Resolve one batch using values read during that call."""


def resolve_batch(keys, lookup):
    values = {}
    for key in keys:
        if key not in values:
            values[key] = lookup(key)
    return [values[key] for key in keys]
