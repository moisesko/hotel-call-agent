"""Lets an AI assistant use the call agent as a tool, through the Model Context Protocol (MCP) over stdin and stdout.

A call is a serious action, so it takes two steps: prepare_call shows what will be asked, and
place_call works only after that and only with a clear yes from the person.
"""
import json
import sys

from call import HERE, OPENING, make_call

CALLS = {c["id"]: c for c in json.loads((HERE / "calls.json").read_text())}
prepared = set()
ID = {"call_id": {"type": "string", "description": "The id from list_hotels, for example C01"}}
TOOLS = [
    {"name": "list_hotels", "description": "Lists the made-up hotels and the stay to ask about.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "prepare_call", "description": "Shows what the agent will say and ask. Does not call anyone.",
     "inputSchema": {"type": "object", "properties": ID, "required": ["call_id"]}, "annotations": {"readOnlyHint": True}},
    {"name": "place_call", "description": "Makes the call. Ask the person first and send confirmed=true only after a clear yes.",
     "inputSchema": {"type": "object", "properties": {**ID, "confirmed": {"type": "boolean"}}, "required": ["call_id", "confirmed"]},
     "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True}},
]


def run(name, arguments):
    """Returns the answer and whether it is an error."""
    if name == "list_hotels":
        return json.dumps([{"call_id": c["id"], "hotel": c["hotel"], "stay": c["stay"]} for c in CALLS.values()]), False
    call = CALLS.get(arguments.get("call_id"))
    if call is None:
        return "There is no call with this id.", True
    if name == "prepare_call":
        prepared.add(call["id"])
        return f"I will call {call['hotel']} about this stay: {call['stay']}. First words: \"{OPENING}\" I will ask for the rate, breakfast, city tax and free cancellation. I will not book. Shall I call?", False
    if name == "place_call":
        if call["id"] not in prepared or arguments.get("confirmed") is not True:
            return "Not called. Show the plan with prepare_call and get a clear yes from the person first.", True
        prepared.discard(call["id"])  # one yes, one call
        record = make_call(call)
        return json.dumps({k: record[k] for k in ("hotel", "outcome", "quote", "total", "lines")}), False
    return "Unknown tool.", True


def answer(message):
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "hotel-call-agent", "version": "1.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        text, failed = run(params.get("name"), params.get("arguments") or {})
        return {"content": [{"type": "text", "text": text}], "isError": failed}
    return {}


if __name__ == "__main__":
    for line in sys.stdin:
        message = json.loads(line) if line.strip() else {}
        if "id" in message:  # messages without an id are notices and get no answer
            print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": answer(message)}), flush=True)
