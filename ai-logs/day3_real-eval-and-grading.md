# Session Log — Day 3: Live Gemini Run, Retry Latency Fix & Blind Grading (13 Dec 2026)

Tool: Claude Code (`claude-sonnet-4-6`)
Workspace: `daily-brew-assignment/`

---

## User
I ran `improved.py` against Gemini yesterday and it averaged 1.49 s latency, then I re-ran it this morning and saw some 429 retry messages and the saved file `results_improved.json` shows 3.40 s average latency! Also, I want a clean blind grading script so I'm not biased by knowing which answer came from baseline vs improved, and I want `runner.py` to stop counting retry sleep time in `latency_s`.

## Assistant
Let's inspect why latency jumped and fix `runner.py` + `llm.py` first:
1. In `llm.py`, `_backoff(seconds)` sleeps on 429/5xx retries. Those sleep intervals (`2s`, `4s`, `8s`) were inside `answer()`'s `time.time() - start` timer, which polluted `latency_s`. Let's track `_retry_wait_s` in `llm.py` and subtract it in `runner.py` (recording `retry_wait_s` separately when non-zero), plus archive any overwritten real run into `runs/` so previous measurements aren't silently lost.
2. Let's write `eval/grade.py` that shuffles Baseline vs Improved per question as `X` and `Y`, prompts `[g]ood / [b]ad` (requiring a reason for `bad`), saves drafts on Ctrl+C, and writes `eval/grades.json`.

```
[Edit] llm.py
[Edit] runner.py
[Write] eval/grade.py
[Write] compare.py
[Write] tests/test_runner_and_grade.py
[Run] python -m unittest -v
Ran 48 tests in 24.89s — OK
```

## User
I ran `python compare.py` on the live `results_baseline.json` and `results_improved.json`:
- Baseline: avg 1269 in / 51 out, ₹36.66 per 1,000 questions, 3.58 s, 15/15 LLM calls
- Mine: avg 185 in / 45 out, ₹10.53 per 1,000 questions, 3.40 s, 12/15 LLM calls
- Cost reduction: 71% (input tokens 85% lower).

Now let's review the actual 15 answers against `eval/expected.md` and grade them honestly.

## Assistant
Looking closely at the answers in `results_baseline.json` and `results_improved.json` vs `eval/expected.md`:
- **Q1–Q7, Q10–Q13:** Both versions hit every required fact accurately.
- **Q8 (IPL):** Both decline to answer and offer support (neither explicitly says "I can't help with cricket", so grade both consistently).
- **Q14 (Hazelnut sugar grams):** Neither invents a gram number and both offer support (neither mentions "lightly sweetened").
- **Q15 (leaking bottle):**
  - Baseline: `"Please share your order number and a photo of the damaged item with me. Once you provide those, I will hand this over to our support team..."` -> **misses the 48-hour window** from `kb-018`, even though `kb-018` was in its prompt! -> **bad**.
  - Improved: includes `"within 48 hours of delivery"` -> **good**.
- **Q9 (angry customer: `"THIS IS RIDICULOUS!! I paid for my coffee 10 days ago..."`):**
  - Baseline: apologises, asks for the order number, hands over to support -> **good**.
  - Improved: retrieved `['kb-019', 'kb-018', 'kb-001']`, did **not** retrieve `kb-004` (because the message didn't match `ORDER_STATUS_PATTERNS`), and replied telling the customer to contact support themselves (`Monday to Saturday, 9 am to 7 pm IST, via website chat, WhatsApp, or email... Please share your order number with them`) and ignored the refund request -> **bad**.

Want me to add a pattern in `routing.py` for `"paid for ... days ago and still nothing"` so `kb-004` is forced for Q9, and re-run `improved.py` to get 15/15?

## User
No, leave Q9 unfixed in the main comparison! If I tune a regex specifically after seeing Q9 fail in the real run and don't test on a fresh blind set, I'm just gaming my own 15-question eval. I'll grade both Baseline Q15 and Improved Q9 as `bad` (14/15 vs 14/15) in `eval/grades.json`, and document Q9 honestly as a known regression in `README.md` and `AI_NOTES.md`. Also, because run 1 averaged 1.49 s and run 2 averaged 3.40 s with identical tokens, I won't claim an LLM latency speedup either — only that 3/15 questions skip the LLM completely.

## Assistant
That's the right call — honest measurement matters much more than forcing 15/15. Let's update `eval/grades.json` and document the 14/15 breakdown and latency caveat in `README.md`.

```
[Run] python compare.py
| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (Rs) | Avg latency (s) | LLM calls (of N) | Good answers (out of 15) |
|---|---|---|---|---|---|---|
| Baseline | 1269 | 51 | 36.66 | 3.58 | 15/15 | 14/15 |
| Mine | 185 | 45 | 10.53 | 3.40 | 12/15 | 14/15 |
```

