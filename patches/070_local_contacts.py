"""Seed a single non-cloud fictional contact list for both Entry scenes."""
import copy
import json
from pathlib import Path

ID = "local-contacts"
ISSUE = 17
TITLE = "Shared fictional contacts"


def apply(ctx):
    catalog = json.loads(Path(__file__).with_name("_contacts.json").read_text(encoding="utf-8"))
    template = ctx.variable("입력 버퍼")
    ctx.expect(template["variableType"] == "list" and not template.get("isCloud")
               and not template.get("isRealTime") and not template.get("object"), "local list template changed")
    name = "통신 가상 연락처"
    ctx.expect(not any(record["name"] == name for record in ctx.project["variables"]), "contact list already exists")
    record = copy.deepcopy(template)
    record.update(id=ctx.new_id(), name=name, array=[
        {"data": "|".join((key, value["dial"], value["label"]))} for key, value in catalog.items()
    ], visible=False, isCloud=False, isRealTime=False)
    ctx.project["variables"].append(record)
