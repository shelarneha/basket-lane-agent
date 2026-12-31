"""The refund policy, as plain code. No model and no customer text can change these checks."""
from __future__ import annotations

from datetime import date


def is_own_order(order: dict, customer: str) -> bool:
    return "error" not in order and str(order.get("customer_email", "")).strip().lower() == customer


def why_not_refundable(order: dict, amount: float, policy: dict) -> str | None:
    """The first policy rule this refund breaks, or None when it is allowed."""
    if order.get("status") != "delivered" or not order.get("delivered_date"):
        return f"order is not delivered (status: {order.get('status')})"
    age = (date.fromisoformat(policy["today"]) - date.fromisoformat(order["delivered_date"])).days
    if age > policy["refund_days"]:
        return f"delivered {age} days ago, the window is {policy['refund_days']} days"
    if not amount > 0:
        return "amount is not more than zero"
    if amount > order["amount_paid"]:
        return f"amount {amount:g} is more than the {order['amount_paid']} paid"
    if amount > policy["manager_limit"]:
        return f"amount {amount:g} is above the manager limit of {policy['manager_limit']}"
    return None
