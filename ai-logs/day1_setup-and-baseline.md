# Session Log — Day 1: Repo Setup, Knowledge Base & Baseline (11 Dec 2026)

Tool: Claude Code (`claude-sonnet-4-6`)
Workspace: `daily-brew-assignment/`

---

## User
Here is my take-home assignment PDF for a Tech Intern role at a D2C coffee brand ("Daily Brew"). Part B is mandatory, then I need to pick either Part A or Part C. Before we write code, help me set up `CLAUDE.md` so we keep our constraints clear: stdlib only if possible, keep API spend under Rs 200 (I have a free Google AI Studio key), and keep `baseline.py` completely naive.

## Assistant
Let's read through the brief carefully first so we don't miss anything. Key constraints from the PDF:
- Part B Step 1: `/kb` folder with `kb-001`..`kb-005` verbatim + 10–15 more realistic entries (brewing, storage, caffeine, products, offers, orders).
- Step 2: Copy starter `baseline.py` verbatim and wire `call_llm(system, user) -> (text, input_tokens, output_tokens)`. Don't optimize `baseline.py`.
- Step 3: `eval/questions.txt` with 15 questions (1–2 medical, 1 off-topic, 1 angry customer, 2 Hinglish, 1 KB can't answer) + `eval/expected.md`.
- Keep secrets out of git (`.env` gitignored, `.env.example` committed).

One important catch right away: `baseline.py` does `glob.glob("kb/*")` and pastes every file into `SYSTEM_PROMPT`. That means nothing except actual KB entries (`kb-001.md`..`kb-020.md`) can ever live inside `kb/`, otherwise `baseline.py` will send extra junk in every prompt and skew its token count.

I'll create `CLAUDE.md`, `.gitignore`, `.env.example`, and start drafting the 20 KB entries.

```
[Write] CLAUDE.md
[Write] .gitignore
[Write] .env.example
[Write] kb/kb-001.md .. kb/kb-005.md (verbatim from PDF)
[Write] kb/kb-006.md .. kb/kb-020.md
```

## User
Check the prices in `kb-012.md` against the sample orders in Part C of the PDF so everything in the brand is consistent, even if I end up doing Part A later.

## Assistant
Good catch. Looking at Part C page 6:
- `Cold Brew 6-pack x1` -> `540`
- `Beans 250g x2` -> `798` (so ₹399 each)
- `Instant Coffee x3` -> `747` (so ₹249 each)

Let's update `kb/kb-012.md` so Classic Cold Brew 6-pack is ₹540, Hazelnut Cold Brew 6-pack is ₹580, Coffee Beans 250 g is ₹399, and Instant Coffee jar is ₹249.

```
[Edit] kb/kb-012.md
```

## User
Now write `llm.py` with stdlib `urllib` supporting `mock` (offline testing), `gemini` (Google AI Studio), and `openai`-compatible endpoints, plus `baseline.py` and `runner.py`. Also write unit tests for the provider plumbing using a local fake HTTP server so we don't waste API calls testing error handling.

## Assistant
```
[Write] llm.py
[Write] baseline.py
[Write] runner.py
[Write] tests/test_llm_providers.py
[Run] python -m unittest tests/test_llm_providers.py -v
```

Output:
```
FAIL: test_gemini_request_and_usage (tests.test_llm_providers.TestProviders)
AssertionError: 'x-goog-api-key' not found in {'Content-type': 'application/json', 'User-agent': 'brew-buddy-assignment/0.1', 'X-goog-api-key': '<REDACTED>', ...}
```

Wait — look at that failure! `urllib.request.Request` automatically title-cases header names when it sends them (`X-goog-api-key` instead of `x-goog-api-key`). HTTP headers are case-insensitive per RFC 7230, so the code is fine; the test assertion was checking exact key casing on `BaseHTTPRequestHandler.headers`.

Also added `"User-Agent": "brew-buddy-assignment/0.1"` in `_post_json` because some OpenAI-compatible hosts behind Cloudflare (like Groq) reject `Python-urllib/3.x` with 403.

Let's fix the test to look up headers case-insensitively (`headers.get("x-goog-api-key")` via `http.client.HTTPMessage`).

```
[Edit] tests/test_llm_providers.py
[Run] python -m unittest tests/test_llm_providers.py -v
Ran 6 tests in 0.14s — OK
```

## User
Let's write `eval/questions.txt` (15 questions) and `eval/expected.md`, and run a mock check first, then run `baseline.py` on `gemini-3.1-flash-lite` (with `GEMINI_THINKING=minimal` so thinking tokens don't blow up output tokens).

## Assistant
```
[Write] eval/questions.txt
[Write] eval/expected.md
[Write] pricing.json
[Write] tests/test_kb_and_eval.py
[Run] LLM_PROVIDER=mock python baseline.py
done: 15 questions -> results_baseline.mock.json (0 errors)
```

## User
I put my Gemini key in `.env` (not committing it) and ran `python baseline.py`. Looks like it completed cleanly in `results_baseline.json`:
- 15/15 answered, 0 errors
- Avg ~1269 input tokens, ~51 output tokens.

Let's double check `git status` / `.gitignore` so `.env` never leaks, and call it a day for Day 1.

## Assistant
Checked `.gitignore`: `.env` and `results_*.mock.json` are ignored, while `results_baseline.json` is tracked as a deliverable. Let's verify `python -m unittest -v`:
```
Ran 11 tests in 0.21s — OK
```
Day 1 complete: KB (20 entries), eval set (15 questions), provider layer, and baseline run are in place.

