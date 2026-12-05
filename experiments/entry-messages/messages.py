"""Executable specification for local messages inside the Entry mesg scene."""
from dataclasses import dataclass, field
from pathlib import Path
from runpy import run_path

CONTACTS = run_path(str(Path(__file__).parents[1] / "entry-communications" / "contacts.py"))["CONTACTS"]
MAX_TEXT = 240
MAX_HISTORY = 60
WHITESPACE = " \t\n"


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
    peers: frozenset[str] = field(default_factory=lambda: frozenset(CONTACTS))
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

    def close(self):
        self.selected = None

    def add(self, peer, sender, text, now):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Entry can reproduce this with character iteration and length_of_string.
        if (peer not in self.peers or sender not in {"self", "peer", "system"}
                or not any(char not in WHITESPACE for char in text)
                or len(text.encode("utf-16-le")) // 2 > MAX_TEXT):
            return None
        item = Message(self.next_id, peer, sender, text, now,
                       sender == "self" or peer == self.selected)
        self.next_id += 1
        self.items.append(item)
        del self.items[:-MAX_HISTORY]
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
