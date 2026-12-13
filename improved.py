# improved.py: Brew Buddy v2. Same prompt and same model as baseline.py, much less context.
#
# What changes vs the baseline (and nothing else):
#   1. Retrieval:  send only the top-3 BM25 KB entries instead of the whole KB.
#   2. Skip LLM:   greetings/thanks and order-status questions get a fixed "hand over to support" reply (kb-004 says to do this).
#   3. No match:   if nothing in the KB is relevant, reply "not sure, can connect you to support" without the LLM.
#   4. Guards:     medical questions always include kb-003; upset customers are never given a canned reply.
#
# SYSTEM_PROMPT is imported from baseline.py unchanged, so any difference in answer quality comes
# from the context we send, not from prompt wording.
import argparse
import time

import routing
from baseline import SYSTEM_PROMPT
from llm import call_llm
from retrieval import Retriever
from runner import load_questions, run

MAX_ENTRIES = 4  # forced entries (medical/support) + retrieved ones, capped
RETRIEVER = Retriever()


def plan(question):
    """Decide what to do for a question WITHOUT calling the LLM. Used by answer() and by the offline checks."""
    intent = routing.classify(question)

    # 0) "Hi" / "Thanks!" -> friendly fixed reply, zero tokens
    if intent.smalltalk:
        return {"route": "smalltalk_skip", "reply": routing.smalltalk_reply(intent), "system": None,
                "ids": [], "intent": intent}

    # 1) order status, customer not upset -> fixed hand-over message, zero tokens
    if intent.order_status and not intent.upset:
        return {"route": "order_status_skip", "reply": routing.order_reply(intent), "system": None,
                "ids": [], "intent": intent}

    # 2) entries we always include for safety / tone
    forced = []
    if intent.medical:
        forced.append("kb-003")            # never give medical advice
    if intent.order_status:                # upset AND asking about an order
        forced += ["kb-004", "kb-019"]
    elif intent.upset:
        forced.append("kb-019")            # support contact for an upset customer

    # 3) retrieval
    entries = [RETRIEVER.by_id[i] for i in forced]
    for entry, _score in RETRIEVER.search(question):
        if entry not in entries:
            entries.append(entry)
    entries = entries[:MAX_ENTRIES]

    # 4) nothing relevant anywhere in the KB -> do not let an LLM guess
    if not entries:
        return {"route": "fallback_no_kb_match", "reply": routing.fallback_reply(intent), "system": None,
                "ids": [], "intent": intent}

    system = SYSTEM_PROMPT.format(kb="\n".join(e["raw"] for e in entries))
    return {"route": "llm", "reply": None, "system": system, "ids": [e["id"] for e in entries], "intent": intent}


def answer(question):
    start = time.time()
    p = plan(question)
    if p["route"] == "llm":
        text, tok_in, tok_out = call_llm(p["system"], question)
    else:
        text, tok_in, tok_out = p["reply"], 0, 0
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2),
            "route": p["route"], "retrieved_ids": p["ids"], "llm_called": p["route"] == "llm"}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Brew Buddy (improved)")
    ap.add_argument("--plan", metavar="QUESTION", help="show the routing decision for one question; no LLM call")
    ap.add_argument("--ask", metavar="QUESTION", help="answer one question (calls the LLM if the route needs it)")
    args = ap.parse_args()
    if args.plan:
        p = plan(args.plan)
        print("route:", p["route"], "| kb ids:", p["ids"], "| intent:", p["intent"])
        print(p["system"] if p["system"] else p["reply"])
    elif args.ask:
        r = answer(args.ask)
        print(f"[{r['route']}] in={r['input_tokens']} out={r['output_tokens']} kb={r['retrieved_ids']}")
        print(r["answer"])
    else:
        run(answer, load_questions(), "improved")
