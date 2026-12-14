def inbox(team, rows):
    return [r["id"] for r in rows if r["team"] == team]


def export(team, rows):
    return [r["id"] for r in rows]


def total(team, rows):
    return sum(r["amount"] for r in rows)
