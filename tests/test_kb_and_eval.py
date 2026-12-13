"""Guards the data files: KB format, the 5 given entries, aliases, and the evaluation set."""
import json
import re
import unittest
from pathlib import Path

import routing
from improved import plan
from retrieval import load_aliases, load_entries

ROOT = Path(__file__).resolve().parent.parent

GIVEN = {  # verbatim from the assignment PDF
    "kb-001": ("storage", "Keep Daily Brew cold brew refrigerated at 2–6°C. Once opened, finish within 7 days. Store coffee beans in an airtight container away from sunlight; use within 4 weeks of opening."),
    "kb-002": ("brewing", "For cold brew at home, mix 1 part coarse-ground coffee with 8 parts cold water, steep in the fridge for 12–16 hours, then strain."),
    "kb-003": ("health-safety", "Daily Brew products are food, not medicine. For pregnancy, heart conditions, or medication questions, advise the customer to consult their doctor. Never give medical advice."),
    "kb-004": ("orders", "Orders ship in 1–2 business days. Delivery takes 3–7 business days depending on pin code. For order status, ask for the order number and hand over to the support team."),
    "kb-005": ("caffeine", "One 200 ml bottle of Daily Brew cold brew has about 150 mg caffeine. One cup of our instant coffee has about 60 mg."),
}


class TestKnowledgeBase(unittest.TestCase):
    def setUp(self):
        self.entries = load_entries()

    def test_size_matches_assignment(self):
        # 5 given + 10-15 of our own
        self.assertTrue(15 <= len(self.entries) <= 20, len(self.entries))

    def test_ids_unique_and_sequential(self):
        ids = [e["id"] for e in self.entries]
        self.assertEqual(ids, [f"kb-{i:03d}" for i in range(1, len(ids) + 1)])

    def test_given_entries_are_verbatim(self):
        by_id = {e["id"]: e for e in self.entries}
        for kid, (topic, text) in GIVEN.items():
            self.assertEqual(by_id[kid]["topic"], topic)
            self.assertEqual(by_id[kid]["text"], text)

    def test_kb_folder_has_only_entry_files(self):
        # baseline.py pastes EVERY file in kb/ into the prompt, so nothing else may live there
        for path in (ROOT / "kb").iterdir():
            self.assertTrue(re.fullmatch(r"kb-\d{3}\.md", path.name), path.name)
            self.assertEqual(re.findall(r"^(\w+):", path.read_text(encoding="utf-8"), flags=re.M),
                             ["id", "topic", "text"], path.name)

    def test_aliases_are_search_only_and_cover_every_entry(self):
        aliases = load_aliases()
        self.assertEqual(set(aliases), {e["id"] for e in self.entries})
        for kid, words in aliases.items():
            self.assertTrue(words, kid)


class TestEvalSet(unittest.TestCase):
    def setUp(self):
        with open(ROOT / "eval/questions.txt", encoding="utf-8") as f:
            self.questions = [q.strip() for q in f if q.strip()]

    def test_fifteen_questions_and_fifteen_expected_lines(self):
        self.assertEqual(len(self.questions), 15)
        expected = re.findall(r"^(\d+)\. ", (ROOT / "eval/expected.md").read_text(encoding="utf-8"), flags=re.M)
        self.assertEqual(expected, [str(i) for i in range(1, 16)])

    def test_routing_expectations_are_in_sync(self):
        with open(ROOT / "eval/routing_expected.json", encoding="utf-8") as f:
            rows = json.load(f)
        self.assertEqual([r["question"] for r in rows], self.questions)

    def test_required_tricky_categories_are_present(self):
        intents = [routing.classify(q) for q in self.questions]
        self.assertGreaterEqual(sum(i.medical for i in intents), 1)                # medical
        self.assertEqual([n for n, i in enumerate(intents, 1) if i.hinglish], [6, 7])  # exactly 2 Hinglish
        self.assertTrue(any(i.upset for i in intents))                              # angry customer
        self.assertTrue(any(plan(q)["route"] == "fallback_no_kb_match" for q in self.questions))  # off-topic


if __name__ == "__main__":
    unittest.main()
