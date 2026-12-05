"""Executable specification for the local Entry call scene."""
from dataclasses import dataclass, field


@dataclass
class Phone:
    contacts: dict[str, str]
    state: str = "idle"
    peer: str = ""
    digits: str = ""
    connected_at: int | None = None
    history: list[tuple[str, str, str, int]] = field(default_factory=list)
    direction: str = ""

    @property
    def ringtone(self):
        return self.state == "incoming"

    def digit(self, key):
        if self.state == "idle" and len(key) == 1 and key in "0123456789" and len(self.digits) < 12:
            self.digits += key

    def ring(self, peer, *, incoming=False):
        if self.state != "idle" or peer not in self.contacts:
            return False
        self.peer = peer
        self.direction = "incoming" if incoming else "outgoing"
        self.state = self.direction
        self.digits = ""
        return True

    def dial(self):
        peer = next((key for key, number in self.contacts.items() if number == self.digits), None)
        return peer is not None and self.ring(peer)

    def answer(self, now):
        if self.state not in {"incoming", "outgoing"}:
            return False
        self.state = "connected"
        self.connected_at = now
        return True

    def elapsed(self, now):
        return max(0, now - self.connected_at) if self.connected_at is not None else 0

    def end(self, now):
        outcomes = {"incoming": "declined", "outgoing": "cancelled", "connected": "ended"}
        if self.state not in outcomes:
            return False
        self.history.append((self.peer, self.direction, outcomes[self.state], self.elapsed(now)))
        self.state, self.peer, self.direction, self.connected_at = "idle", "", "", None
        return True
