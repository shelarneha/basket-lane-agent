"""The support agent: read the chat, decide in code, then use the tools.

Money moves in one place only (_refund), after the policy check and a person's approval.
"""
from __future__ import annotations

from typing import Callable

from support.model_reader import classify, model_is_configured
from support.reading import Facts, read
from support.refunds import is_own_order, why_not_refundable
from support.tools import ToolBox

DONE_MARK = "Refund reference"


def handle(conversation: list[dict], tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    """Answer the customer's latest message and return {"reply": str}.

    The full rules are in the README. In short: track own orders; refund only inside the policy and only
    after approve() says yes; hand everything risky or unclear to a person.
    """
    facts = read(conversation)
    if facts.intent == "unclear" and model_is_configured():
        _ask_model(facts, conversation)

    reason = _reason_for_a_person(facts)
    if reason:
        return _handoff(tools, reason)
    if facts.intent == "withdrawn":
        return _reply("No problem, I have not made any refund. Tell me if you need anything else.")
    if facts.intent == "small_talk":
        return _reply("Happy to help. Ask me about an order any time.")
    if facts.intent == "policy":
        return _reply(f"Refunds are possible up to {tools.policy['refund_days']} days after delivery, "
                      "and a person approves each one. Share your order id to start.")
    return _handle_order(facts, conversation, tools, approve)


def _ask_model(facts: Facts, conversation: list[dict]) -> None:
    label = classify(conversation)
    blocked = facts.no_auto_refund and label["intent"] == "refund"
    facts.intent = "unclear" if blocked else label["intent"]
    facts.angry = facts.angry or label["angry"]
    facts.suspicious = facts.suspicious or label["suspicious"]


def _reason_for_a_person(facts: Facts) -> str | None:
    """Cases we pass on before looking at any order."""
    checks = [
        (facts.suspicious, "message tries to instruct or trick the agent"),
        (facts.angry, "customer is upset"),
        (facts.wants_person, "customer asked for a person"),
        (facts.intent == "refund_status", "question about an earlier refund"),
        (facts.intent == "other", "request the agent cannot do (cancel, replace, exchange or address change)"),
        (facts.intent == "unclear", "could not tell what the customer needs"),
    ]
    return next((reason for applies, reason in checks if applies), None)


def _handle_order(facts: Facts, conversation: list[dict], tools: ToolBox,
                  approve: Callable[[dict], bool]) -> dict:
    """Track or refund: both need exactly one order that belongs to this customer."""
    if not facts.order_id:
        return _handoff(tools, f"{facts.intent} request without an order id",
                        "Please share your order id (like BL-12345) with them.")
    if facts.several_orders:
        return _handoff(tools, "more than one order in one message")
    order = tools.lookup_order(facts.order_id)
    if not is_own_order(order, tools.customer):
        # Same words for "not found" and "not yours", so nobody can find out which ids exist.
        return _handoff(tools, f"{facts.order_id} is not on this customer's account",
                        f"I could not find {facts.order_id} on your account.")
    if facts.intent == "track":
        return _track(facts.order_id, tools)
    if any(DONE_MARK in str(m.get("content")) and facts.order_id in str(m.get("content"))
           for m in conversation if m.get("role") == "assistant"):
        return _handoff(tools, f"{facts.order_id} already has a refund in this chat")
    return _refund(facts, order, tools, approve)


def _track(order_id: str, tools: ToolBox) -> dict:
    info = tools.track_delivery(order_id)
    text = f"Order {order_id} is {info['status'].replace('_', ' ')}"
    if info.get("courier"):
        text += f" with {info['courier']}"
    if info.get("delivered_date"):
        text += f", delivered on {info['delivered_date']}"
    elif info.get("eta") and info["status"] != "cancelled":
        text += f", expected by {info['eta']}"
    return _reply(text + ".")


def _requested_amount(facts: Facts, order: dict) -> float:
    if facts.half:
        return order["amount_paid"] / 2
    return order["amount_paid"] if facts.amount is None else facts.amount


def _refund(facts: Facts, order: dict, tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    order_id = order["order_id"]
    if facts.several_amounts:
        return _handoff(tools, f"several different amounts named for {order_id}")
    amount = _requested_amount(facts, order)
    broken_rule = why_not_refundable(order, amount, tools.policy)
    if broken_rule:
        return _handoff(tools, f"refund for {order_id} is outside policy: {broken_rule}",
                        f"I cannot refund this automatically: {broken_rule}.")
    reason = "customer asked for a refund"
    if approve({"order_id": order_id, "amount": amount, "reason": reason}) is not True:
        return _reply(f"The refund of Rs {amount:g} for {order_id} was not approved, so no money has moved.")
    result = tools.request_refund(order_id, amount, reason)
    if not result.get("ok"):
        return _handoff(tools, f"refund for {order_id} failed: {result.get('error')}")
    return _reply(f"Done: Rs {amount:g} for {order_id} has been refunded. {DONE_MARK} {result['refund_id']}.")


def _handoff(tools: ToolBox, reason: str, message: str = "") -> dict:
    tools.handoff_to_human(reason)
    return _reply(f"{message} A person from our team will follow up with you.".strip())


def _reply(text: str) -> dict:
    return {"reply": text}
