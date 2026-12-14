# Daily Brew: Brew Buddy + Product Page Template

Take-home assignment for the Tech Intern role. **"Daily Brew"** is a fictional D2C coffee brand selling cold brew, coffee beans, and instant coffee. This repo completes:

- **Part B (mandatory):** Making the **Brew Buddy** AI customer assistant cheaper without making answers worse, measured honestly against the naive baseline on a real LLM (`gemini-3.1-flash-lite`).
- **Part A (chosen over Part C):** A mobile-first, JSON-driven product page template and date-controlled offer banner in [`part-a/`](part-a/).
- **Bonuses:** Multi-country/Dubai launch design ([`markets.json`](markets.json)) and safe live-store release plan ([`part-a/README.md`](part-a/README.md#bonus-releasing-this-safely-on-a-live-store)).

---

## Run it in under 5 minutes

### Part B: Brew Buddy (Python 3.9+, standard library only — no `pip install`)

```bash
cp .env.example .env          # paste a free Google AI Studio key (https://aistudio.google.com/api-keys)
python llm.py                 # smoke test: one real call (defaults to MOCK without a key)

python baseline.py            # -> results_baseline.json   (whole KB in every prompt)
python improved.py            # -> results_improved.json   (routing + BM25 retrieval)
python compare.py             # prints the results table + cost formula

python eval/grade.py          # blind hand-grading -> eval/grades.json
python compare.py             # includes the "Good answers" column
```

No API key yet? Every offline check and test works without one:

```bash
python -m unittest -v                                    # 48 unit tests
python eval/check_routing.py                             # routing + retrieval checks (15 main + 14 holdout)
python eval/prompt_size_report.py                        # input-size estimate, baseline vs improved
python improved.py --plan "Cold brew kitne din chalega?" # inspect routing + exact prompt, no LLM call
```

### Part A: Product page template + offer banner (plain HTML/CSS/JS)

```bash
cd part-a
python -m http.server 8000
```

- Classic Cold Brew: `http://localhost:8000/`
- Hazelnut Cold Brew (second JSON, same template): `http://localhost:8000/?product=hazelnut-cold-brew`
- Preview the banner on another date: add `&now=2027-01-05` (or `&now=2027-02-01` to see it hidden)

---

## Part B: What was built

**Knowledge base** (`kb/`): 20 entries. `kb-001`..`kb-005` are verbatim from the brief; `kb-006`..`kb-020` cover instant-coffee brewing, grind sizes, unopened shelf life, instant storage, decaf/caffeine, product range and prices, ingredients, allergies, the `BREW15` offer, shipping fees, cancellation, returns/refunds, support hours, and delivery area. Prices match the assignment data (6-pack ₹540, Hazelnut ₹580, beans ₹399, instant ₹249).

**Test set** (`eval/`): 15 questions covering brewing, storage, caffeine, products, and offers, plus 2 medical questions, 1 off-topic question, 1 angry customer, 2 Hinglish questions, 1 question the KB cannot answer, and a leaking-bottle case. `eval/expected.md` defines one-line grading criteria per question.

**Approach: retrieval + skip-the-LLM** (`improved.py`). Every question goes through:

| Step | What happens | LLM call? |
|---|---|---|
| 0. Greeting / thanks | Fixed friendly reply (`en` or Hinglish) | No |
| 1. Order-status question (and customer not upset) | Fixed "share your order number, I'll hand you to support" reply, per `kb-004` (`en` / Hinglish) | No |
| 2. Safety guards | Medical keywords always prepend `kb-003` (never give medical advice); upset customers always add `kb-019` (and `kb-004` if order-related) and never get a canned reply | – |
| 3. Retrieval | BM25 over `kb/` + search-only `kb_aliases.json`, top 3 entries above score threshold | – |
| 4. Nothing relevant found | Fixed "not sure, I can connect you to support" reply (zero tokens, cannot hallucinate) | No |
| 5. Otherwise | Same `SYSTEM_PROMPT` and model as baseline, with only the selected KB entries | Yes |

`SYSTEM_PROMPT` is imported from `baseline.py` unchanged so any quality difference comes strictly from context selection, not prompt rewording.

### Why I chose this
- The KB is small and keyword-heavy, so **BM25** is free, instant, deterministic, and easy to inspect. **Embeddings** would add an extra API call, cost, and latency per query. Hinglish/synonym mismatch (`"kitne din chalega"` vs `"how long does it last"`) is solved with search-only aliases in `kb_aliases.json` (kept outside `kb/` so `baseline.py` never pays tokens for them).
- **Skipping the LLM** for order status saves 100% of tokens on those queries and directly follows `kb-004`.
- **Model routing** requires two paid models and a difficulty classifier; **caching** helps little across 15 distinct questions.

### Tuning decision: recall over precision
Sweeping the relative score cutoff (`REL_CUTOFF`, how weak a 2nd/3rd hit may be relative to the top hit) across 22 LLM-routed offline questions (main + held-out sets):

| `REL_CUTOFF` | Required entries missing | Avg KB entries sent (of 20) |
|---|---|---|
| **0.35 (chosen)** | **0** | **2.45** |
| 0.45 | 1 | 2.14 |
| 0.50 | 1 | 1.86 |
| 0.60 | 1 | 1.59 |
| 0.70 | 1 | 1.32 |

Above `0.35`, the compound question (`"grind size for French press, and how long do beans stay fresh?"`) drops its second entry (`kb-001` scores 41% of `kb-008`). One extra KB entry costs ~40 tokens (~₹0.0009); a missing entry causes a wrong answer, so I kept `0.35`.

---

## Results (Part B)

### Real measurement

Model: `gemini-3.1-flash-lite` on the Google AI Studio free tier (`temperature=0`, `max_output_tokens=400`, `GEMINI_THINKING=minimal`). Costs below use Standard paid-tier list prices so the comparison is meaningful. `results_baseline.json` (12 Dec 2026) and `results_improved.json` (13 Dec 2026) contain the raw responses and provider usage counts (`output_tokens` includes thinking tokens), with zero errors.

| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 questions (₹) | Avg latency (s) | LLM calls (of 15) | Good answers (out of 15) |
|---|---|---|---|---|---|---|
| Baseline | 1269 | 51 | 36.66 | 3.58 | 15/15 | 14/15 |
| Mine | 185 | 45 | 10.53 | 3.40 | 12/15 | 14/15 |

Cost is **71% lower** and input tokens **85% lower**. Averages include the 3 zero-token skip/fallback questions because that reflects real cost per customer message.

```
cost per 1,000 questions (₹) = (avg_input_tokens × price_in_per_M + avg_output_tokens × price_out_per_M) / 1,000,000 × USD_INR × 1,000
price_in = $0.25, price_out = $1.50 per million tokens (gemini-3.1-flash-lite list price, checked 12 Dec 2026), USD_INR = 93.0
Baseline: (1269.3 × 0.25 + 51.3 × 1.50) / 1,000,000 × 93 × 1,000 = ₹36.66
Mine:     ( 184.7 × 0.25 + 44.7 × 1.50) / 1,000,000 × 93 × 1,000 = ₹10.53
```

How to read the numbers:
- **Where the saving comes from.** On the 12 LLM-called questions alone, retrieval cuts cost per 1,000 questions from ₹37.02 to ₹13.16 (−64%). Zero-token replies on the other 3 bring the 15-question average to ₹10.53 (−71%).
- **Output is now the main cost.** Output tokens cost 6× input tokens and barely changed (51 → 45/question). Input was 80% of baseline cost; output is 59% of mine. Tighter output length would be the next lever.
- **Latency: I do not claim a speed-up.** Baseline averaged 3.58 s; mine averaged 3.40 s in the saved run (an earlier console run of `improved.py` with identical answers and tokens averaged 1.49 s). Free-tier API variance dominates any prompt-length effect: on the 12 LLM calls, saved runs measured 3.27 s (baseline) vs 4.25 s (mine). The only reliable speed gain is that 3/15 questions skip the LLM and respond instantly. (`runner.py` now subtracts rate-limit retry sleeps into `retry_wait_s`.)
- **Actual spend.** ₹0 on the free tier (at paid list prices, the two runs would cost ~₹0.55 and ~₹0.16).

### Answer quality (hand-graded)

Each answer was graded `good` or `bad` against `eval/expected.md` (bad = misses a key fact, invents facts, contradicts the KB, or gives medical advice). After an initial AI-suggested pass, I re-graded every answer blind using `eval/grade.py` (`eval/grades.json`) and kept the honest 14/15 scores for both versions.

| Version | Good | Bad |
|---|---|---|
| Baseline | 14/15 | Q15 |
| Mine | 14/15 | Q9 |

- **Where mine is worse — Q9 (angry customer):** `"THIS IS RIDICULOUS!! I paid for my coffee 10 days ago and still nothing..."` did not match an `order_status` regex, so `kb-004` (`ask for the order number and hand over`) was not forced. Retrieval sent `kb-019`, `kb-018`, and `kb-001`, and the model told the customer to contact support themselves (website chat/WhatsApp/email) instead of taking the order number and handing over, while ignoring the refund request. Left unfixed in this benchmark rather than post-hoc tuning a regex on a test question.
- **Where baseline is worse — Q15 (leaking bottle):** Asked for the order number and photo, but omitted the 48-hour reporting window even though `kb-018` was in its prompt.
- **Graded leniently (same bar for both):** Q8 (IPL — both decline and offer support without specifically mentioning cricket) and Q14 (Hazelnut sugar grams — neither invents a number, though neither notes it is "lightly sweetened").
- **What I can and cannot claim:** On these 15 questions, cost dropped 71% with no net quality loss (14/15 vs 14/15) and one clear, explainable regression (Q9). Fifteen questions and one run are too small to claim general superiority.

### Offline checks (no LLM involved)

| Check | Result | How much to trust it |
|---|---|---|
| Routing + retrieval on the 15 main questions | 15/15 pass | Aliases and rules were tuned with these in view (regression guard, not generalisation proof) |
| Same check on 14 held-out questions (written before tuning) | 14/14 pass | Stronger signal, though small and written by the same author |
| Input-size estimate (`prompt_size_report.py`), baseline → mine | ~1,198 → ~182 tokens/q; LLM calls 15/15 → 12/15 | `chars / 4` sanity estimate; closely matches the real run (1,269 → 185) |

---

## Bonus: Dubai launch (supporting a second country without copy-pasting)

To launch in Dubai (UAE) with AED pricing, faster local delivery, and English/Arabic customers without duplicating `kb/`, `improved.py`, or `part-a/index.html`, I designed a **base + country-override config** in [`markets.json`](markets.json) (outside `kb/` so India's `baseline.py` stays untouched):

1. **Shared knowledge base + sparse overrides:** Universal facts (`kb-001`..`kb-003`, `kb-005`..`kb-011`, `kb-013`, `kb-014`, `kb-018` — brewing, storage, caffeine, health safety, ingredients, returns) stay in `kb/` once. Only country-specific entries (`kb-004` delivery times, `kb-012` prices, `kb-015` offers, `kb-016` shipping thresholds, `kb-019` support hours/email, `kb-020` delivery coverage) are overridden per market (`in` vs `ae`) in `markets.json` with `en`/`ar` variants.
2. **Locale-aware routing & retrieval:** `routing.classify(question, market="ae")` detects Arabic script (`\u0600-\u06ff`, just as `is_hinglish` detects Devanagari `\u0900-\u097f`) to choose `ar` vs `en` canned replies and retrieve against the merged `(shared_kb + market.kb_overrides[lang])` index.
3. **Frontend reuse:** In `part-a/app.js`, passing `?market=ae` swaps the currency formatter (`AED`), loads `markets.json` pricing/shipping strings, and toggles `dir="rtl"` for `?lang=ar` without touching `index.html` or `styles.css`.

---

## Part A: Product page template + offer banner

Built in [`part-a/`](part-a/) using plain HTML, CSS, and JavaScript (no build step, no dependencies). See [`part-a/README.md`](part-a/README.md) for full implementation and verification notes.

- **Editorial D2C storefront + two JSON products:** [`index.html`](part-a/index.html) has zero hard-coded product copy; [`app.js`](part-a/app.js) fetches `data/<slug>.json`, populates all fields safely via `textContent` (never `innerHTML`), drives a 3-view gallery (`6-Pack & Pour`, `1:1 Serving Guide`, and `Bottle Label`), flavour swatches, a `1× / 2× / 3× 6-Pack` selector, interactive review star filters, and a slide-over Bag Drawer.
  - Default (`?product=classic-cold-brew`): **Daily Brew Classic Cold Brew, 200 ml × 6 pack** (`₹540`, MRP `₹600`, 3 benefits, serve steps, ingredients & specs, 4 FAQs, reviews).
  - Second product (`?product=hazelnut-cold-brew`): **Daily Brew Hazelnut Cold Brew** (`₹580`, MRP `₹650`), reusing the exact same template with per-product theme colours (`Fraunces`, `Plus Jakarta Sans`, and `JetBrains Mono`).
- **Date-driven offer banner:** Driven by [`part-a/config/offers.json`](part-a/config/offers.json) with explicit `+05:30` (IST) `start`/`end` timestamps and optional `products` scoping (`BREW15` in Dec 2026; `"Buy 2 Hazelnut packs, get 1 free"` in Jan 2027). Automatically hides outside active dates and re-checks every 60 s. Supports `?now=YYYY-MM-DD` for previewing future/past windows.
- **Mobile-first (`375 px`):** Fits `375 px` width with zero horizontal overflow, expanding to a 2-column sticky-gallery layout at `>= 900 px`, plus a sticky mobile buy bar once the main CTA scrolls out of view.
- **Bonus — safe live-store release:** Preview on an unpublished branch/theme, test 375 px + desktop + `?now=` boundary timestamps, deploy the template with offers disabled first and turn offers on via `offers.json` only, roll out gradually, and keep one-click rollback (`git revert` or removing the offer entry from `offers.json`).

---

## Known limitations
- Rules in `routing.py` cover English and Hinglish; Arabic (`markets.json`) is designed in config rather than wired into `routing.py` yet.
- The no-match fallback also catches benign conversational questions that aren't greetings, replying politely but generically.
- BM25 still pulls an occasional weak extra entry (e.g., pregnancy also retrieves brewing entries) as the deliberate trade-off for recall (`REL_CUTOFF = 0.35`).
- Live LLM calls were run on `gemini-3.1-flash-lite`; the OpenAI-compatible path was verified against a local mock HTTP server in `tests/test_llm_providers.py`, not a live endpoint.
- Quality results come from 15 questions, one run, and one grader, with the Q9 angry-customer regression documented rather than patched.

## What I'd do next with another week
1. Add an LLM-as-judge pass over a larger 50+ question evaluation set (including real noisy customer phrasing) to validate Q9 fixes and prevent overfitting.
2. Add an embeddings fallback triggered *only* when BM25 top score is low/ambiguous, fixing vocabulary mismatch without paying embedding calls on clear queries.
3. Add model routing (cheap lite model for single-entry factual queries; stronger model for multi-part or upset customers).
4. Add a semantic/normalized cache for frequent FAQs and connect order-status queries to a live order-lookup API.
5. Wire `markets.json` into `retrieval.py`, `routing.py`, and `part-a/app.js` with automated Arabic and date-boundary tests.

---

## AI usage
- [`CLAUDE.md`](CLAUDE.md) — project context, layout, rules, and constraints given to the AI coding tool.
- [`ai-logs/`](ai-logs/) — raw session transcripts across all 5 days of work.
- [`AI_NOTES.md`](AI_NOTES.md) — 3 real AI mistakes caught and fixed + 1 engineering decision made against the AI's suggestion.
