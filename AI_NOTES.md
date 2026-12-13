# AI_NOTES.md

Three places where the AI coding assistant got something wrong or sub-optimal (and how I caught and fixed them), plus one decision I made against the AI's suggestion.

---

## Part 1: Three places the AI was wrong or sub-optimal

### 1. The stemmer mangled `"during"` into `"dur"` (`retrieval.py`)
- **What the AI did / what was wrong:** In the first version of `retrieval.py`, the AI wrote a lightweight suffix stripper (`stem()`) with an `-ing` rule (`len > 5 -> tok[:-3]`), and left `"during"` out of `STOPWORDS`. That turned `"during"` into `"dur"` when indexing/querying `"Is it okay to drink coffee during pregnancy?"`.
- **How I caught it:** Instead of assuming retrieval worked just because `kb-003` appeared in the answer, I inspected the tokenized query output (`tokenize("Is it okay to drink coffee during pregnancy?")`) and saw the bogus `"dur"` stem.
- **How I fixed it:** Added `"during"` to `STOPWORDS` in [`retrieval.py`](retrieval.py#L29) and added a regression test `test_during_is_not_mangled` in [`tests/test_retrieval.py`](tests/test_retrieval.py) so it cannot silently regress.

### 2. Greetings and thanks hit the `"I'm not sure"` fallback (`routing.py`, `improved.py`)
- **What the AI did / what was wrong:** After adding the zero-token `fallback_no_kb_match` route (when BM25 returns no hits above `MIN_SCORE = 1.0`), simple messages like `"Hi"`, `"Namaste"`, and `"Thanks!"` matched zero KB entries and replied `"I'm not sure about that one, and I don't want to guess."` All 15 questions in `eval/questions.txt` still passed, so the eval suite missed it completely.
- **How I caught it:** I probed `improved.py --plan` interactively with casual inputs outside the 15-question test file (`"Hi"`, `"Thanks!"`, `"Hi, how do I make cold brew?"`) to attack the new fallback route.
- **How I fixed it:** Added `smalltalk_kind()` and `smalltalk_reply()` in [`routing.py`](routing.py#L97-L102) (with English and Hinglish replies) and routed whole-message greetings/thanks to `smalltalk_skip` in [`improved.py`](improved.py#L29-L31), anchored to the end of the message so `"Hi, how do I make cold brew?"` still reaches retrieval. Added `TestSmalltalk` regression tests in [`tests/test_routing.py`](tests/test_routing.py).

### 3. Recall-only routing checks hid noisy extra KB entries and masked the Q9 regression (`eval/check_routing.py`, `eval/routing_expected.json`)
- **What the AI did / what was wrong:** The initial offline routing check only asserted that the expected KB ID appeared *somewhere* in the retrieved list. Because `TOP_K = 3` had no relative score cutoff at first, queries like pregnancy also dragged in unrelated brewing entries (`kb-006`, `kb-007`), inflating tokens without failing the check. Worse, `routing_expected.json` only required `["kb-018", "kb-019"]` for Q9 (`"THIS IS RIDICULOUS!! I paid for my coffee 10 days ago..."`), even though `eval/expected.md` also requires `kb-004` (`ask for the order number and hand over`). So `check_routing.py` reported `15/15 PASS` while Q9 actually failed in the real Gemini run by telling the angry customer to contact support themselves.
- **How I caught it:** I dumped the raw BM25 scores per question to see why irrelevant entries were riding along, and then cross-checked the real `results_improved.json` output on Q9 blindly against `eval/expected.md` using `eval/grade.py`.
- **How I fixed it:** Swept `REL_CUTOFF` to trim weak 2nd/3rd hits (cutting average retrieved entries from 3.0 to 2.45 with zero lost required entries), and honestly graded Q9 `bad` in `eval/grades.json` and documented the gap in `README.md` instead of hiding behind the `15/15` offline check.

*(Also caught during provider testing: `tests/test_llm_providers.py` initially failed on a header case-sensitivity assertion because Python's `urllib` normalizes header keys to title-case — fixed the test to compare case-insensitively — and `routing.py` missed `"did not receive my order"` because the regex only matched `"received"`, fixed and covered in `TestOrderStatusSkip`.)*

---

## Part 2: One decision I made against the AI's suggestion

- **What the AI suggested:** Two related suggestions during Part B:
  1. Early on, the AI recommended replacing/augmenting BM25 with **API embeddings** to handle Hinglish vocabulary mismatch (`"Cold brew kitne din chalega?"`), and later suggested **raising `REL_CUTOFF` to `0.50`** to shave more input tokens off the average.
  2. After Q9 failed in the real Gemini run, the AI offered to immediately patch `routing.py` with another regex/upset rule to force `kb-004` and re-run `improved.py` so the table would read `15/15`.
- **What I did instead:**
  1. Kept **BM25 from scratch + search-only `kb_aliases.json`** with **`REL_CUTOFF = 0.35`** (`retrieval.py`).
  2. Left **Q9 unpatched in the main comparison** and recorded the real `14/15` score in `eval/grades.json` and `README.md`.
- **Why:**
  1. On a 20-entry KB, an embedding call adds network latency, an extra failure point, and API cost on every single query, whereas BM25 + `kb_aliases.json` is zero-cost, deterministic, and already achieved 15/15 main and 14/14 holdout recall. And my `REL_CUTOFF` sweep showed that `0.50` broke the compound French-press + bean-freshness question (Q13, where `kb-001` scored 41% of `kb-008`); paying ~40 extra tokens (~₹0.0009) was a much better trade than dropping a required fact.
  2. Silently patching `routing.py` specifically to fix Q9 *after* inspecting the real LLM test output — without a fresh blind test set — would be overfitting to the benchmark and presenting tuned-on-test numbers as unbiased. Keeping the honest `14/15` measurement and explicitly documenting Q9 as a known limitation is more truthful and useful.
