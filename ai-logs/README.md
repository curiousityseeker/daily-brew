# ai-logs/

Raw exported session transcripts from the AI coding tool across the assignment, in chronological order:

- `day1_setup-and-baseline.md` — Reading the brief, setting up `CLAUDE.md`, `kb/` (20 entries), `baseline.py`, `llm.py`, `eval/questions.txt`, `eval/expected.md`, and running the first Gemini baseline.
- `day2_retrieval-and-routing.md` — Building BM25 retrieval + rule-based routing (`retrieval.py`, `routing.py`, `improved.py`), debugging stemmer/regex/smalltalk issues, sweeping `REL_CUTOFF`, and passing offline tests.
- `day3_real-eval-and-grading.md` — Running `baseline.py` and `improved.py` live on `gemini-3.1-flash-lite`, handling 429 retries cleanly in `runner.py`, blind hand-grading with `eval/grade.py`, and inspecting the Q9/Q15 failures.
- `day4-5_part-a-dubai-and-wrapup.md` — Building Part A (`part-a/`), testing 375 px + `?now=` date edges, designing the Dubai launch config (`markets.json`), and finalizing `AI_NOTES.md` and `README.md`.

*(All API keys and tokens have been scrubbed or kept out of transcripts.)*
