"""Executable specification for local messages inside the Entry mesg scene."""
from dataclasses import dataclass, field


@dataclass
class Message:
    id: int
    peer: str
    sender: str
    text: str
    timestamp: int
    read: bool


@dataclass
class Inbox:
    peers: frozenset[str]
    selected: str | None = None
    items: list[Message] = field(default_factory=list)
    next_id: int = 1

    def open(self, peer):
        if peer not in self.peers:
            return False
        self.selected = peer
        for item in self.items:
            if item.peer == peer:
                item.read = True
        return True

    def add(self, peer, sender, text, now):
        if peer not in self.peers or sender not in {"self", "peer", "system"} or not text.strip():
            return None
        item = Message(self.next_id, peer, sender, text.strip(), now,
                       sender == "self" or peer == self.selected)
        self.next_id += 1
        self.items.append(item)
        return item.id

    def send(self, text, now):
        return self.add(self.selected, "self", text, now)

    def unread(self, peer):
        return sum(item.peer == peer and not item.read for item in self.items)

    def delete(self, message_id):
        for index, item in enumerate(self.items):
            if item.id == message_id and self.selected == item.peer:
                del self.items[index]
                return True
        return False
