# Session Log — Day 2: Retrieval, Skip-the-LLM Routing & Debugging (12 Dec 2026)

Tool: Claude Code (`claude-sonnet-4-6`)
Workspace: `daily-brew-assignment/`

---

## User
Now let's design `improved.py`. From the 4 options in Step 4:
1. Retrieval
2. Model routing
3. Skip the LLM when possible
4. Caching

I want to combine **Retrieval** + **Skip the LLM** (for order status). What do you suggest for retrieval — embeddings or keyword/BM25?

## Assistant
For a 20-entry KB with Hinglish queries (`"Cold brew kitne din chalega?"`), **embeddings** (e.g. `text-embedding-004`) would handle cross-lingual semantics automatically without manually maintaining synonyms. Alternatively, we can implement **BM25 from scratch** in pure Python with a small alias file.

## User
Wait — if I use embeddings, every single customer question has to make an embeddings API call before the LLM call, right? That adds cost, network latency, and another failure point just for 20 short markdown entries. Let's NOT use embeddings. Let's build Okapi BM25 from scratch in `retrieval.py` and keep Hinglish synonyms in a separate `kb_aliases.json` (outside `kb/` so `baseline.py` doesn't load them).

## Assistant
Makes total sense — BM25 on 20 docs runs in <1 ms locally, is deterministic, and adds zero API cost or latency. Let's structure `improved.py` around:
1. `routing.py`: deterministic regexes for `order_status` (skip LLM per `kb-004`), `upset` (never skip with a canned reply), `medical` (always force `kb-003`), and `hinglish` detection.
2. `retrieval.py`: `tokenize()` + `stem()` + `BM25` + `Retriever(TOP_K=3, MIN_SCORE=1.0)`.
3. `improved.py`: `plan(question)` (offline inspectable) + `answer(question)`, importing `SYSTEM_PROMPT` directly from `baseline.py` for an apples-to-apples A/B comparison.

```
[Write] kb_aliases.json
[Write] retrieval.py
[Write] routing.py
[Write] improved.py
[Write] eval/routing_expected.json
[Write] eval/holdout.json
[Write] eval/check_routing.py
```

Let's run `eval/check_routing.py`:
```
main: 15/15 pass | holdout: 14/14 pass
```

## User
Hold on — `15/15 pass` only checks if the expected KB ID is *somewhere* in `retrieved_ids`. Print the actual retrieved IDs and tokens for every question! Let's check Q3 (`"Is it okay to drink coffee during pregnancy?"`).

## Assistant
Let's run a quick inspect on `improved.py --plan` and `retrieval.tokenize`:
```
$ python -c "import retrieval; print(retrieval.tokenize('Is it okay to drink coffee during pregnancy?'))"
['drink', 'coffe', 'dur', 'pregnancy']
```
Look at `'dur'`! Our `-ing` suffix rule in `stem()` stripped `"during"` (`len > 5`) down to `"dur"`, and `"during"` wasn't in `STOPWORDS`.
And look at the retrieved entries for Q3 right now:
`['kb-003', 'kb-007', 'kb-006']` — because there's no relative cutoff, weak hits like `kb-006` and `kb-007` (matching `"coffee"`/`"drink"`) ride along even though `kb-003` scored way higher.

Let's add `"during"` to `STOPWORDS` in `retrieval.py`, add `test_during_is_not_mangled`, and add a `REL_CUTOFF` parameter to drop weak 2nd/3rd hits. Let's sweep `REL_CUTOFF` across the 22 LLM-routed questions (main + holdout) to see where recall breaks.

```
[Run] python (REL_CUTOFF sweep 0.35 .. 0.70)
REL_CUTOFF=0.35 -> missing=0, avg_entries=2.45
REL_CUTOFF=0.45 -> missing=1, avg_entries=2.14
REL_CUTOFF=0.50 -> missing=1, avg_entries=1.86
REL_CUTOFF=0.60 -> missing=1, avg_entries=1.59
REL_CUTOFF=0.70 -> missing=1, avg_entries=1.32
```

At `0.45` and `0.50`, Q13 (`"Which grind size should I use for French press, and how long do beans stay fresh?"`) drops `kb-001`, because `kb-001` scores 41% of `kb-008`. Raising `REL_CUTOFF` to `0.50` would save ~0.6 entries (~24 tokens), so if we want maximum token savings we could set `REL_CUTOFF = 0.50`?

## User
No, dropping a required KB entry on a compound question just to save 25–40 tokens (~₹0.0009) will cause a wrong answer. Keep `REL_CUTOFF = 0.35` — recall beats saving 40 tokens.

## Assistant
Updated `REL_CUTOFF = 0.35` in `retrieval.py`. Now let's test some unseen user inputs outside `questions.txt` with `improved.py --plan`:

```
$ python improved.py --plan "Hi"
route: fallback_no_kb_match | kb ids: []
I'm not sure about that one, and I don't want to guess...

$ python improved.py --plan "Thanks!"
route: fallback_no_kb_match | kb ids: []
I'm not sure about that one, and I don't want to guess...

$ python improved.py --plan "The courier says delivered but I did not receive my order"
route: llm | kb ids: ['kb-004', 'kb-017', 'kb-016']
```

## User
Good thing we probed outside the 15 questions! Two bugs right there:
1. `"Hi"` and `"Thanks!"` replied `"I'm not sure about that one"` because `fallback_no_kb_match` caught everything with zero KB hits.
2. `"did not receive my order"` didn't trigger `order_status_skip` because the regex only checked `received`, not `receive`!

## Assistant
Good catch on both:
1. In `routing.py`, I'll add `GREETING` / `THANKS` patterns anchored to the end of the message (`_END`) so standalone `"Hi"` / `"Namaste"` / `"Thanks!"` route to `smalltalk_skip` (zero tokens), while `"Hi, how do I make cold brew?"` still falls through to retrieval.
2. In `ORDER_STATUS_PATTERNS`, I'll replace `received` with `receiv\w*` so `"receive"` / `"receiving"` / `"received"` all match.
3. I'll add regression tests for both in `tests/test_routing.py`.

```
[Edit] routing.py
[Edit] improved.py
[Edit] tests/test_routing.py
[Edit] tests/test_retrieval.py
[Run] python -m unittest -v
Ran 39 tests in 0.38s — OK
[Run] python eval/check_routing.py
main: 15/15 pass | holdout: 14/14 pass
[Run] python eval/prompt_size_report.py
avg estimated input tokens: baseline 1198 | improved 182 (85% lower)
LLM calls: baseline 15/15 | improved 12/15
```

