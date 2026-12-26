"""Puts the recorded calls into one web page, demo.html. It opens in any browser, with no server and no internet."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
label = sys.argv[1] if len(sys.argv) > 1 else "latest"
keep = ["id", "hotel", "twist", "stay", "outcome", "quote", "total", "lines"]
calls = [{k: record[k] for k in keep} for record in json.loads((HERE / "results" / f"{label}.json").read_text()) if record["valid"]]
data = json.dumps(calls).replace("<", "\\u003c")  # a sentence from a call can never close the script tag
(HERE / "demo.html").write_text((HERE / "template.html").read_text().replace("__DATA__", data))
print("demo.html written with", len(calls), "calls")
