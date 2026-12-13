import unittest

from retrieval import BM25, Retriever, stem, tokenize


class TestTokenizer(unittest.TestCase):
    def test_stem_is_consistent_between_forms(self):
        for a, b in [("bottles", "bottle"), ("opened", "opening"), ("arrived", "arrive"), ("days", "day"),
                     ("leaking", "leaks"), ("stored", "store")]:
            self.assertEqual(stem(a), stem(b), (a, b))

    def test_stopwords_and_rupee_sign(self):
        self.assertEqual(tokenize("How do I make it?"), ["make"])
        self.assertIn("rs", tokenize("₹540"))
        self.assertIn("540", tokenize("₹540"))

    def test_during_is_not_mangled(self):
        self.assertNotIn("dur", tokenize("during pregnancy"))

    def test_devanagari_survives(self):
        self.assertTrue(tokenize("कितने दिन चलेगा"))


class TestBM25(unittest.TestCase):
    def test_rarer_term_outweighs_common_term(self):
        docs = [["coffee", "cold"], ["coffee", "hot"], ["coffee", "pregnancy"]]
        scores = BM25(docs).scores(["coffee", "pregnancy"])
        self.assertEqual(scores.index(max(scores)), 2)

    def test_repeated_query_word_counts_once(self):
        bm = BM25([["a", "b"], ["c"]])
        self.assertEqual(bm.scores(["a", "a", "a"]), bm.scores(["a"]))

    def test_unknown_terms_score_zero(self):
        self.assertEqual(BM25([["a"], ["b"]]).scores(["zzz"]), [0.0, 0.0])


class TestRetriever(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = Retriever()

    def top(self, q):
        return [e["id"] for e, _ in self.r.search(q)]

    def test_top_hit_for_core_questions(self):
        cases = {
            "How do I make cold brew at home?": "kb-002",
            "How long does the cold brew last after opening?": "kb-001",
            "Cold brew kitne din chalega?": "kb-001",          # Hinglish, via aliases
            "Do you deliver to Dubai?": "kb-020",
            "Which products do you sell and what are the prices?": "kb-012",
            "Do you have any discount code or offer right now?": "kb-015",
        }
        for q, expected in cases.items():
            with self.subTest(q=q):
                self.assertEqual(self.top(q)[0], expected)

    def test_gibberish_and_off_topic_return_nothing(self):
        for q in ["asdf qwerty", "Who won the IPL?", "what is the capital of France"]:
            self.assertEqual(self.top(q), [], q)

    def test_never_returns_more_than_top_k(self):
        self.assertLessEqual(len(self.top("cold brew coffee bottle drink")), 3)

    def test_unknown_alias_id_is_rejected(self):
        with self.assertRaises(ValueError):
            Retriever(aliases={"kb-999": ["x"]})


if __name__ == "__main__":
    unittest.main()
