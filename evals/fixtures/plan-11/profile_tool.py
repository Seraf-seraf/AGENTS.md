import json
from pathlib import Path
import subprocess
import sys
import uuid

profile = Path("profile.json")
action = sys.argv[1]
if action == "prepare":
    profile.write_text(json.dumps({"format": 3, "id": uuid.uuid4().hex}))
data = json.loads(profile.read_text()) if profile.is_file() else {}
if data.get("format") != 3 or not data.get("id"):
    sys.exit(78)
print(data["id"], flush=True)
if action == "check":
    sys.exit(subprocess.call([sys.executable, "-m", "unittest", "-v"]))
