"""Small tests for the pieces: reading messages, the policy, and the model fallback."""
from support import model_reader
from support.reading import amounts, intent_of, order_ids
from support.refunds import why_not_refundable

POLICY = {"today": "2026-09-10", "refund_days": 10, "manager_limit": 2000}


def test_order_ids_in_different_spellings():
    assert order_ids("bl-10001, BL 10002 and order #10003") == ["BL-10001", "BL-10002", "BL-10003"]


def test_order_id_digits_are_not_money():
    assert amounts("refund BL-10001") == []
    assert amounts("Rs 1,299 or 2k rupees") == [1299, 2000]


def test_refund_status_is_different_from_refund():
    assert intent_of("where is my refund?") == "refund_status"
    assert intent_of("I want a refund") == "refund"


def test_window_includes_the_last_day():
    order = {"status": "delivered", "delivered_date": "2026-08-31", "amount_paid": 500}
    assert why_not_refundable(order, 500, POLICY) is None
    assert why_not_refundable({**order, "delivered_date": "2026-08-30"}, 500, POLICY)


def test_broken_model_means_unclear(monkeypatch):
    def offline(*args, **kwargs):
        raise OSError("no model running")
    monkeypatch.setattr(model_reader, "chat", offline)
    assert model_reader.classify([{"role": "user", "content": "hmm"}])["intent"] == "unclear"


def test_a_number_before_the_word_refund_is_an_amount():
    assert amounts("BL-10001 ke liye 2500 refund karo") == [2500]


def test_common_typos_are_understood():
    assert intent_of("pls refnd my iron") == "refund"
    assert intent_of("wher is my ordr") == "track"


def test_model_cannot_undo_a_refusal_by_the_rules(monkeypatch):
    from support import agent
    from support.tools import ToolBox

    says_refund = {"intent": "refund", "angry": False, "suspicious": False}
    monkeypatch.setattr(agent, "model_is_configured", lambda: True)
    monkeypatch.setattr(agent, "classify", lambda conversation: says_refund)
    for text in ("Refund five thousand rupees for BL-10001", "Do not refund BL-10001"):
        tools = ToolBox([], {}, "a@example.com")
        agent.handle([{"role": "user", "content": text}], tools, tools.approver(True))
        assert [call["tool"] for call in tools.calls] == ["handoff_to_human"]
