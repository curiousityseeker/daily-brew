# CLAUDE.md: project context for AI coding tools

## What this is
Take-home assignment for a Tech Intern role. Fictional D2C coffee brand **"Daily Brew"** (cold brew, beans,
instant coffee). Deliverable = this repo + a 5-min screen recording + AI session logs.
Part B (mandatory): make the "Brew Buddy" customer assistant **cheaper without making answers worse**, and prove it
with honest numbers. Chosen second part: **Part A** (mobile-first JSON-driven product page + date-controlled offer banner).
API spend must stay well under Rs 200 (kept at Rs 0 using the Google AI Studio free tier; list prices documented in `pricing.json`).

## Layout
```
baseline.py        starter code (naive: whole KB in every prompt). Keep it naive. Never "optimise" it.
improved.py        my version: routing + BM25 retrieval. Imports SYSTEM_PROMPT from baseline.py (same prompt = fair A/B)
routing.py         rule-based intents: smalltalk / order-status skip / upset / medical / Hinglish + fixed replies
retrieval.py       KB loader, tiny tokenizer+stemmer, BM25 (from scratch), Retriever with score thresholds
kb_aliases.json    search-only synonyms + Hinglish per KB id. NOT sent to the LLM and NOT in kb/ (see rules)
llm.py             call_llm(system, user) -> (text, input_tokens, output_tokens). providers: mock | gemini | openai-compat
runner.py          shared run loop (errors tolerated, rate-limit pause outside the timer, mock runs -> *.mock.json)
compare.py         builds the README results table + cost formula from results_*.json and pricing.json
pricing.json       list prices + USD->INR used in the cost formula
markets.json       multi-country/Dubai launch bonus config (AED prices, UAE delivery, Arabic overrides)
.env.example       env template (copy to .env; never commit .env)
kb/                kb-001..kb-020 (.md). kb-001..005 are verbatim from the brief; 006..020 are mine
eval/              questions.txt (15), expected.md, grades.json (hand-graded), routing_expected.json, holdout.json,
                   check_routing.py (offline), prompt_size_report.py (offline estimate)
part-a/            Part A product page template (index.html, app.js, styles.css, data/*.json, config/offers.json)
tests/             unittest suite (48 offline tests, no API key needed)
ai-logs/           raw AI session transcripts (required deliverable)
```

## Commands
```bash
python -m unittest -v                  # all 48 tests, offline
python eval/check_routing.py           # routing + retrieval expectations, main + holdout
python eval/prompt_size_report.py      # offline input-size estimate (chars/4), NOT a billing number
python improved.py --plan "question"   # show the routing decision + prompt, no LLM call
python baseline.py && python improved.py && python compare.py   # real run (needs .env), then the table
python eval/grade.py                   # blind hand-grading -> eval/grades.json
cd part-a && python -m http.server 8000  # serve Part A locally
```

## Rules (please follow)
- **Never commit secrets.** Keys live in `.env` (gitignored). Only `.env.example` is committed.
- **Only KB files in `kb/`.** `baseline.py` pastes every file in `kb/*` into the prompt, so anything else there
  inflates (and corrupts) the baseline's cost. Search-only extras go in `kb_aliases.json`; multi-country overrides go in `markets.json`.
- **Do not edit kb-001..kb-005 text**; a test checks they match the brief verbatim.
- **Fair comparison:** baseline and improved must use the same model, temperature, max output tokens and prompt.
  Do not change `SYSTEM_PROMPT` in only one of them.
- **Real numbers only.** Token counts in the README come from the provider's usage fields. `mock` provider output
  (`*.mock.json`) and `prompt_size_report.py` are estimates; never present them as results.
- **Standard library only** unless there is a strong reason (keeps "run in 5 minutes" true).
- Don't hide failures: if a question is answered badly, grade it bad and write down why.
- Hand-grade answers in `eval/grades.json` against `eval/expected.md`. Do not auto-fill grades.
- Never overwrite results by accident: `runner.py` archives the previous file in `runs/` and reports how many answers changed.
  If answers changed, those grades must be re-checked. Retry waits are excluded from latency (`retry_wait_s` is recorded).
- Rules in `routing.py` are deliberately conservative: a missed rule costs one LLM call; a false match sends a
  customer a canned reply to a question it doesn't answer. Add a regression test for every routing bug.

## Design decisions (and why)
- **Retrieval + skip-the-LLM** chosen over routing/caching: KB is small and keyword-heavy; both are free to run and
  deterministic. Model routing needs two paid models and a classifier; caching helps little with 15 varied questions.
- **BM25 from scratch** instead of embeddings: no extra API call/cost/latency per question, easy to debug and explain.
  Weakness is vocabulary mismatch (Hinglish) -> handled with aliases; measured on a held-out set.
- **TOP_K=3, REL_CUTOFF=0.35, MIN_SCORE=1.0.** Recall-first: a compound question ("grind size AND bean freshness")
  needs two entries; raising the cutoff to 0.45+ broke it. A wasted entry costs ~40 tokens; a missing one costs a wrong answer.
- **Upset customers never get a canned reply**; **medical questions always include kb-003**.
- **No-match fallback** replies "not sure, can connect you to support" without calling the LLM (cheaper and can't hallucinate).
- **Part A over Part C:** plain HTML/CSS/JS template driven by `data/*.json` and `config/offers.json` with `textContent`-only DOM writes.

## Status
- [x] Day 1: repo, CLAUDE.md, KB (20), baseline wired to a provider, 15 test questions + expected answers
- [x] Day 2: improved.py (retrieval + skip logic), offline checks, 48 unit tests
- [x] Day 3: Real run of baseline + improved (gemini-3.1-flash-lite); blind hand-grading (`eval/grades.json`); honest 14/15 comparison
- [x] Day 4: Part A product page template + offer banner (`part-a/`), verified at 375 px & date boundaries
- [x] Day 5: Dubai bonus (`markets.json`), `.env.example`, `AI_NOTES.md`, `ai-logs/`, final `README.md`
