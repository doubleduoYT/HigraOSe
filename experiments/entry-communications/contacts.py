"""Synthetic contact catalog shared by the local simulators."""
import json
from pathlib import Path

CONTACTS = json.loads((Path(__file__).resolve().parents[2] / "patches" / "_contacts.json").read_text(encoding="utf-8"))
