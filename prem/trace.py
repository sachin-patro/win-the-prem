"""What a model sent back, kept for people reviewing a run.

trace.jsonl never feeds a decision, a replay or a score, so it can hold dates
and provider text that differ between otherwise identical runs.
"""

import json
from datetime import UTC, datetime

TRACE = "trace.jsonl"


def write(path, **event):
    at = datetime.now(UTC).isoformat(timespec="seconds")
    with path.open("a") as f:
        print(json.dumps(dict(at=at, **event), separators=(",", ":")), file=f)


def reply(data):
    """The answer and any readable reasoning in one chat completion.

    OpenRouter returns `reasoning`, and several local servers return
    `reasoning_content`. Encrypted reasoning has no readable text, so it is None.
    """
    choice = data["choices"][0]
    message = choice["message"]
    reasoning = message.get("reasoning") or message.get("reasoning_content")
    if not reasoning:
        details = message.get("reasoning_details")
        parts = [
            part.get("text") or part.get("summary")
            for part in (details if isinstance(details, list) else [])
            if isinstance(part, dict)
        ]
        reasoning = "\n\n".join(p for p in parts if isinstance(p, str))
    return dict(
        model=data.get("model"),
        finish_reason=choice.get("finish_reason"),
        reasoning=reasoning if reasoning and isinstance(reasoning, str) else None,
        answer=message.get("content"),
    )
