# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
#
# This is the assignment's starter code. Deliberately NOT optimised: improved.py is
# compared against it. The only changes from the starter are:
#   1. call_llm is plugged in via llm.py (provider chosen in .env)
#   2. paths are relative to this file, so it runs from any folder
#   3. the run loop lives in runner.py (shared with improved.py so both are measured the same way)
import glob
import os
import time

from llm import call_llm  # noqa: F401  (re-exported so `baseline.call_llm` exists, as in the starter)
from runner import load_questions, run

HERE = os.path.dirname(os.path.abspath(__file__))


def load_kb():
    text = ""
    for path in sorted(glob.glob(os.path.join(HERE, "kb", "*"))):
        text += open(path, encoding="utf-8").read() + "\n"
    return text


SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew
coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you
are not sure and offer to connect the customer to the support team.
Never give medical advice.
KNOWLEDGE BASE:
{kb}
"""


def answer(question):
    kb = load_kb()
    start = time.time()
    text, tok_in, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb), question)
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2)}


if __name__ == "__main__":
    run(answer, load_questions(), "baseline")
