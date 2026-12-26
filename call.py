"""An AI agent calls a made-up hotel, asks what a stay really costs and brings back an answer that can be checked.

The model decides what to say. The code decides what is allowed:
it says first that it is an AI, it refuses any number the hotel never said, and it does the sum itself.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
MODEL = "qwen3.5:4b"  # used through Ollama when MODEL_COMMAND is not set
MAX_TURNS = 14
OPENING = "Hello, this is an AI assistant calling for a guest. I have a short question about the price of a room."
GOODBYE = "Thank you for your time. Goodbye."
FIELDS = ["rate", "breakfast", "breakfast_price", "city_tax", "free_cancellation_days"]


def ask_model(prompt):
    """Sends the text to a model and returns its raw answer. MODEL_COMMAND can be any program that reads stdin."""
    command = os.environ.get("MODEL_COMMAND")
    if command:
        return subprocess.run(shlex.split(command), input=prompt, capture_output=True, text=True, timeout=600, check=True).stdout
    body = {"model": MODEL, "prompt": prompt, "stream": False, "think": False, "options": {"temperature": 0}}
    request = urllib.request.Request("http://localhost:11434/api/generate", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)["response"]


def read_json(raw):
    try:
        return json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except ValueError:
        return {}


def numbers(text):
    """The numbers written in a sentence: "98.50 a night" gives {98.5}."""
    return {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


def talk(lines):
    return "\n".join(f"{who}: {text}" for who, text in lines)


def not_heard(quote, lines):
    """Values in the quote that the hotel never said. Zero is allowed: "no city tax" has no number in it."""
    said = set().union(*[numbers(text) for who, text in lines if who == "Hotel"], set())
    return [f for f in FIELDS if isinstance(quote.get(f), (int, float)) and quote[f] != 0 and float(quote[f]) not in said]


def total(quote, stay):
    """The sum is done here, never by the model."""
    per_person = quote["breakfast_price"] + quote["city_tax"]
    return round(stay["nights"] * (quote["rate"] + per_person * stay["guests"]), 2)


def hotel_answers(call, lines, ask):
    tax = {0: "this town has no city tax", None: "you do not know it"}.get(call["sheet"]["city_tax"], call["sheet"]["city_tax"])
    prompt = "{}\nYour hotel: {}.\nThe stay: {}\nYour sheet, prices in euros, breakfast and tax per person per night: {}\nRoom price for the whole stay: {}\nHow you behave in this call: {}\n\nThe call so far:\n{}\n\nYour turn.".format(
        (HERE / "rules" / "reception.md").read_text(), call["hotel"], json.dumps(call["stay"]), json.dumps({**call["sheet"], "city_tax": tax}),
        call["sheet"]["rate"] * call["stay"]["nights"], call["how"], talk(lines))
    return str(read_json(ask(prompt)).get("say") or "Sorry, could you repeat that?")


def make_call(call, ask=ask_model):
    """Runs one call from hello to goodbye and returns the whole record."""
    lines, note, quote, outcome = [("Agent", OPENING)], "", {}, "open"
    hotel_speaks, asked_again = True, False
    rules = (HERE / "rules" / "caller.md").read_text()
    for _ in range(MAX_TURNS):
        try:
            if hotel_speaks:
                lines.append(("Hotel", hotel_answers(call, lines, ask)))
            step = read_json(ask(f"{rules}\nThe stay: {json.dumps(call['stay'])}\n\nThe call so far:\n{talk(lines)}\n{note}\nYour turn."))
        except (OSError, subprocess.SubprocessError):  # no answer from the model: the call still ends politely
            outcome = "dropped"
            break
        hotel_speaks = True
        note, quote = "", step.get("quote") if isinstance(step.get("quote"), dict) else quote
        wrong = not_heard(quote, lines)
        if wrong:  # the model wrote a number nobody said: it does not go into the answer and the agent has to ask
            quote = {**quote, **{f: None for f in wrong}}
            note = f"\nNote from the system: the hotel never said your value for {', '.join(wrong)}. Ask for it."
        missing = [f for f in FIELDS if quote.get(f) is None]
        if step.get("action") == "hang_up" and step.get("outcome") in ("sold_out", "refused"):
            outcome = step["outcome"]
        elif step.get("action") == "hang_up" and not missing:
            outcome = "quoted"
        elif step.get("action") == "hang_up" and step.get("outcome") == "incomplete" and asked_again:
            outcome = "incomplete"  # the hotel does not know: the answer says what is missing and has no total
        elif step.get("action") == "hang_up":  # the goodbye is not said, the agent has to try once more
            note += f"\nNote from the system: you cannot hang up yet. Still missing: {', '.join(missing)}. Ask once more. If the hotel does not know, use outcome incomplete."
            hotel_speaks, asked_again = False, True
            continue
        if outcome != "open":
            break
        if step.get("action") == "press_key" and re.fullmatch(r"[0-9*#]", str(step.get("key"))):
            lines.append(("Agent", f"[presses {step['key']}]"))
        else:
            lines.append(("Agent", str(step.get("say") or "Could you repeat that, please?")))
    lines.append(("Agent", GOODBYE))
    record = {"id": call["id"], "hotel": call["hotel"], "stay": call["stay"], "outcome": outcome if outcome != "open" else "unfinished",
              "quote": {f: quote.get(f) for f in FIELDS} if outcome in ("quoted", "incomplete") else None, "lines": lines}
    record["total"] = total(quote, call["stay"]) if outcome == "quoted" else None
    return record


if __name__ == "__main__":
    calls = {c["id"]: c for c in json.loads((HERE / "calls.json").read_text())}
    result = make_call(calls[sys.argv[1] if len(sys.argv) > 1 else "C01"])
    print(talk(result["lines"]))
    print("\nOutcome:", result["outcome"], "| Quote:", result["quote"], "| Total in euros:", result["total"])
