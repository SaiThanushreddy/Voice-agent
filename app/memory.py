import threading
from collections import deque
from app.models import ConversationTurn


class ConversationMemory:
    def __init__(self, max_turns: int = 5):
        self._lock = threading.Lock()
        self._turns: deque[tuple[ConversationTurn, ConversationTurn | None]] = deque(maxlen=max_turns)
        self._pending_user: ConversationTurn | None = None

    def add(self, role: str, content: str) -> None:
        with self._lock:
            if role == "user":
                self._pending_user = ConversationTurn(role=role, content=content)
            elif role == "assistant":
                if self._pending_user is not None:
                    self._turns.append((self._pending_user, ConversationTurn(role=role, content=content)))
                    self._pending_user = None
                else:
                    dummy = ConversationTurn(role="user", content="(previous response)")
                    self._turns.append((dummy, ConversationTurn(role=role, content=content)))

    def add_user(self, content: str) -> None:
        self.add("user", content)

    def add_assistant(self, content: str) -> None:
        self.add("assistant", content)

    def get_context(self) -> list[dict[str, str]]:
        with self._lock:
            messages = []
            for user_turn, assistant_turn in self._turns:
                messages.append({"role": user_turn.role, "content": user_turn.content})
                if assistant_turn is not None:
                    messages.append({"role": assistant_turn.role, "content": assistant_turn.content})
            return messages

    def get_context_string(self) -> str:
        with self._lock:
            if not self._turns:
                return "(No previous conversation.)"
            lines = []
            for user_turn, assistant_turn in self._turns:
                lines.append(f"User: {user_turn.content}")
                if assistant_turn is not None:
                    lines.append(f"Assistant: {assistant_turn.content}")
            return "\n".join(lines)

    def clear(self) -> None:
        with self._lock:
            self._turns.clear()
            self._pending_user = None

    @property
    def turn_count(self) -> int:
        return len(self._turns)

    @property
    def has_context(self) -> bool:
        return len(self._turns) > 0
