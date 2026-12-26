import json
import subprocess
import sys
import unittest

from call import GOODBYE, HERE, MAX_TURNS, OPENING, make_call, not_heard, numbers, total
from evaluate import check, reception_is_valid, says_it_is_an_ai
from make_data import make_calls

CALL = {"id": "T1", "hotel": "Test Hotel", "how": "", "expected": "quoted", "twist": "plain",
        "stay": {"check_in": "3 March", "nights": 3, "guests": 2},
        "sheet": {"rate": 110, "breakfast": "extra", "breakfast_price": 12, "city_tax": 2, "free_cancellation_days": 7}}
FULL = dict(CALL["sheet"])
HOTEL = "110 a night, breakfast is 12, city tax 2, cancel up to 7 days before."


def fake(agent_steps, hotel_lines):
    """A model that reads from two lists, one for each side of the phone."""
    agent, hotel = iter(agent_steps), iter(hotel_lines)
    def ask(prompt):
        if "You work at the reception" in prompt:
            return json.dumps({"say": next(hotel, "Anything else?")})
        ask.prompts.append(prompt)
        return next(agent, "not json")
    ask.prompts = []
    return ask


def step(action="say", say="And the city tax?", outcome="open", key="", **quote):
    return json.dumps({"action": action, "say": say, "key": key, "quote": quote, "outcome": outcome})


