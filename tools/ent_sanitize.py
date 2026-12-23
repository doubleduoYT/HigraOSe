#!/usr/bin/env python3
"""Reset explicitly approved user data in a private copy of an Entry archive."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tarfile
import tempfile
import zlib

from ent_package import CHUNK, MAX_PROJECT, PROJECT, pack, read_archive
from ent_package import reject_constant, unique_json_keys, unpack


class SanitizeError(ValueError):
    """A diagnostic that contains no input or project values."""


def load_json(data):
    return json.loads(data, object_pairs_hook=unique_json_keys, parse_constant=reject_constant)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for data in iter(lambda: source.read(CHUNK), b""):
            digest.update(data)
    return digest.hexdigest()


def load_policy(path):
    if path.stat().st_size > 65536:
        raise SanitizeError("policy exceeds size limit")
    policy = load_json(path.read_text(encoding="utf-8"))
    if isinstance(policy, dict) and policy.get("version") in (1, 2) and isinstance(policy.get("archives"), dict):
        return policy
    if not isinstance(policy, dict) or set(policy) != {"source_sha256", "clear_list_ids"}:
        raise SanitizeError("policy must specify source_sha256 and clear_list_ids")
    digest, ids = policy["source_sha256"], policy["clear_list_ids"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SanitizeError("policy must specify a lowercase SHA-256")
    if (
        not isinstance(ids, list) or not ids
        or any(not isinstance(key, str) or not key for key in ids)
        or len(ids) != len(set(ids))
    ):
        raise SanitizeError("policy must specify unique nonempty list IDs")
    return {"archives": {digest: {"variables": {key: {"action": "clear"} for key in ids}}}}


def plan_changes(project, entry):
    variables = project.get("variables") if isinstance(project, dict) else None
    if not isinstance(variables, list) or any(not isinstance(record, dict) for record in variables):
        raise SanitizeError("unexpected project variable schema")
    rules = entry.get("variables")
    if not isinstance(rules, dict) or not rules:
        raise SanitizeError("archive policy must classify its variables")
    top = entry.get("top_level", {})
    if not isinstance(top, dict) or any(
        key not in {"parent", "origin", "user"} or action != "keep"
        for key, action in top.items()
    ):
        raise SanitizeError("top-level metadata requires review before packaging")

    edits, seen = {}, set()
    removed = 0
    reset_values = {"empty_text": "", "zero": 0, "false": False}
    for index, record in enumerate(variables):
        key = record.get("id")
        shared = record.get("isCloud") is True or record.get("isRealTime") is True
        if not isinstance(key, str) or key not in rules:
            if shared:
                raise SanitizeError("shared variable has no policy decision")
            continue
        rule = rules[key]
        if key in seen or not isinstance(rule, dict) or rule.get("name", record.get("name")) != record.get("name"):
            raise SanitizeError("ambiguous variable policy")
        seen.add(key)
        action = rule.get("action")
        if action not in {"clear", "keep", "select_rows"}:
            raise SanitizeError("variable policy decision pending or unsupported")
        changes = {}
        if action in {"clear", "select_rows"}:
            if record.get("variableType") == "list" and isinstance(record.get("array"), list):
                rows = rule.get("keep_rows", []) if action == "select_rows" else []
                if not isinstance(rows, list) or any(
                    type(row) is not int or not 0 <= row < len(record["array"]) for row in rows
                ) or rows != sorted(set(rows)):
                    raise SanitizeError("invalid reviewed row selection")
                changes["array"] = [record["array"][row] for row in rows]
                removed += len(record["array"]) - len(rows)
                if rows:
                    changes["keep_rows"] = rows
            elif action == "clear" and record.get("variableType") == "variable":
                reset = rule.get("reset")
                if reset == "":
                    reset = "empty_text"
                if not isinstance(reset, str) or reset not in reset_values:
                    raise SanitizeError("scalar reset requires an explicit neutral type")
                value = reset_values[reset]
                if type(record.get("value")) is not type(value) or (
                    rule.get("category") == "credential" and reset != "empty_text"
                ):
                    raise SanitizeError("scalar reset does not match the approved field schema")
                changes["value"] = value
            else:
                raise SanitizeError("unexpected reset field schema")
        cloud = rule.get("cloud", "local" if action != "keep" else "keep")
        if cloud not in {"keep", "local"} or (action != "keep" and cloud != "local"):
            raise SanitizeError("reset data must be isolated from cloud storage")
        if cloud == "local":
            changes.update({key: False for key in ("isCloud", "isRealTime") if record.get(key) is True})
        if changes:
            edits[index] = changes
    if seen != rules.keys():
        raise SanitizeError("one or more policy targets are missing")
    return edits, removed


def spans(text, start, *, object_members=False):
    """Yield validated JSON value spans without reserializing unrelated data."""
    whitespace = " \t\r\n"
    decoder = json.JSONDecoder()

    def skip(offset):
        while offset < len(text) and text[offset] in whitespace:
            offset += 1
        return offset

    cursor = skip(start + 1)
    while text[cursor] not in "]}":
        key = None
        if object_members:
            key, cursor = decoder.raw_decode(text, cursor)
            cursor = skip(skip(cursor) + 1)
        _, end = decoder.raw_decode(text, cursor)
        yield key, (cursor, end)
        cursor = skip(end)
        if text[cursor] != ",":
            break
        cursor = skip(cursor + 1)


def disable_nickname(source):
    """Replace the Entry nickname reporter with a native empty text reporter."""
    parsed = load_json(source)
    positions = []

    def visit(node, offset):
        if isinstance(node, list):
            for child, (_, (start, _)) in zip(node, spans(source, offset), strict=True):
                visit(child, start)
        elif isinstance(node, dict):
            fields = dict(spans(source, offset, object_members=True))
            if node.get("type") == "get_nickname":
                if node.get("params") != [] or node.get("statements") != []:
                    raise SanitizeError("unexpected nickname reporter schema")
                positions.extend(((*fields["type"], '"text"'), (*fields["params"], '[""]')))
                return
            for key in ("params", "statements"):
                if key in fields:
                    visit(node[key], fields[key][0])

    visit(parsed, len(source) - len(source.lstrip(" \t\r\n")))
    for left, right, replacement in sorted(positions, reverse=True):
        source = source[:left] + replacement + source[right:]
    return source, len(positions) // 2


def plan_nickname(project, entry):
    mode = entry.get("nickname", "keep")
    if mode not in {"keep", "disable"}:
        raise SanitizeError("nickname behavior requires review")
    edits = {}
    count = 0
    if mode == "disable":
        for section, field in (("objects", "script"), ("functions", "content")):
            records = project.get(section, [])
            if not isinstance(records, list):
                raise SanitizeError("unexpected nickname script schema")
            for index, record in enumerate(records):
                if not isinstance(record, dict) or not isinstance(record.get(field), str):
                    raise SanitizeError("unexpected nickname script schema")
                raw = record[field]
                if not raw:
                    continue
                text, changed = disable_nickname(raw)
                if changed:
                    edits.setdefault(section, {})[index] = {field: text}
                    count += changed
    return edits, count


def replace_fields(data, edits):
    text = data.decode("utf-8-sig")
    start = len(text) - len(text.lstrip(" \t\r\n"))
    members = dict(spans(text, start, object_members=True))
    positions = []
    for section, records in edits.items():
        for index, (_, (offset, _)) in enumerate(spans(text, members[section][0])):
            if index not in records:
                continue
            changes = records[index]
            fields = dict(spans(text, offset, object_members=True))
            for field, value in changes.items():
                if field == "keep_rows":
                    continue
                left, right = fields[field]
                if field == "array" and changes.get("keep_rows"):
                    # Keep approved rows' exact JSON spelling, including numbers.
                    originals = list(spans(text, left))
                    replacement = ",".join(
                        text[originals[row][1][0]:originals[row][1][1]]
                        for row in changes["keep_rows"]
                    )
                    positions.append((left, right, "[" + replacement + "]"))
                else:
                    positions.append((left, right, json.dumps(value, allow_nan=False)))
    for left, right, replacement in sorted(positions, reverse=True):
        text = text[:left] + replacement + text[right:]
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    return text.encode(encoding)


def sanitize(source, policy, output):
    if os.path.lexists(output):
        raise SanitizeError("output must be a new file")
    policy = load_policy(policy)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        scratch = Path(scratch)
        snapshot = scratch / "original.ent"
        shutil.copyfile(source, snapshot)
        entry = policy["archives"].get(sha256(snapshot))
        if not isinstance(entry, dict):
            raise SanitizeError("source SHA-256 does not match the policy")
        original_links = {}
        original, data = read_archive(snapshot, capture_project=True, links=original_links)
        if PROJECT in original_links.values():
            raise SanitizeError("project JSON has a hard-link alias")
        project = load_json(data.decode("utf-8-sig"))
        records, removed = plan_changes(project, entry)
        edits, nickname_count = plan_nickname(project, entry)
        edits["variables"] = records
        encoded = replace_fields(data, edits)
        for section, items in edits.items():
            for index, changes in items.items():
                project[section][index].update(
                    (field, value) for field, value in changes.items() if field != "keep_rows"
                )
        if load_json(encoded.decode("utf-8-sig")) != project:
            raise SanitizeError("unexpected change outside approved arrays")
        if len(encoded) > MAX_PROJECT:
            raise SanitizeError("serialized project JSON exceeds size limit")
        tree = scratch / "tree"
        unpack(snapshot, tree)
        (tree / PROJECT).write_bytes(encoded)
        candidate = scratch / "candidate.ent"
        layout = scratch / "layout.json"
        layout.write_text(json.dumps({
            "directories": [name for name, value in original.items() if value is None],
            "hardlinks": original_links,
        }), encoding="utf-8")
        pack(tree, candidate, layout)
        new_links = {}
        rebuilt, checked_json = read_archive(candidate, capture_project=True, links=new_links)
        del original[PROJECT], rebuilt[PROJECT]
        if rebuilt != original or new_links != original_links:
            raise SanitizeError("unexpected change to archive entries")
        if checked_json != encoded:
            raise SanitizeError("unexpected change to project JSON")
        candidate.chmod(0o600)
        os.link(candidate, output)
    print(f"Records updated: {len(records)}. Rows removed: {removed}. Nickname reporters reset: {nickname_count}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("policy", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        sanitize(args.source, args.policy, args.output)
    except SanitizeError as error:
        parser.exit(1, f"error: {error}\n")
    except (OSError, EOFError, ValueError, RecursionError, tarfile.TarError, zlib.error):
        parser.exit(1, "error: input, archive or output operation failed; no input values displayed\n")


if __name__ == "__main__":
    main()
