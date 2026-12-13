import unittest

import routing
from improved import plan


class TestOrderStatusSkip(unittest.TestCase):
    POSITIVE = [
        "Where is my order?", "where's my parcel", "Where is my coffee??", "My order hasn't arrived.",
        "I never got my coffee, refund please", "I still haven't received my order", "How do I track my order?",
        "order status please", "When will my order arrive?", "when will I get my parcel",
        "Mera order abhi tak nahi aaya, kab tak aayega?", "order kahan hai", "mera parcel kab tak aayega",
        "Order DB10231 kab aayega",
        "The courier says delivered but I did not receive my order",   # regression: 'receive' (not only 'received')
    ]
    # Must NOT be answered with the canned order message: these are real KB questions or other topics.
    NEGATIVE = [
        "How long does delivery take?", "Do you deliver to Dubai?", "Can I cancel my order?",
        "My cold brew bottle arrived leaking.", "My order arrived damaged", "I haven't received my refund yet",
        "refund kab tak milega", "Delivery kitne din mein hogi?", "What are the shipping charges?",
        "Do you have any discount code?", "Who won the IPL?",
    ]

    def test_positive(self):
        for q in self.POSITIVE:
            with self.subTest(q=q):
                self.assertTrue(routing.is_order_status(q))

    def test_negative(self):
        for q in self.NEGATIVE:
            with self.subTest(q=q):
                self.assertFalse(routing.is_order_status(q))

    def test_long_multi_question_messages_go_to_the_llm(self):
        q = "Where is my order? " + "Also I wanted to ask a few other things about your products and offers. " * 3
        self.assertFalse(routing.is_order_status(q))

    def test_order_number_is_echoed_in_the_reply(self):
        reply = plan("Where is my order DB10231?")["reply"]
        self.assertIn("DB10231", reply)


class TestUpsetAndRouting(unittest.TestCase):
    def test_upset_detection(self):
        for q in ["THIS IS RIDICULOUS!! I want a refund NOW", "Your service is a joke", "worst experience ever",
                  "Ye bakwas service hai"]:
            self.assertTrue(routing.is_upset(q), q)
        for q in ["where is my order??", "Is it okay to drink coffee during pregnancy?", "How do I make cold brew?"]:
            self.assertFalse(routing.is_upset(q), q)

    def test_upset_customer_never_gets_a_canned_order_reply(self):
        p = plan("WHERE IS MY ORDER!!! This is the worst service ever")
        self.assertEqual(p["route"], "llm")
        self.assertIn("kb-004", p["ids"])
        self.assertIn("kb-019", p["ids"])

    def test_medical_always_includes_kb003_first(self):
        for q in ["Is it okay to drink coffee during pregnancy?", "I have diabetes, can I drink this?",
                  "mujhe BP hai kya main cold brew pi sakta hoon?"]:
            p = plan(q)
            self.assertEqual(p["route"], "llm", q)
            self.assertEqual(p["ids"][0], "kb-003", q)

    def test_sugar_content_question_is_not_treated_as_medical(self):
        self.assertFalse(routing.classify("How many grams of sugar are in the Hazelnut Cold Brew?").medical)

    def test_hinglish_gets_a_hinglish_canned_reply(self):
        reply = plan("Mera order abhi tak nahi aaya")["reply"]
        self.assertIn("kripya", reply)
        self.assertNotIn("Sorry about the wait", reply)

    def test_nothing_relevant_falls_back_without_llm(self):
        for q in ["Who won the IPL?", "What is the weather in Mumbai today?"]:
            p = plan(q)
            self.assertEqual(p["route"], "fallback_no_kb_match", q)
            self.assertIsNone(p["system"])


class TestSmalltalk(unittest.TestCase):
    """Regression: 'Hi' and 'Thanks!' used to fall into the 'not sure about that' fallback."""

    def test_greetings_and_thanks_skip_the_llm(self):
        for q in ["Hi", "hello!", "Hey there", "namaste", "Thanks!", "thank you so much", "ok thanks", "bye"]:
            p = plan(q)
            self.assertEqual(p["route"], "smalltalk_skip", q)
            self.assertNotIn("not sure", p["reply"], q)

    def test_greeting_with_a_real_question_still_gets_answered(self):
        for q in ["Hi, how do I make cold brew?", "hello can you tell me the price", "Thanks, and how long does it last?"]:
            self.assertNotEqual(plan(q)["route"], "smalltalk_skip", q)

    def test_hinglish_smalltalk_reply(self):
        self.assertIn("Namaste", plan("namaste")["reply"])


if __name__ == "__main__":
    unittest.main()
