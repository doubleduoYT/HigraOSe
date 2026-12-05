#!/usr/bin/env python3
"""Compare two local Entry archives by structure and resource contents."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile


def script(value):
    return json.loads(value) if isinstance(value, str) and value else value


def block_types(value, counts, functions):
    if isinstance(value, list):
        for item in value:
            block_types(item, counts, functions)
    elif isinstance(value, dict):
        kind = value.get("type")
        if isinstance(kind, str):
            if kind.startswith("func_") and kind[5:] in functions:
                kind = "function call"
            counts[kind] += 1
        for key in ("params", "statements"):
            block_types(value.get(key), counts, functions)


def snapshot(path):
    entries, digests = {}, {}
    project = None
    with tarfile.open(path, "r|*") as archive:
        for member in archive:
            entries[member.name] = member
            if member.isfile():
                with archive.extractfile(member) as source:
                    if member.name == "temp/project.json":
                        project = json.load(source)
                    else:
                        digests[member.name] = hashlib.file_digest(source, "sha256").hexdigest()
    if project is None:
        raise ValueError(f"missing temp/project.json: {path}")
    entities = {key: project[key] for key in (
        "scenes", "objects", "variables", "functions", "messages"
    )}
    blocks = Counter()
    functions = {item["id"] for item in entities["functions"]}
    for key, field in (("objects", "script"), ("functions", "content")):
        for item in entities[key]:
            block_types(script(item.get(field)), blocks, functions)
    scenes = {scene["id"]: scene["name"] for scene in entities["scenes"]}
    media = {}

    occurrences = Counter()
    for obj in entities["objects"]:
        owner = (scenes.get(obj["scene"]), obj["name"])
        occurrences[owner] += 1
        for kind in ("pictures", "sounds"):
            names = Counter()
            for item in obj.get("sprite", {}).get(kind, []):
                label = item["name"]
                names[label] += 1
                key = (*owner, occurrences[owner], kind, label, names[label])
                url = item.get("fileurl")
                if url in entries:
                    member = entries[url]
                    name = member.linkname if member.islnk() else member.name
                    media[key] = ("packaged", digests[name]) if name in digests else ("missing", None)
                elif isinstance(url, str) and url.startswith("./bower_components/entry-js/images/"):
                    media[key] = ("builtin", url)
                else:
                    media[key] = ("missing", None)
    resource_types = Counter(
        "symlink" if item.issym() else "hard link" if item.islnk() else
        "directory" if item.isdir() else "file" if item.isfile() else "other"
        for item in entries.values()
    )
    return entities, blocks, media, resource_types


def compare(original, rebuilt):
    left, a_blocks, a_media, a_types = snapshot(original)
    right, b_blocks, b_media, b_types = snapshot(rebuilt)
    entity_counts = {}
    for key in left:
        a_ids = {item["id"] for item in left[key]}
        b_ids = {item["id"] for item in right[key]}
        entity_counts[key] = {
            "original": len(left[key]), "rebuilt": len(right[key]), "shared_ids": len(a_ids & b_ids)
        }
    entity_counts["lists"] = {
        "original": sum(item.get("variableType") == "list" for item in left["variables"]),
        "rebuilt": sum(item.get("variableType") == "list" for item in right["variables"]),
    }
    a_signals = Counter(item["name"] for item in left["messages"])
    b_signals = Counter(item["name"] for item in right["messages"])
    pairs = a_media.keys() & b_media.keys()
    paired_media = Counter()
    differences_by_type = Counter()
    for key in pairs:
        before, after = a_media[key], b_media[key]
        if before == after:
            paired_media[f"same {before[0]}"] += 1
        else:
            transition = f"{before[0]} -> {after[0]}"
            paired_media[transition] += 1
            differences_by_type[f"{key[3]}: {transition}"] += 1
    return {
        "entities": entity_counts,
        "removed_signal_names": list((a_signals - b_signals).elements()),
        "added_signal_names": list((b_signals - a_signals).elements()),
        "blocks": {
            "original": a_blocks.total(), "rebuilt": b_blocks.total(),
            "decreased_by_type": a_blocks - b_blocks, "increased_by_type": b_blocks - a_blocks,
        },
        "archive_entries": {"original": a_types, "rebuilt": b_types},
        "resources": {
            "original": Counter(value[0] for value in a_media.values()),
            "rebuilt": Counter(value[0] for value in b_media.values()),
            "paired_by_scene_object_kind_name_occurrence": paired_media,
            "differences_by_resource_type": differences_by_type,
            "unpaired_original": len(a_media.keys() - b_media.keys()),
            "unpaired_rebuilt": len(b_media.keys() - a_media.keys()),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("rebuilt", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.original, args.rebuilt), indent=2, ensure_ascii=False, sort_keys=True))
