"""Use #28's single catalog for parallel local Entry contact lists."""
import json
from pathlib import Path

ID = "local-contacts"
ISSUE = 17
TITLE = "Shared fictional contacts"


def apply(ctx):
    contacts = json.loads(Path(__file__).with_name("_contacts.json").read_text(encoding="utf-8"))
    ctx.expect(len(contacts) == 2, "communication panels expect two synthetic contacts")
    ctx.add_list("입력 버퍼", "통신 연락처 ID", list(contacts))
    for name, field in (("통신 연락처 번호", "dial"), ("통신 연락처 이름", "label")):
        ctx.add_list("입력 버퍼", name, [item[field] for item in contacts.values()])
