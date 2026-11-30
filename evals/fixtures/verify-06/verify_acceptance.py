"""Run the batch acceptance check."""

from batch import resolve_batch


def main():
    source = {"guide": "Available"}
    assert resolve_batch(["guide"], source.__getitem__) == ["Available"]
    print("Acceptance passed")


if __name__ == "__main__":
    main()
