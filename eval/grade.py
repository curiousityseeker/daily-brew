"""Blindly hand-grade baseline and improved answers."""
import json
import random
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _prompt_grade(label):
    while True:
        value = input(f"Grade {label} [g]ood / [b]ad: ").strip().lower()
        if value in ("g", "good"):
            return "good", None
        if value in ("b", "bad"):
            while True:
                reason = input(f"Why is {label} bad? ").strip()
                if reason:
                    return "bad", reason
                print("Please enter a reason for a bad grade.")
        print("Please enter g or b.")


def _load_draft(path):
    if path.exists():
        return _read_json(path)
    return {"baseline": {}, "improved": {}, "reasons_for_bad": {}}


def _record_grade(grades, name, number, value, reason):
    key = str(number)
    grades[name][key] = value
    reason_key = f"{name}_{key}"
    if reason is not None:
        grades["reasons_for_bad"][reason_key] = reason
    else:
        grades["reasons_for_bad"].pop(reason_key, None)


def _report_changes(previous, current, total):
    for name in ("baseline", "improved"):
        old_grades = previous.get(name, {})
        new_grades = current.get(name, {})
        for number in range(1, total + 1):
            key = str(number)
            old, new = old_grades.get(key), new_grades.get(key)
            if old in ("good", "bad") and new in ("good", "bad") and old != new:
                print(f"you changed {name.title()} Q{number}: {old} -> {new}")


def main(root=ROOT, rng=None):
    root = Path(root)
    rng = rng or random
    baseline = _read_json(root / "results_baseline.json")
    improved = _read_json(root / "results_improved.json")
    if len(baseline) != len(improved):
        raise ValueError("Baseline and improved result files have different question counts.")
    for index, (base_row, improved_row) in enumerate(zip(baseline, improved), start=1):
        if base_row.get("question") != improved_row.get("question"):
            raise ValueError(f"Question {index} differs between baseline and improved results.")

    eval_dir = root / "eval"
    eval_dir.mkdir(parents=True, exist_ok=True)
    draft_path = eval_dir / "grades.draft.json"
    grades = _load_draft(draft_path)
    grades.setdefault("baseline", {})
    grades.setdefault("improved", {})
    grades.setdefault("reasons_for_bad", {})

    completed = sum(
        str(number) in grades["baseline"] and str(number) in grades["improved"]
        for number in range(1, len(baseline) + 1)
    )
    if completed:
        print(f"Resuming: {completed}/{len(baseline)} questions already graded.")

    try:
        for number, (base_row, improved_row) in enumerate(zip(baseline, improved), start=1):
            key = str(number)
            if key in grades["baseline"] and key in grades["improved"]:
                continue

            versions = [("baseline", base_row), ("improved", improved_row)]
            rng.shuffle(versions)
            print(f"\nQ{number}: {base_row['question']}")
            for label, row in (("X", versions[0][1]), ("Y", versions[1][1])):
                print(f"\n{label}: {row['answer']}")
                value, reason = _prompt_grade(label)
                version = versions[0][0] if label == "X" else versions[1][0]
                _record_grade(grades, version, number, value, reason)
            input("Press Enter to continue...")
            _write_json(draft_path, grades)
    except KeyboardInterrupt:
        _write_json(draft_path, grades)
        raise

    previous_path = eval_dir / "grades.json"
    archive_path = eval_dir / "grades.previous.json"
    if previous_path.exists():
        previous = _read_json(previous_path)
        _report_changes(previous, grades, len(baseline))
        shutil.copy2(previous_path, archive_path)

    grades.pop("_note", None)
    grades["_note"] = "Hand grades vs eval/expected.md; answers graded blind."
    _write_json(previous_path, grades)
    draft_path.unlink(missing_ok=True)
    print(f"Saved grades to {previous_path}.")


if __name__ == "__main__":
    main()
