"""Retrieval for Brew Buddy: BM25 over the knowledge base, no external dependencies.

Why BM25 (and not embeddings)? The KB is small and keyword-heavy, BM25 is free, instant,
deterministic and easy to debug, and an embeddings API call would add cost and latency
to every question. Its weakness is vocabulary mismatch (e.g. Hinglish "kitne din chalega"
vs "how long does it last"). We handle that with per-entry aliases in kb_aliases.json,
which are used ONLY for search and are never sent to the LLM.
"""
import glob
import json
import math
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
KB_DIR = os.path.join(HERE, "kb")
ALIASES_PATH = os.path.join(HERE, "kb_aliases.json")

# ---- tuning knobs (see README for how they were chosen) ----
TOP_K = 3            # max KB entries sent to the LLM
MIN_SCORE = 1.0      # below this, nothing is "relevant"; we skip the LLM and hand over to support
REL_CUTOFF = 0.35    # drop entries scoring below 35% of the best hit (saves tokens on weak 2nd/3rd hits)

STOPWORDS = set("""
a an the is are was were be been am do does did can could i my me you your yours we our us it its
of to in on at for with and or if how what when where who which whom why this that these those there
any will would should have has had so than then as by from about much many please okay ok get got
also just up out into not no now right today every still ago during
hai hain ho hota hoti hote hoga hogi hoon tha thi ka ki ke ko se mein par pe kya kyun aur ya ek
mujhe mujhko mera meri mere aap aapka aapki hum kar kare karo karna karun kaise kitna kitne kitni
bhi toh abhi ab tak kab
""".split())

TOKEN_RE = re.compile(r"[a-z0-9\u0900-\u097f]+")


def stem(tok):
    """Very small suffix stripper, applied identically to documents and queries.
    It only has to be consistent (bottles/bottle, arrived/arrive), not linguistically perfect."""
    if len(tok) <= 3 or tok.isdigit():
        return tok
    if tok.endswith("ies") and len(tok) > 4:
        tok = tok[:-3] + "y"
    elif tok.endswith("ing") and len(tok) > 5:
        tok = tok[:-3]
    elif tok.endswith("ed") and len(tok) > 4:
        tok = tok[:-2]
    elif tok.endswith("s") and not tok.endswith("ss"):
        tok = tok[:-1]
    if tok.endswith("e") and len(tok) > 4:
        tok = tok[:-1]
    return tok


def tokenize(text):
    text = text.lower().replace("₹", " rs ")
    out = []
    for t in TOKEN_RE.findall(text):
        if t in STOPWORDS or (len(t) == 1 and not t.isdigit()):
            continue
        out.append(stem(t))
    return out


# ---------------------------------------------------------------- knowledge base
def parse_entry(raw):
    """KB file format: 'id: ...', 'topic: ...', 'text: ...' (text may continue on later lines)."""
    entry, current = {"raw": raw.strip() + "\n"}, None
    for line in raw.splitlines():
        m = re.match(r"^(id|topic|text):\s*(.*)$", line)
        if m:
            current = m.group(1)
            entry[current] = m.group(2).strip()
        elif current == "text" and line.strip():
            entry["text"] += " " + line.strip()
    missing = {"id", "topic", "text"} - entry.keys()
    if missing:
        raise ValueError(f"KB entry is missing {sorted(missing)}: {raw[:60]!r}")
    return entry


def load_entries(kb_dir=KB_DIR):
    entries = []
    for path in sorted(glob.glob(os.path.join(kb_dir, "*"))):
        with open(path, encoding="utf-8") as f:
            entries.append(parse_entry(f.read()))
    return entries


def load_aliases(path=ALIASES_PATH):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- BM25
class BM25:
    """Okapi BM25 with the non-negative idf variant: idf = ln(1 + (N - n + 0.5) / (n + 0.5))."""

    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.n_docs = len(docs)
        self.doc_len = [len(d) for d in docs]
        self.avgdl = sum(self.doc_len) / max(1, self.n_docs)
        self.tf = [Counter(d) for d in docs]
        df = Counter()
        for d in docs:
            df.update(set(d))
        self.idf = {t: math.log(1 + (self.n_docs - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def scores(self, query_tokens):
        out = [0.0] * self.n_docs
        for term in set(query_tokens):  # set: a repeated query word must not count twice
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(term, 0)
                if f:
                    norm = f + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl)
                    out[i] += idf * f * (self.k1 + 1) / norm
        return out


class Retriever:
    def __init__(self, entries=None, aliases=None):
        self.entries = entries if entries is not None else load_entries()
        self.aliases = aliases if aliases is not None else load_aliases()
        known = {e["id"] for e in self.entries}
        unknown = set(self.aliases) - known
        if unknown:
            raise ValueError(f"kb_aliases.json refers to unknown KB ids: {sorted(unknown)}")
        self.by_id = {e["id"]: e for e in self.entries}
        docs = []
        for e in self.entries:
            searchable = " ".join([e["topic"], e["text"], *self.aliases.get(e["id"], [])])
            docs.append(tokenize(searchable))
        self.index = BM25(docs)

    def search(self, query, k=TOP_K, min_score=MIN_SCORE, rel_cutoff=REL_CUTOFF):
        """Return [(entry, score), ...] best first. Empty list = nothing relevant in the KB."""
        scores = self.index.scores(tokenize(query))
        ranked = sorted(zip(self.entries, scores), key=lambda p: p[1], reverse=True)
        if not ranked or ranked[0][1] < min_score:
            return []
        best = ranked[0][1]
        return [(e, s) for e, s in ranked[:k] if s >= min_score and s >= rel_cutoff * best]
