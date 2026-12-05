#!/usr/bin/env python3
"""Clear explicitly approved list contents in a private copy of an Entry archive."""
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
    return digest, set(ids)


def clear_lists(project, ids):
    variables = project.get("variables") if isinstance(project, dict) else None
    if not isinstance(variables, list) or any(not isinstance(record, dict) for record in variables):
        raise SanitizeError("unexpected project variable schema")
    targets = {}
    for record in variables:
        key = record.get("id")
        if not isinstance(key, str) or key not in ids:
            continue
        if key in targets or record.get("variableType") != "list" or not isinstance(record.get("array"), list):
            raise SanitizeError("approved target has ambiguous ID or unexpected list schema")
        targets[key] = record
    if targets.keys() != ids:
        raise SanitizeError("one or more approved list IDs are missing")
    removed = sum(len(record["array"]) for record in targets.values())
    for record in targets.values():
        record["array"] = []
    return removed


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


def replace_arrays(data, project, ids):
    text = data.decode("utf-8-sig")
    start = len(text) - len(text.lstrip(" \t\r\n"))
    members = dict(spans(text, start, object_members=True))
    positions = []
    for record, (_, (offset, _)) in zip(
        project["variables"], spans(text, members["variables"][0]), strict=True
    ):
        if isinstance(record.get("id"), str) and record["id"] in ids:
            positions.append(dict(spans(text, offset, object_members=True))["array"])
    for left, right in reversed(positions):
        text = text[:left] + "[]" + text[right:]
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    return text.encode(encoding)


def sanitize(source, policy, output):
    if os.path.lexists(output):
        raise SanitizeError("output must be a new file")
    digest, ids = load_policy(policy)
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        scratch = Path(scratch)
        snapshot = scratch / "original.ent"
        shutil.copyfile(source, snapshot)
        if sha256(snapshot) != digest:
            raise SanitizeError("source SHA-256 does not match the policy")
        original_links = {}
        original, data = read_archive(snapshot, capture_project=True, links=original_links)
        if PROJECT in original_links.values():
            raise SanitizeError("project JSON has a hard-link alias")
        project = load_json(data.decode("utf-8-sig"))
        removed = clear_lists(project, ids)
        encoded = replace_arrays(data, project, ids)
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
    print(f"Lists processed: {len(ids)}. Rows removed: {removed}.")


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
