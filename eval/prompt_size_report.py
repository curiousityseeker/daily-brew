"""Offline preview of the saving: how big is the INPUT we would send, baseline vs improved?

    python eval/prompt_size_report.py

This needs no API key. It is an ESTIMATE (characters / 4) of input size only. It is a sanity check,
not the result: the README numbers must come from the provider's own token counts
(python baseline.py && python improved.py && python compare.py).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from baseline import SYSTEM_PROMPT, load_kb  # noqa: E402
from improved import plan  # noqa: E402
from llm import est_tokens  # noqa: E402
from runner import load_questions  # noqa: E402


def main():
    questions = load_questions()
    base_system = SYSTEM_PROMPT.format(kb=load_kb())
    rows = []
    for q in questions:
        p = plan(q)
        base = est_tokens(base_system) + est_tokens(q)
        mine = (est_tokens(p["system"]) + est_tokens(q)) if p["route"] == "llm" else 0
        rows.append((q, p["route"], p["ids"], base, mine))

    print(f"{'#':>2} {'route':<22} {'baseline':>8} {'improved':>8}  kb entries sent")
    for i, (q, route, ids, base, mine) in enumerate(rows, 1):
        print(f"{i:>2} {route:<22} {base:>8} {mine:>8}  {', '.join(ids) or '-'}")

    n = len(rows)
    avg_b, avg_m = sum(r[3] for r in rows) / n, sum(r[4] for r in rows) / n
    calls = sum(1 for r in rows if r[1] == "llm")
    print(f"\navg estimated input tokens: baseline {avg_b:.0f} | improved {avg_m:.0f} "
          f"({100 * (1 - avg_m / avg_b):.0f}% lower)")
    print(f"LLM calls: baseline {n}/{n} | improved {calls}/{n}")
    print("(chars/4 estimate of input only. Real numbers come from the provider's usage fields.)")


if __name__ == "__main__":
    main()
