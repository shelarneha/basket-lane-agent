# Basket Lane support agent (AZ4C Campus Challenge, Level 5)

An agent that tracks orders, asks a person before any refund, and hands risky or unclear cases to the team.

## Run it

```bash
python data/generate.py --me your.email@example.com   # the invitation email
pip install -r requirements.txt
python -m pytest
python evaluate.py                                     # score on tests/my_conversations.json
```

It needs no model. To also use one for unclear messages (any OpenAI-compatible endpoint):

```bash
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b
python evaluate.py          # prints "rules only" and "rules + model"
```

`AGENT_USE_LLM=0` switches the model off.

## How it works

| File | Job |
| --- | --- |
| `support/reading.py` | Turns the chat into facts: intent, order id, amount, angry, suspicious |
| `support/refunds.py` | Ownership and refund policy checks |
| `support/model_reader.py` | Optional: a model labels a message the rules could not read |
| `support/agent.py` | Decides what to do and calls the tools |

Design choice: **code decides when money moves.** A refund needs the customer's own order, every policy rule
and a "yes" from `approve()`. The model only returns a label. Order notes are never read, so instructions
hidden in them have no effect.

## What was hard

- Telling apart "I want a refund", "where is my refund?" and "do not refund".
- Adding a model made one case worse: it undid a handoff chosen by the rules. Code now blocks that.
- Amounts: "2500 refund karo" was first read as no amount, which offered a full refund instead of handing off.

## What I would improve

- Understand paraphrases and Hindi script; the rules only know the words listed in them.
- Tell a question ("is this eligible?") from a request.
- Ask "which order?" instead of handing off when the order id is missing.

## How AI tools were used

Claude wrote the first version of the code, tests and research note, and a second AI agent wrote a blind set of
60 conversations to check it. I ran the tests on my own data and compared rules only with rules + gemini-3.8-flash.
That run showed the override bug above; Claude wrote the fix, and I applied and re-tested it.
