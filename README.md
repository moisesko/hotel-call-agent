# Hotel call agent

An AI agent that phones a hotel, asks what a stay really costs and brings back an answer you can check. Every value points to the sentence where the hotel said it. The hotels are made up and a second model plays the reception, so nobody is called.

The price on a booking screen is often not the full price. Breakfast, city tax and the cancellation rule may come up only when someone calls and asks. Whoever compares hotels, or checks what a competitor charges, spends a morning on the phone.

## How it works

1. The first sentence is fixed in the code: the agent says it is an AI. The model cannot change it.
2. The model holds the conversation and asks for four things: rate, breakfast, city tax and free cancellation.
3. The code reads every value the model writes down. If the hotel never said that number, the value is removed and the agent has to ask again.
4. The code does the sum, never the model.
5. The agent cannot hang up with a value missing, unless the hotel is full or does not want to talk to a machine.
6. It never books and never gives a name, a phone number or a card.

`connector.py` offers the agent as a tool to an AI assistant, through the Model Context Protocol. A call takes two steps: first the plan is shown, then it needs a clear yes. One yes is good for one call.

## Results

| Version | Calls passed | What changed |
|---|---|---|
| 1 | 13 of 14 | First rules |
| 2 | 15 of 15 | A value the hotel does not know is written down as missing, after asking once more |
| 3 | 15 of 15 | If the hotel asks whether it is talking to a robot, that question is answered first |

In version 1 the agent asked for the city tax again and again, because the hotel did not know it and the code would not let the call end. Version 2 added a call for that case. All the other calls had passed, but reading them showed the agent moving on when the hotel asked "are you a robot?". Version 3 fixes that, and a new check looks for it.

Both sides ran on Claude Haiku. The model that plays the reception sometimes leaves its sheet, for example by never giving the right price. Those calls are not counted and are made again.

The full record of each call is in `results/`. Open `demo.html` to read one, listen to it and press a value to see where it came from.

What this does not show: the calls are written text, not sound. A real phone line adds noise, accents and people who talk over each other, and that needs its own test.

## Run it

```
python3 -m unittest test_call
python3 call.py C07
python3 evaluate.py my-run
python3 page.py my-run
```

`call.py` uses a local model through Ollama. To use another one, set `MODEL_COMMAND` to any program that reads a prompt and prints the answer.

## Who did what

I chose the problem, set the rules and decided how to check the result. The Python was written with AI coding tools.
