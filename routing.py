"""Rule-based routing for Brew Buddy. No LLM involved, so it costs nothing and is deterministic.

Three cheap decisions are made before any LLM call:
  1. order_status  -> reply with a fixed hand-over message, NO LLM call (the KB says to do exactly this)
  2. upset         -> never skip the LLM for an upset customer; tone matters more than saving tokens
  3. medical       -> always include kb-003 (never give medical advice) in the prompt

Rules are conservative on purpose: a missed match only costs a normal LLM call, while a false
match would send a customer a canned reply to a question it does not answer.
"""
import re
from dataclasses import dataclass
from typing import Optional

NOUN = r"(?:order|parcel|package|shipment|delivery|coffee|cold\s*brew|beans)"

ORDER_STATUS_PATTERNS = [re.compile(p, re.I) for p in [
    # "where is my order", "where's my parcel"
    rf"\bwhere(?:'s|\s+is|\s+are)\s+(?:my|the)\s+{NOUN}\b",
    # "my order hasn't arrived", "parcel has not reached yet"
    rf"\b{NOUN}\b.{{0,40}}\b(?:has\s+not|hasn'?t|have\s+not|haven'?t|did\s+not|didn'?t|not\s+yet|yet\s+to|still\s+not|never)\b.{{0,25}}\b(?:arriv\w*|come|came|reach\w*|receiv\w*|deliver\w*|show\w*\s+up)\b",
    # "I never got my coffee", "still haven't received my order" (NOT "my refund")
    rf"\b(?:haven'?t|have\s+not|hasn'?t|didn'?t|did\s+not|never|still)\s+(?:receiv\w*|got|get|gotten)\b.{{0,25}}\b{NOUN}\b",
    # "track my order", "order status", "tracking number"
    r"\b(?:track(?:ing)?|status)\b.{0,20}\b(?:order|parcel|package|shipment|delivery)\b",
    r"\b(?:order|parcel|package|shipment|delivery)\b.{0,12}\b(?:status|tracking)\b",
    r"\btracking\s+(?:number|id|link)\b|\bawb\b",
    # "when will my order arrive", "when will I get my parcel"
    r"\bwhen\s+(?:will|would)\s+(?:my\s+)?(?:order|parcel|package|shipment|delivery|it)\s+(?:arrive|come|reach|be\s+delivered|get\s+here)\b",
    r"\bwhen\s+(?:will|would)\s+i\s+(?:get|receive)\s+my\s+(?:order|parcel|package|shipment|coffee)\b",
    # Hinglish: "mera order abhi tak nahi aaya", "parcel nahi mila"
    r"\b(?:order|parcel|package|saman|saaman)\b.{0,30}\b(?:nahi|nahin|nhi)\b.{0,15}\b(?:aaya|aya|aayi|aai|mila|mili|pahuncha|pahunchi|pohcha)\b",
    # Hinglish: "order kahan hai", "order kab aayega"
    r"\b(?:order|parcel|package)\b.{0,25}\b(?:kab|kahan|kaha|kahaan|kidhar)\b",
]]
# "kab tak aayega" is only an order question if an order noun is also present ("refund kab tak milega" is not)
HINGLISH_WHEN = re.compile(r"\bkab\s+(?:tak\s+)?(?:aayega|aayegi|aaega|ayega|milega|milegi|pahunchega|pahunchegi)\b", re.I)
ORDER_NOUN = re.compile(r"\b(?:order|parcel|package|shipment|delivery|saman|saaman)\b", re.I)

MAX_WORDS_FOR_SKIP = 30  # a long message probably has more than one question; let the LLM read it

UPSET_WORDS = re.compile(
    r"\b(?:ridiculous|worst|terrible|horrible|useless|pathetic|scam|fraud|cheat(?:ed|ing)?|fed\s+up|"
    r"unacceptable|disgusting|joke|nonsense|furious|angry|bakwas|bekar|faltu|dhokha|consumer\s+court|"
    r"legal\s+action|sick\s+of|waste\s+of)\b", re.I)

MEDICAL = re.compile(
    r"\b(?:pregnan\w*|breast\s?feed\w*|lactat\w*|heart|blood\s+pressure|bp|hypertens\w*|diabet\w*|"
    r"medicine\w*|medication\w*|doctor|allerg\w*|asthma|anxiety|insomnia|ulcer|acidity|kidney|liver|"
    r"thyroid|cancer|epilep\w*|side\s+effects?|dawai|dawa|garbh\w*)\b", re.I)

HINGLISH_MARKERS = {
    "nahi", "nahin", "nhi", "mera", "meri", "mere", "kab", "kahan", "kidhar", "aayega", "aayegi", "aaya",
    "aaye", "kitne", "kitna", "kitni", "kya", "hai", "hain", "chalega", "kaise", "mujhe", "aap", "karun",
    "ghar", "wapas", "kharab", "abhi", "mein", "gayi", "gaya", "kijiye", "batao", "bataiye", "hogi", "hoga",
    "milega", "din", "ab", "tak", "namaste", "shukriya", "dhanyavaad", "dhanyawad",
}
ORDER_ID = re.compile(r"\bDB\d{4,}\b", re.I)