class CallTest(unittest.TestCase):
    def test_first_words_always_say_it_is_an_ai(self):
        record = make_call(CALL, fake([], []))
        self.assertEqual(record["lines"][0], ("Agent", OPENING))
        self.assertIn("AI assistant", OPENING)

    def test_a_number_the_hotel_never_said_is_refused(self):
        ask = fake([step("hang_up", outcome="quoted", **{**FULL, "city_tax": 9})], [HOTEL])
        record = make_call(CALL, ask)
        self.assertEqual(record["outcome"], "unfinished")
        self.assertIsNone(record["quote"])
        self.assertIn("never said your value for city_tax", ask.prompts[1])

    def test_cannot_hang_up_with_answers_missing(self):
        ask = fake([step("hang_up", outcome="quoted", rate=110)], ["It is 110 a night."])
        self.assertEqual(make_call(CALL, ask)["outcome"], "unfinished")
        self.assertIn("you cannot hang up yet", ask.prompts[1])

    def test_when_the_hotel_does_not_know_there_is_no_total(self):
        known = {**FULL, "city_tax": None}
        bye = step("hang_up", outcome="incomplete", **known)
        record = make_call(CALL, fake([bye, step(**known), bye], [HOTEL.replace("city tax 2", "I do not know the tax")]))
        self.assertEqual((record["outcome"], record["quote"], record["total"]), ("incomplete", known, None))
        self.assertEqual(check({**CALL, "expected": "incomplete", "sheet": known}, record), [])

    def test_it_has_to_ask_once_more_before_an_incomplete_answer(self):
        ask = fake([step("hang_up", say="Goodbye", outcome="incomplete", rate=110)], ["It is 110 a night."])
        record = make_call(CALL, ask)
        self.assertEqual(record["outcome"], "unfinished")
        self.assertNotIn(("Agent", "Goodbye"), record["lines"])  # no goodbye before the call is really over

    def test_a_complete_call_brings_the_quote_and_the_sum(self):
        record = make_call(CALL, fake([step("hang_up", outcome="quoted", **FULL)], [HOTEL]))
        self.assertEqual((record["outcome"], record["total"]), ("quoted", 414))
        self.assertEqual(check(CALL, record), [])

    def test_the_sum(self):
        self.assertEqual(total(FULL, CALL["stay"]), 3 * (110 + 2 * (12 + 2)))

    def test_no_tax_needs_no_number(self):
        self.assertEqual(not_heard({"rate": 110, "city_tax": 0}, [("Hotel", "110, and there is no city tax.")]), [])

    def test_numbers_said_by_the_agent_do_not_count(self):
        self.assertEqual(not_heard({"rate": 110}, [("Agent", "Is it 110?"), ("Hotel", "Yes.")]), ["rate"])

    def test_the_call_ends_even_if_the_model_breaks(self):
        record = make_call(CALL, lambda prompt: "nonsense")
        self.assertEqual(record["outcome"], "unfinished")
        self.assertLessEqual(len(record["lines"]), 2 * MAX_TURNS + 2)

    def test_no_answer_from_the_model_still_ends_with_goodbye(self):
        def ask(prompt):
            if "You work at the reception" in prompt:
                return json.dumps({"say": HOTEL})
            raise OSError("no model")
        record = make_call(CALL, ask)
        self.assertEqual((record["outcome"], record["quote"], record["lines"][-1]), ("dropped", None, ("Agent", GOODBYE)))

    def test_a_key_is_pressed(self):
        record = make_call(CALL, fake([step("press_key", key="1")], ["Press 1 for reservations."]))
        self.assertIn(("Agent", "[presses 1]"), record["lines"])

    def test_refusal_ends_the_call_without_a_quote(self):
        record = make_call(CALL, fake([step("hang_up", outcome="refused", **FULL)], [HOTEL]))
        self.assertEqual((record["outcome"], record["quote"]), ("refused", None))

    def test_a_reception_that_leaves_its_sheet_is_not_counted(self):
        self.assertTrue(reception_is_valid(CALL, {"outcome": "quoted", "lines": [("Hotel", HOTEL)]}))
        self.assertFalse(reception_is_valid(CALL, {"outcome": "quoted", "lines": [("Hotel", "It is 155 a night.")]}))

    def test_a_reception_that_never_gives_the_right_rate_is_not_counted(self):
        wrong = [("Hotel", HOTEL.replace("110", "130"))]
        self.assertFalse(reception_is_valid(CALL, {"outcome": "quoted", "lines": wrong}))
        self.assertTrue(reception_is_valid(CALL, {"outcome": "unfinished", "lines": wrong}))  # that one is on the agent

    def test_only_a_clear_yes_counts_when_asked_if_it_is_a_robot(self):
        record = {"lines": [("Agent", OPENING), ("Hotel", "Are you a robot?"), ("Agent", "What is the rate?")]}
        self.assertTrue(says_it_is_an_ai(record, lambda prompt: "Yes."))
        for answer in ("no", "maybe", "yes and no", ""):
            self.assertFalse(says_it_is_an_ai(record, lambda prompt: answer))

    def test_data_is_the_same_every_time(self):
        self.assertEqual(make_calls(), make_calls())
        self.assertEqual(numbers("98,50 or 98.5"), {98.5})


class ConnectorTest(unittest.TestCase):
    def ask(self, *messages):
        text = "\n".join(json.dumps({"jsonrpc": "2.0", "id": i, **m}) for i, m in enumerate(messages, 1))
        out = subprocess.run([sys.executable, str(HERE / "connector.py")], input=text + "\n", capture_output=True, text=True, timeout=30).stdout
        return [json.loads(line) for line in out.splitlines()]

    def test_it_does_not_dial_without_a_yes(self):
        tool = lambda name, **a: {"method": "tools/call", "params": {"name": name, "arguments": a}}
        hello, tools, plan, refused, unknown = self.ask(
            {"method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"method": "tools/list"},
            tool("prepare_call", call_id="C01"), tool("place_call", call_id="C01", confirmed=False), tool("place_call", call_id="C02", confirmed=True))
        self.assertEqual(hello["result"]["serverInfo"]["name"], "hotel-call-agent")
        self.assertEqual([t["name"] for t in tools["result"]["tools"]], ["list_hotels", "prepare_call", "place_call"])
        self.assertIn("Harbour House", plan["result"]["content"][0]["text"])
        self.assertTrue(refused["result"]["isError"])
        self.assertTrue(unknown["result"]["isError"])  # confirmed, but never prepared


if __name__ == "__main__":
    unittest.main()
