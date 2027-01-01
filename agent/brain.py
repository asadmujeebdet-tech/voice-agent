"""Conversation manager helpers for fast routing and dialogue follow-ups."""

from .dialogue import Dialogue
from .query.spec import QuerySpec


class ConversationManager:
    def __init__(self):
        self.dialogue = Dialogue()

    def patch(self, session, patch):
        state = self.dialogue.state(session)
        state.slots.update(patch)
        return dict(state.slots)

    def patch_query(self, previous, patch):
        data = previous.model_dump() if isinstance(previous, QuerySpec) else dict(previous or {})
        data.update(patch)
        return data
