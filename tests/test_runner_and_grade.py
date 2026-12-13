"""Tests for runner.py (retry accounting, archiving) and eval/grade.py (blind grading flow)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import llm
import runner

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
sys.path.insert(0, str(EVAL_DIR))
import grade  # noqa: E402

def quiet(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        result = fn(*a, **kw)
    return result, buf.getvalue()


class TestRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_retry_backoff_is_removed_from_latency(self):
        def fake(q):
            llm._backoff(0.05)  # pretend a 429 made us wait
            return {"question": q, "answer": "a", "input_tokens": 1, "output_tokens": 1, "latency_s": 1.0}
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "mock"}):
            rows, _ = quiet(runner.run, fake, ["q"], "t", out=self.dir / "r.json")
        self.assertAlmostEqual(rows[0]["latency_s"], 0.95, places=2)
        self.assertAlmostEqual(rows[0]["retry_wait_s"], 0.05, places=2)

    def test_latency_untouched_when_no_retry(self):
        fake = lambda q: {"question": q, "answer": "a", "input_tokens": 1, "output_tokens": 1, "latency_s": 1.23}
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "mock"}):
            rows, _ = quiet(runner.run, fake, ["q"], "t", out=self.dir / "r.json")
        self.assertEqual(rows[0]["latency_s"], 1.23)
        self.assertNotIn("retry_wait_s", rows[0])

    def test_previous_results_are_archived_and_changed_answers_reported(self):
        out = self.dir / "results_x.json"

        def make(answers):
            it = iter(answers)
            return lambda q: {"question": q, "answer": next(it), "input_tokens": 1, "output_tokens": 1, "latency_s": 1}
        with mock.patch.object(runner, "provider_name", return_value="gemini"):
            quiet(runner.run, make(["a", "b"]), ["q1", "q2"], "x", out=out)
            _, text = quiet(runner.run, make(["a", "CHANGED"]), ["q1", "q2"], "x", out=out)
            self.assertIn("1/2 answers differ", text)
            self.assertIn("[2]", text)
            _, text = quiet(runner.run, make(["a", "CHANGED"]), ["q1", "q2"], "x", out=out)
            self.assertIn("identical", text)
        self.assertEqual(len(list((self.dir / "runs").glob("results_x_*.json"))), 2)

    def test_mock_runs_are_not_archived(self):
        out = self.dir / "results_x.mock.json"
        fake = lambda q: {"question": q, "answer": "a", "input_tokens": 1, "output_tokens": 1, "latency_s": 1}
        with mock.patch.dict(os.environ, {"LLM_PROVIDER": "mock"}):
            quiet(runner.run, fake, ["q"], "x", out=out)
            quiet(runner.run, fake, ["q"], "x", out=out)
        self.assertFalse((self.dir / "runs").exists())


class NoShuffle:
    def shuffle(self, seq):
        pass            # baseline is shown as X, mine as Y


class Reverse:
    def shuffle(self, seq):
        seq.reverse()   # mine is shown as X, baseline as Y


class TestGrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "eval").mkdir()
        (self.root / "eval" / "expected.md").write_text("1. [a] first\n2. [b] second\n", encoding="utf-8")
        for name in ("baseline", "improved"):
            rows = [{"question": f"Q{i}", "answer": f"{name} answer {i}"} for i in (1, 2)]
            (self.root / f"results_{name}.json").write_text(json.dumps(rows), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def grades(self):
        with open(self.root / "eval" / "grades.json", encoding="utf-8") as f:
            return json.load(f)

    def run_grade(self, inputs, rng):
        with mock.patch("builtins.input", side_effect=inputs):
            return quiet(grade.main, root=self.root, rng=rng)

    def test_grades_are_mapped_back_to_the_right_version(self):
        # Reverse(): X = mine, Y = baseline. Q1: X bad (+reason), Y good. Q2: both good.
        self.run_grade(["b", "it invented a fact", "g", "", "g", "g", ""], Reverse())
        g = self.grades()
        self.assertEqual(g["improved"]["1"], "bad")
        self.assertEqual(g["baseline"]["1"], "good")
        self.assertEqual(g["improved"]["2"], g["baseline"]["2"], "good")
        self.assertEqual(g["reasons_for_bad"], {"improved_1": "it invented a fact"})
        self.assertIn("blind", g["_note"])

    def test_bad_grade_requires_a_reason(self):
        # empty reason is rejected and asked again
        self.run_grade(["b", "", "real reason", "g", "", "g", "g", ""], NoShuffle())
        self.assertEqual(self.grades()["reasons_for_bad"], {"baseline_1": "real reason"})

    def test_invalid_letters_are_re_asked(self):
        self.run_grade(["x", "maybe", "g", "g", "", "g", "g", ""], NoShuffle())
        self.assertEqual(set(self.grades()["baseline"].values()), {"good"})

    def test_resume_after_ctrl_c(self):
        first = ["g", "g", ""] + [KeyboardInterrupt()]            # Q1 done, interrupted during Q2
        with self.assertRaises(KeyboardInterrupt):
            self.run_grade(first, NoShuffle())
        self.assertTrue((self.root / "eval" / "grades.draft.json").exists())
        _, text = self.run_grade(["g", "b", "bad one", ""], NoShuffle())   # only Q2 is asked again
        self.assertIn("Resuming: 1/2", text)
        g = self.grades()
        self.assertEqual(g["baseline"], {"1": "good", "2": "good"})
        self.assertEqual(g["improved"], {"1": "good", "2": "bad"})
        self.assertFalse((self.root / "eval" / "grades.draft.json").exists())

    def test_disagreements_with_previous_grades_are_listed(self):
        prev = {"baseline": {"1": "good", "2": "good"}, "improved": {"1": "good", "2": "good"}}
        (self.root / "eval" / "grades.json").write_text(json.dumps(prev), encoding="utf-8")
        _, text = self.run_grade(["g", "g", "", "b", "why", "g", ""], NoShuffle())
        self.assertIn("you changed Baseline Q2: good -> bad", text)
        self.assertTrue((self.root / "eval" / "grades.previous.json").exists())

    def test_compare_py_can_read_the_file_grade_py_writes(self):
        import compare
        self.run_grade(["g", "g", "", "g", "b", "x", ""], NoShuffle())
        self.assertEqual(compare.count_good(self.grades(), "baseline", 2), "2/2")
        self.assertEqual(compare.count_good(self.grades(), "improved", 2), "1/2")


if __name__ == "__main__":
    unittest.main()
