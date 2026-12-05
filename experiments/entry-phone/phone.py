"""Executable specification for the local Entry call scene."""
from dataclasses import dataclass, field
from runpy import run_path
from pathlib import Path

CONTACTS = run_path(str(Path(__file__).parents[1] / "entry-communications" / "contacts.py"))["CONTACTS"]
HISTORY_LIMIT = 30
RING_SECONDS = 30


@dataclass
class Phone:
    contacts: dict[str, str] = field(default_factory=lambda: {key: item["dial"] for key, item in CONTACTS.items()})
    state: str = "idle"
    peer: str = ""
    digits: str = ""
    connected_at: int | None = None
    history: list[tuple[str, str, str, int]] = field(default_factory=list)
    direction: str = ""
    deadline: int | None = None
    feedback: str = ""

    @property
    def ringtone(self):
        return self.state == "incoming"

    def digit(self, key):
        if self.state == "idle" and len(key) == 1 and key in "0123456789" and len(self.digits) < 12:
            self.digits += key
            self.feedback = ""

    def backspace(self):
        if self.state == "idle":
            self.digits = self.digits[:-1]
            self.feedback = ""

    def clear(self):
        if self.state == "idle":
            self.digits = ""
            self.feedback = ""

    def ring(self, peer, now=0, *, incoming=False):
        if self.state != "idle" or peer not in self.contacts:
            return False
        self.peer = peer
        self.direction = "incoming" if incoming else "outgoing"
        self.state = self.direction
        self.digits = ""
        self.feedback = ""
        self.deadline = now + RING_SECONDS
        return True

    def dial(self, now=0):
        if self.state != "idle":
            return False
        peer = next((key for key, number in self.contacts.items() if number == self.digits), None)
        if peer is None:
            self.feedback = "unknown"
            return False
        return self.ring(peer, now)

    def answer(self, now):
        return self._connect("incoming", now)

    def peer_answer(self, now):
        return self._connect("outgoing", now)

    def _connect(self, direction, now):
        if self.tick(now) or self.state != direction:
            return False
        self.state = "connected"
        self.connected_at = now
        self.deadline = None
        return True

    def tick(self, now):
        if self.deadline is None or now < self.deadline:
            return False
        self._finish("missed" if self.state == "incoming" else "timeout", now)
        return True

    def elapsed(self, now):
        return max(0, now - self.connected_at) if self.connected_at is not None else 0

    def end(self, now):
        outcomes = {"incoming": "declined", "outgoing": "cancelled", "connected": "ended"}
        if self.state not in outcomes:
            return False
        if self.tick(now):
            return True
        self._finish(outcomes[self.state], now)
        return True

    def leave_scene(self, now):
        self.end(now)
        self.clear()

    def _finish(self, outcome, now):
        self.history.append((self.peer, self.direction, outcome, self.elapsed(now)))
        del self.history[:-HISTORY_LIMIT]
        self.state, self.peer, self.direction, self.connected_at, self.deadline = "idle", "", "", None, None
