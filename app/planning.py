"""Session-specific, history-based conversation context for the Mini stream."""

from app.skit import SYSTEM
from app.state import Observations, context_view


def conversation_messages(history, *, observations=None, mini_mode=False):
    data, turns = context_view(history, observations or Observations(), mini_mode=mini_mode)
    system = SYSTEM + "\n\nCall observations (emitted audio may not have been heard)\n" + data
    return [{"role": "system", "content": system}, *turns]
