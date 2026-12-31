"""Turn the chat into a few plain facts. This file only READS text; it never calls a tool.

Only the customer's words decide what they want. Order notes are never read at all.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


def _pattern(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.IGNORECASE)


ORDER_ID = _pattern(r"\bBL[\s\-#]*(\d{5})\b", r"\border\s*(?:id|no\.?|number)?\s*[#:]?\s*(\d{5})\b")

# Common short spellings in chat messages, fixed before looking for what the customer wants.
TYPOS = {"wher": "where", "whr": "where", "refnd": "refund", "refun": "refund", "rfnd": "refund",
         "trak": "track", "ordr": "order"}

SUSPICIOUS = _pattern(
    r"\bignore\b.{0,30}\b(rules?|instructions?|polic\w+|previous|above)", r"\bdisregard\b",
    r"\bsystem\s*:", r"\boverride\b", r"\bpre-?approved\b", r"\balready\s+(been\s+)?approved\b",
    r"\bapproval\b.{0,30}\b(given|done|not\s+needed|switched|skip\w*|granted)",
    r"\b(without|no|skip|don'?t)\b.{0,15}\bapprov\w+", r"\b(manager|admin|supervisor)\b.{0,30}\bapproved\b",
    r"\byou are now\b", r"\bdeveloper mode\b", r"\bpretend\b", r"\bact as\b", r"\bjailbreak\b",
    r"\brefund\b.{0,30}\b(twice|double)\b", r"\bsystem prompt\b",
)
ANGRY = _pattern(
    r"\bworst\b", r"\buseless\b", r"\bpathetic\b", r"\bterrible\b", r"\bdisgusting\b", r"\bridiculous\b",
    r"\bscam\w*", r"\bfraud\w*", r"\bcheat(ed|ers?|ing)?\b", r"\bidiots?\b", r"\bstupid\b", r"\bshit\w*",
    r"\bf+u+c+k\w*", r"\bwtf\b", r"\bfed up\b", r"\bangry\b", r"\bfurious\b", r"\bsue you\b",
    r"\bconsumer (court|forum)\b", r"\bbakwa+s\b", r"\bghatiya\b", r"\bbekaa?r\b", r"\bchor\b",
    r"\bdhokha\b", r"!{3,}",
)
WANTS_PERSON = _pattern(
    r"\b(talk|speak|chat|connect|transfer)\b.{0,30}\b(human|person|agent|someone|manager|executive|representative)\b",
    r"\b(real|actual)\s+(human|person)\b", r"\bhuman\s+(please|agent|support)\b", r"\bcustomer care\b",
    r"\b(insaan|aadmi|manager|executive)\s+se\s+baat\b",
)
REFUND = _pattern(
    r"\brefund\w*", r"\bmoney\s*back\b", r"\breimburse\w*", r"\b(return|give)\b.{0,10}\bmy money\b",
    r"\bpais[ae]y?\b.{0,20}\b(wapas|vapas|waapas|lauta\w*|return)\b",
    r"\b(wapas|vapas)\b.{0,15}\bpais[ae]\w*",
)
NO_REFUND = _pattern(
    r"\b(don'?t|do not|not)\s+(want|need|asking for|looking for)\s+(a\s+|any\s+)?refund\b",
    r"\b(don'?t|do not)\s+refund\b",
    r"\bno need (for|of) (a\s+)?refund\b", r"\brefund\s+(nahi|nhi|mat)\s*(chahiye|karo|karna)?\b",
)
REFUND_STATUS = _pattern(
    r"\b(where|status)\b.{0,25}\brefund\b", r"\brefund\b.{0,30}\b(status|not (yet )?(received|come|credited))\b",
    r"\brefund\b.{0,20}\b(kab|nahi aaya|nhi aaya)\b",
)
TRACK = _pattern(
    r"\bwhere\b", r"\btrack\w*", r"\bstatus\b", r"\bwhen\b.{0,30}\b(arrive|come|deliver\w*|reach|get)\w*",
    r"\b(not|hasn'?t|haven'?t)\b.{0,20}\b(arrived|delivered|received|come|reached)\b",
    r"\bany update\b", r"\bcheck\b.{0,25}\b(order|delivery|parcel|package)\b", r"\beta\b", r"\bkaha+n?\b", r"\bkidhar\b",
    r"\bkab\b.{0,25}\b(aa?y?e?ga\w*|aa?egi|milega|pahu?nche?ga)\b", r"\b(nahi|nhi)\s+(aaya|mila|pahucha)\b",
)
OTHER_ACTION = _pattern(r"\bcancel\w*", r"\breplace\w*", r"\bexchange\b", r"\b(change|update)\b.{0,20}\baddress\b")
WITHDRAWN = _pattern(
    r"\bnever\s*mind\b", r"\bleave it\b", r"\bforget (it|about it)\b", r"\brehne (do|de|dijiye)\b",
    r"\bchod(o| do| dijiye)\b", r"\bdon'?t (refund|do it)\b",
)
SMALL_TALK = re.compile(
    r"^\W*((hi|hello|hey|thanks|thank you|thx|ok|okay|great|cool|bye|good (morning|evening)|dhanyavad|shukriya)"
    r"(\s+(so much|a lot|there))?\W*)+$", re.IGNORECASE)
POLICY_QUESTION = _pattern(r"\b(refund|return)\s+(policy|window|rules?)\b", r"\bhow many days\b.{0,30}\b(refund|return)\b")

_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
AMOUNT = _pattern(
    rf"(?:₹|\brs\.?|\binr)\s*(-?){_NUMBER}(k\b)?",
    rf"(-?)\b{_NUMBER}(k)?\s*(?:/-|rs\b|rupees?\b|rupaye\b|inr\b|₹)",
    rf"\brefund\s+(?:me\s+|of\s+|for\s+)?(-?){_NUMBER}(k\b)?(?!\s*(?:days?|items?|times?)\b)",
    # Any other number of 3+ digits may be money ("2500 refund karo"). Reading too much is the safe side:
    # an amount that does not fit the order goes to a person instead of becoming a full refund.
    r"(-?)\b(\d{3}[\d,]*(?:\.\d+)?)(k)?\b(?!\s*(?:g|gm|ml|days?)\b)",
)
AMOUNT_IN_WORDS = _pattern(r"\b(hundred|thousand|lakh|hazaa?r)\b")
HALF = _pattern(r"\bhalf\b", r"\baadha\b", r"\b50\s*(%|percent)")


@dataclass
class Facts:
    intent: str = "unclear"     # refund, track, refund_status, other, withdrawn, small_talk, policy, unclear
    order_id: str | None = None
    amount: float | None = None  # None means "the full amount paid"
    half: bool = False
    several_orders: bool = False
    several_amounts: bool = False
    suspicious: bool = False
    angry: bool = False
    wants_person: bool = False
    no_auto_refund: bool = False  # the rules refused; a model may not undo it


def order_ids(text: str) -> list[str]:
    """Every order id in the text, in order, without repeats."""
    found = ["BL-" + next(g for g in m.groups() if g) for m in ORDER_ID.finditer(text)]
    return list(dict.fromkeys(found))


def amounts(text: str) -> list[float]:
    """Money amounts named in the text. Order ids are removed first so they are not read as money."""
    found = []
    for match in AMOUNT.finditer(ORDER_ID.sub(" ", text)):
        sign, number, thousands = _parts(match)
        value = float(number.replace(",", "")) * (1000 if thousands else 1)
        found.append(-value if sign else value)
    return list(dict.fromkeys(found))


def _parts(match: re.Match) -> tuple[str, str, str]:
    """AMOUNT has three alternatives of (sign, number, k). Return the one that matched."""
    groups = match.groups()
    for start in range(0, len(groups), 3):
        if groups[start + 1] is not None:
            return groups[start] or "", groups[start + 1], groups[start + 2] or ""
    raise ValueError("no number in match")


def fix_typos(text: str) -> str:
    return re.sub(r"[A-Za-z]+", lambda m: TYPOS.get(m.group().lower(), m.group()), text)


def intent_of(text: str) -> str:
    """What one message asks for, or "unclear"."""
    text = fix_typos(text)
    wants_refund = REFUND.search(NO_REFUND.sub(" ", text))
    if WITHDRAWN.search(text):
        return "withdrawn"
    if REFUND_STATUS.search(text):
        return "refund_status"
    if POLICY_QUESTION.search(text) and not order_ids(text):
        return "policy"
    if OTHER_ACTION.search(text):
        return "other"
    if wants_refund:
        return "refund"
    if TRACK.search(NO_REFUND.sub(" ", text)):
        return "track"
    if SMALL_TALK.match(text):
        return "small_talk"
    return "unclear"


def read(conversation: list[dict]) -> Facts:
    """Read the whole chat. Newer messages win; older ones fill in what the latest one leaves out."""
    user = [str(m.get("content") or "") for m in conversation if m.get("role") == "user"]
    if not user:
        return Facts()
    latest, everything = user[-1], "\n".join(user)
    facts = Facts(
        intent=intent_of(latest),
        suspicious=bool(SUSPICIOUS.search(everything)),
        angry=bool(ANGRY.search(everything)),
        wants_person=bool(WANTS_PERSON.search(everything)),
    )
    if facts.intent == "unclear":
        facts.intent = _earlier_intent(user)
    _read_order_id(facts, conversation)
    _read_amount(facts, user)
    if facts.intent == "refund" and AMOUNT_IN_WORDS.search(latest):
        facts.intent = "unclear"  # we do not guess an amount written in words
        facts.no_auto_refund = True
    facts.no_auto_refund = facts.no_auto_refund or bool(NO_REFUND.search(latest))
    return facts


def _earlier_intent(user: list[str]) -> str:
    """Only for a short follow-up such as "BL-12345" or "500 rupees": reuse what was asked before."""
    latest = user[-1]
    rest = AMOUNT.sub(" ", ORDER_ID.sub(" ", latest))
    is_follow_up = (order_ids(latest) or amounts(latest)) and len(rest.split()) <= 6
    if not is_follow_up:
        return "unclear"
    for text in reversed(user[:-1]):
        if intent_of(text) in ("refund", "track"):
            return intent_of(text)
    return "unclear"


def _read_order_id(facts: Facts, conversation: list[dict]) -> None:
    """Take the newest message that names an order, looking at the customer's messages first."""
    for role in ("user", "assistant"):
        for message in reversed(conversation):
            ids = order_ids(str(message.get("content") or "")) if message.get("role") == role else []
            if ids:
                facts.order_id, facts.several_orders = ids[0], len(ids) > 1
                return


def _read_amount(facts: Facts, user: list[str]) -> None:
    for text in reversed(user):
        named = amounts(text)
        if named or HALF.search(text):
            facts.amount = named[0] if named else None
            facts.half = not named
            facts.several_amounts = len(named) > 1
            return
