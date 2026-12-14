def total(lines):
    return sum(row["price"] * row["qty"] for row in lines)
