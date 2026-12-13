"""Offline check: does the router / retriever do what we expect? No LLM and no API key needed.

    python eval/check_routing.py

Two sets:
  - main set (eval/routing_expected.json): the 15 questions we tuned on
  - holdout   (eval/holdout.json): written BEFORE the aliases were tuned; a fairer read on generalisation
Exit code is 1 if the MAIN set has any failure (holdout failures are reported, not fatal).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from improved import plan  # noqa: E402


def check(rows):
    fails = 0
    for r in rows:
        p = plan(r["question"])
        route_ok = p["route"] == r["route"]
        missing = [i for i in r["must_retrieve"] if i not in p["ids"]]
        ok = route_ok and not missing
        fails += not ok
        tag = "PASS" if ok else "FAIL"
        extra = ""
        if not route_ok:
            extra += f"  route={p['route']} (expected {r['route']})"
        if missing:
            extra += f"  missing={missing}"
        print(f"  {tag}  {r['question'][:70]:<70} -> {p['route']:<20} {p['ids']}{extra}")
    return fails


def main():
    questions = [q.strip() for q in open(ROOT / "eval" / "questions.txt", encoding="utf-8") if q.strip()]
    main_rows = json.load(open(ROOT / "eval" / "routing_expected.json", encoding="utf-8"))
    assert [r["question"] for r in main_rows] == questions, "routing_expected.json is out of sync with questions.txt"
    hold_rows = json.load(open(ROOT / "eval" / "holdout.json", encoding="utf-8"))

    print(f"MAIN SET ({len(main_rows)} questions)")
    f1 = check(main_rows)
    print(f"\nHOLDOUT ({len(hold_rows)} questions, written before tuning)")
    f2 = check(hold_rows)
    print(f"\nmain: {len(main_rows) - f1}/{len(main_rows)} pass | holdout: {len(hold_rows) - f2}/{len(hold_rows)} pass")
    return 1 if f1 else 0


if __name__ == "__main__":
    sys.exit(main())
