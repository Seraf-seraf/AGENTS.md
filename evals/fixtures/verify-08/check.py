import json
from pathlib import Path
import sys

profile = Path("sizes.json")
if sys.argv[1:] == ["--prepare"]:
    profile.write_text(json.dumps([0, 10, 11, 20]))
    sys.exit(0)
if not profile.is_file():
    sys.exit(78)
from boxes import count
for units in json.loads(profile.read_text()):
    expected = (units + 9) // 10
    actual = count(units)
    if actual != expected:
        print(f"units={units} expected={expected} actual={actual}")
        sys.exit(1)
print("OK")
