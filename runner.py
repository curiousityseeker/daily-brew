"""Shared run loop for baseline.py and improved.py, so both are measured identically."""
import json
import shutil
from datetime import datetime
from pathlib import Path

import llm
from llm import model_name, pause, provider_name

ROOT = Path(__file__).resolve().parent


def load_questions(path=None):
    path = Path(path) if path else ROOT / "eval" / "questions.txt"
    with open(path, encoding="utf-8") as f:
        return [q.strip() for q in f if q.strip()]


def results_path(name):
    """Mock runs go to results_<name>.mock.json so they can never be mistaken for real measurements."""
    suffix = ".mock" if provider_name() == "mock" else ""
    return ROOT / f"results_{name}{suffix}.json"


def archive_previous(out, new_rows):
    """Before overwriting a real results file: keep a timestamped copy in runs/ and say how many answers
    changed, because every changed answer needs its hand grade re-checked."""
    if provider_name() == "mock" or not out.exists():
        return
    try:
        with open(out, encoding="utf-8") as f:
            old_rows = json.load(f)
    except (OSError, ValueError):
        return
    stamp = datetime.fromtimestamp(out.stat().st_mtime).strftime("%Y%m%d_%H%M%S")
    runs_dir = out.parent / "runs"
    runs_dir.mkdir(exist_ok=True)
    dest, n = runs_dir / f"{out.stem}_{stamp}.json", 2
    while dest.exists():  # never overwrite an earlier archive (two runs can share a timestamp)
        dest, n = runs_dir / f"{out.stem}_{stamp}_{n}.json", n + 1
    shutil.copy2(out, dest)
    changed = [i for i, (o, n) in enumerate(zip(old_rows, new_rows), 1) if o.get("answer") != n.get("answer")]
    print(f"previous results kept as runs/{dest.name}")
    if changed:
        print(f"!! {len(changed)}/{len(new_rows)} answers differ from the previous run (questions {changed}): "
              f"re-check those grades.")
    else:
        print("answers are identical to the previous run, so your existing grades still apply.")


def run(answer_fn, questions, name, out=None):
    if provider_name() == "mock":
        print("!! MOCK provider: no real LLM calls, token counts are estimates (chars/4). "
              "Set LLM_PROVIDER in .env for real numbers.")
    else:
        print(f"provider={provider_name()} model={model_name()}")
    results = []
    for i, q in enumerate(questions, 1):
        llm.take_retry_wait()  # start each question with a clean counter
        try:
            row = answer_fn(q)
        except Exception as e:  # keep going: one failed call must not waste the rest of the run
            row = {"question": q, "answer": "", "input_tokens": 0, "output_tokens": 0,
                   "latency_s": 0, "error": str(e)}
            print(f"  Q{i}: ERROR {e}")
        waited = llm.take_retry_wait()
        if waited:  # rate-limit backoff is our own sleeping, not the model's speed: keep it out of latency
            row["retry_wait_s"] = round(waited, 2)
            row["latency_s"] = round(max(0.0, row["latency_s"] - waited), 2)
        row["provider"], row["model"] = provider_name(), model_name()
        results.append(row)
        note = f"  (retry backoff of {waited:.0f}s removed from latency)" if waited else ""
        print(f"  Q{i:>2} {row.get('route', 'llm'):<20} in={row['input_tokens']:>5} "
              f"out={row['output_tokens']:>4} {row['latency_s']:>5}s{note}")
        pause()  # outside the timed region, so it never inflates latency
    out = Path(out) if out else results_path(name)
    archive_previous(out, results)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    errors = sum(1 for r in results if r.get("error"))
    print("done:", len(results), "questions ->", out.name, f"({errors} errors)" if errors else "")
    return results