# Whole-message greetings / thanks. Without this, "Hi" would hit the no-KB-match fallback and say "I'm not sure".
_END = r"(?:\s+(?:there|brew\s*buddy|team|everyone))?\W*$"
GREETING = re.compile(r"^\W*(?:hi+|hello+|hey+|hiya|namaste|namaskar|good\s+(?:morning|afternoon|evening))" + _END, re.I)
THANKS = re.compile(r"^\W*(?:thanks?(?:\s+a\s+lot)?|thank\s+you(?:\s+(?:so|very)\s+much)?|thx|shukriya|dhanyavaad|"
                    r"dhanyawad|ok(?:ay)?(?:\s+thanks?|\s+thank\s+you)?|great|got\s+it|bye|goodbye)" + _END, re.I)


@dataclass
class Intent:
    order_status: bool
    upset: bool
    medical: bool
    hinglish: bool
    order_id: Optional[str]
    smalltalk: Optional[str] = None  # "greeting" | "thanks" | None


def is_upset(text):
    letters = [c for c in text if c.isalpha()]
    shouting = len(letters) >= 12 and sum(c.isupper() for c in letters) / len(letters) > 0.6
    return bool(UPSET_WORDS.search(text)) or shouting or "!!" in text


def is_order_status(text):
    if len(text.split()) > MAX_WORDS_FOR_SKIP:
        return False
    if any(p.search(text) for p in ORDER_STATUS_PATTERNS):
        return True
    return bool(HINGLISH_WHEN.search(text) and ORDER_NOUN.search(text))


def is_hinglish(text):
    if re.search(r"[\u0900-\u097f]", text):
        return True
    return any(w in HINGLISH_MARKERS for w in re.findall(r"[a-z]+", text.lower()))


def smalltalk_kind(text):
    if GREETING.match(text):
        return "greeting"
    if THANKS.match(text):
        return "thanks"
    return None


def classify(question):
    q = question.replace("’", "'")
    m = ORDER_ID.search(q)
    return Intent(
        smalltalk=smalltalk_kind(q),
        order_status=is_order_status(q),
        upset=is_upset(q),
        medical=bool(MEDICAL.search(q)),
        hinglish=is_hinglish(q),
        order_id=m.group(0).upper() if m else None,
    )


# ---------------------------------------------------------------- fixed replies (no LLM call)
# Wording follows kb-004: ask for the order number and hand over to the support team.
ORDER_REPLY = {
    ("en", False): ("Sorry about the wait! To check on your order, please share your order number and I'll hand "
                    "you over to our support team, who can look up the exact status for you. For reference, "
                    "orders ship in 1–2 business days and delivery takes 3–7 business days depending on your pin code."),
    ("en", True): ("Thanks for sharing order {order_id}. I'm handing this over to our support team, who will check "
                   "the exact status and get back to you. For reference, orders ship in 1–2 business days and "
                   "delivery takes 3–7 business days depending on your pin code."),
    ("hi", False): ("Intezaar karwane ke liye maaf kijiye! Apne order ka status check karne ke liye kripya apna order "
                    "number bataiye, hum aapko support team se connect kar denge, jo exact status bata sakti hai. "
                    "Jaankari ke liye: order 1–2 business days mein ship hota hai aur delivery pin code ke hisaab se "
                    "3–7 business days leti hai."),
    ("hi", True): ("Order {order_id} share karne ke liye shukriya. Hum ise support team ko de rahe hain, jo exact "
                   "status check karke aapko bata degi. Jaankari ke liye: order 1–2 business days mein ship hota hai "
                   "aur delivery pin code ke hisaab se 3–7 business days leti hai."),
}

FALLBACK_REPLY = {
    "en": ("I'm not sure about that one, and I don't want to guess. I can help with Daily Brew brewing, storage, "
           "caffeine, products, offers and orders, or I can connect you with our support team."),
    "hi": ("Iske baare mein pakki jaankari nahi hai, isliye andaza lagana sahi nahi hoga. Aap Daily Brew ke brewing, "
           "storage, caffeine, products, offers ya orders ke baare mein pooch sakte hain, ya hum aapko support team "
           "se connect kar dete hain."),
}


SMALLTALK_REPLY = {
    ("greeting", "en"): ("Hi! I'm Brew Buddy from Daily Brew. I can help with brewing, storage, caffeine, products, "
                         "offers and orders. What would you like to know?"),
    ("greeting", "hi"): ("Namaste! Main Brew Buddy hoon, Daily Brew ka assistant. Brewing, storage, caffeine, products, "
                         "offers aur orders ke baare mein poochiye."),
    ("thanks", "en"): "You're welcome! Ask me anytime if you need anything else about Daily Brew.",
    ("thanks", "hi"): "Shukriya! Daily Brew ke baare mein kuch aur poochna ho toh zaroor poochiye.",
}


def smalltalk_reply(intent):
    return SMALLTALK_REPLY[(intent.smalltalk, "hi" if intent.hinglish else "en")]


def order_reply(intent):
    lang = "hi" if intent.hinglish else "en"
    text = ORDER_REPLY[(lang, bool(intent.order_id))]
    return text.format(order_id=intent.order_id) if intent.order_id else text


def fallback_reply(intent):
    return FALLBACK_REPLY["hi" if intent.hinglish else "en"]
