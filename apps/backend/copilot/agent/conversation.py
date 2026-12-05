"""Conversations held in memory (CLI-09). Each keeps its evidence ledger, so ids stay valid for
follow-up questions, and a compact history: each earlier question with its final answer card
(not every raw tool result, which keeps follow-ups cheap)."""

import uuid
from dataclasses import dataclass, field
from typing import Any

from contracts import AnswerCard

from .ledger import Ledger

MAX_RUNS_KEPT = 10


@dataclass
class Conversation:
    id: str
    ledger: Ledger = field(default_factory=Ledger)
    runs: list[tuple[str, AnswerCard]] = field(default_factory=list)

    def history(self) -> list[dict[str, Any]]:
        """Earlier runs as user/assistant pairs; the cited ids remain valid in this conversation."""
        messages: list[dict[str, Any]] = []
        for question, card in self.runs[-MAX_RUNS_KEPT:]:
            messages.append({"role": "user", "content": question})
            messages.append(
                {
                    "role": "assistant",
                    "content": "My answer to that (its evidence ids remain citable in this "
                    f"conversation): {card.model_dump_json()}",
                }
            )
        return messages

    def add_run(self, question: str, card: AnswerCard) -> None:
        self.runs.append((question, card))


class ConversationStore:
    def __init__(self) -> None:
        self._items: dict[str, Conversation] = {}

    def create(self) -> Conversation:
        conv = Conversation(uuid.uuid4().hex)
        self._items[conv.id] = conv
        return conv

    def get(self, conversation_id: str) -> Conversation | None:
        return self._items.get(conversation_id)
