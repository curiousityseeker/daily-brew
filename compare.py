"""Baseline vs improved: prints the markdown results table for the README.

    python compare.py            # reads results_baseline.json + results_improved.json (real runs)
    python compare.py --mock     # reads the *.mock.json files (plumbing check only, NOT real numbers)

Cost formula (prices live in pricing.json):
    cost per question (Rs) = (avg_input_tokens x price_in_per_M + avg_output_tokens x price_out_per_M) / 1,000,000 x USD_INR
    cost per 1,000 questions = that x 1,000

"Good answers" come from eval/grades.json, which YOU fill in by hand (see eval/grades.example.json).
Averages include questions answered without the LLM (0 tokens): that is the real average cost per customer question.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(name, mock):
    path = ROOT / f"results_{name}{'.mock' if mock else ''}.json"
    if not path.exists():
        sys.exit(f"missing {path.name}. Run `python {name}.py` first.")
    return json.load(open(path, encoding="utf-8"))


def load_grades():
    path = ROOT / "eval" / "grades.json"
    return json.load(open(path, encoding="utf-8")) if path.exists() else {}


def count_good(grades, name, n):
    g = grades.get(name)
    if not g:
        return "grade by hand"
    done = [v for v in g.values() if v in ("good", "bad", True, False)]
    good = sum(1 for v in done if v in ("good", True))
    return f"{good}/{n}" if len(done) == n else f"{good}/{n} ({len(done)} graded)"


def summarise(rows, price):
    n = len(rows)
    avg_in = sum(r["input_tokens"] for r in rows) / n
    avg_out = sum(r["output_tokens"] for r in rows) / n
    per_q_usd = (avg_in * price["usd_per_million_input_tokens"] + avg_out * price["usd_per_million_output_tokens"]) / 1e6
    return {
        "n": n,
        "avg_in": avg_in,
        "avg_out": avg_out,
        "cost_1000_inr": per_q_usd * price["usd_to_inr"] * 1000,
        "latency": sum(r["latency_s"] for r in rows) / n,
        "llm_calls": sum(1 for r in rows if r.get("llm_called", True) and not r.get("error")),
        "errors": sum(1 for r in rows if r.get("error")),
    }


def main():
    mock = "--mock" in sys.argv
    price = json.load(open(ROOT / "pricing.json", encoding="utf-8"))
    base, mine = load("baseline", mock), load("improved", mock)
    grades = load_grades()
    b, m = summarise(base, price), summarise(mine, price)

    if mock:
        print("!! MOCK DATA: tokens are chars/4 estimates and no LLM was called. Do NOT put this in the README.\n")
    models = {r.get("model") for r in base + mine}
    if not mock and models != {price["model"]}:
        print(f"!! WARNING: results used model(s) {models} but pricing.json is for {price['model']!r}. Fix one of them.\n")
    for label, s in (("baseline", b), ("improved", m)):
        if s["errors"]:
            print(f"!! WARNING: {s['errors']} {label} question(s) errored; the averages include them as 0 tokens. Re-run.\n")

    print("| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (Rs) | Avg latency (s) | LLM calls (of N) | Good answers (out of 15) |")
    print("|---|---|---|---|---|---|---|")
    for label, name, s in (("Baseline", "baseline", b), ("Mine", "improved", m)):
        print(f"| {label} | {s['avg_in']:.0f} | {s['avg_out']:.0f} | {s['cost_1000_inr']:.2f} | {s['latency']:.2f} | "
              f"{s['llm_calls']}/{s['n']} | {count_good(grades, name, s['n'])} |")

    saved = 100 * (1 - m["cost_1000_inr"] / b["cost_1000_inr"]) if b["cost_1000_inr"] else 0
    print(f"\nCost reduction: {saved:.0f}%  (input tokens: {100 * (1 - m['avg_in'] / b['avg_in']):.0f}% lower)")
    print(f"\nFormula: cost per 1,000 q (Rs) = (avg_in x {price['usd_per_million_input_tokens']} + avg_out x "
          f"{price['usd_per_million_output_tokens']}) / 1,000,000 x {price['usd_to_inr']} x 1,000")
    print(f"Prices: {price['model']} list price as of {price['prices_as_of']}. Source: {price['price_source']}")
    print(f"FX: {price['fx_source']}")


if __name__ == "__main__":
    main()
