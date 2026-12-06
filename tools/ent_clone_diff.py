#!/usr/bin/env python3
"""Compare per-scene clones of the same object (default: MusicService, MusicSpectrumDriver).

Read-only. Nothing in the archive is modified, re-synchronised or republished.

What "identical" means here (normalisation scope):
- block IDs and editor coordinates are ignored;
- scene, object, picture and sound IDs are replaced by kind + name, so a per-scene copy that
  points at its own scene's resources compares equal. Two different things with the same name
  therefore also compare equal; a reference whose name is not unique where Entry looks it up
  (own resources, same-scene objects, all scenes) is counted as an "ambiguous reference";
- parameter literals (texts, numbers) are compared, never printed;
- sounds/pictures are compared by name, ext, duration and archive content hash (hard links
  resolved); a built-in library file outside temp/ is compared by its path. Without archive
  bytes (a project.json input) archive contents are unknown and the evidence is incomplete;
- the object's other fields (entity included) are compared exactly.
Equality is structural. It says nothing about runtime behaviour.

Evidence is incomplete (and --strict / --expect fail) when a requested object has fewer than
two clones, a script cannot be parsed, or a referenced resource has no archive content.
Archive errors (bad tar, duplicate member path, size limits) stop the tool with exit 2.

Output: object/scene names, thread heads, block types and counts, script hashes. Parameter
values are never printed. --redact replaces every name with an opaque label (object-1, scene-3,
ref-7) and drops script hashes, so only block types and counts remain.

    python3 tools/ent_clone_diff.py candidate.ent [--names A,B|'*'] [--json] [--redact]
        [--strict | --expect NAME=CLONES:VARIANTS ...]

--strict  exit 1 unless every requested object has complete evidence and one variant.
--expect  exit 1 unless the named object has complete evidence and exactly that many clones
          and variants (e.g. MusicService=16:2 for the known music-scene variant).
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ent_inspect  # noqa: E402
import ent_privacy  # noqa: E402

DEFAULT_NAMES = ("MusicService", "MusicSpectrumDriver")
# Fields that legitimately differ per clone or only describe the editor view.
IGNORED_OBJECT_FIELDS = {"id", "scene", "script", "sprite", "selectedPictureId"}
RESOURCE_KINDS = ("pictures", "sounds")
GROUP_FIELDS = ("script", "resources", "attributes", "entity")


class CloneDiffError(Exception):
    """The archive could not be read completely; no report is produced."""


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def load_archive(path: Path) -> tuple[dict, dict[str, tuple[str, int]]]:
    """Project and asset digests from one bounded pass (ent_privacy.iter_members).

    Asset digests: sha256 and stored size per member path; a hard link carries its target's
    hash and size 0 (it adds no payload bytes, only a tar header).
    """
    project_bytes = None
    assets: dict[str, tuple[str, int]] = {}
    try:
        for member, data in ent_privacy.iter_members(path):
            if member.name == ent_privacy.PROJECT:
                project_bytes = data
            elif member.islnk():
                assets[member.name] = (assets[member.linkname][0], 0)
            elif member.isreg():
                assets[member.name] = (hashlib.sha256(data or b"").hexdigest(), member.size)
    except ent_privacy.PrivacyError:
        raise CloneDiffError("archive rejected by the bounded reader") from None
    except Exception as error:  # tarfile, gzip and OS errors use several unrelated types
        raise CloneDiffError(f"archive unreadable: {type(error).__name__}") from None
    if project_bytes is None:
        raise CloneDiffError("archive has no project")
    try:
        return json.loads(project_bytes), assets
    except ValueError:
        raise CloneDiffError("project is not valid JSON") from None


def asset_digests(path: Path) -> dict[str, tuple[str, int]]:
    """Asset digests only (see load_archive); raises CloneDiffError instead of returning {}."""
    return load_archive(path)[1]


def _aliases(project: dict) -> dict[str, str]:
    """ID -> "kind:name"."""
    alias: dict[str, str] = {}
    for scene in project.get("scenes", []):
        alias[scene.get("id")] = f"scene:{scene.get('name', '')}"
    for obj in project.get("objects", []):
        alias[obj.get("id")] = f"object:{obj.get('name', '')}"
        for kind in RESOURCE_KINDS:
            for res in (obj.get("sprite") or {}).get(kind, []):
                alias[res.get("id")] = f"{kind[:-1]}:{res.get('name', '')}"
    alias.pop(None, None)
    return alias


def _ambiguous_references(obj: dict, threads: list[list[dict]], project: dict) -> int:
    """References whose name does not identify one target where Entry would look it up.

    Scope: a picture/sound among the object's own resources, an object among the objects of
    the same scene, a scene among all scenes. A per-scene clone pointing at its own scene's
    copy is therefore not ambiguous; two same-named targets in one scope are.
    """
    names: dict[str, Counter] = {"scene": Counter(s.get("name") for s in project.get("scenes", [])),
                                 "object": Counter(o.get("name") for o in project.get("objects", [])
                                                   if o.get("scene") == obj.get("scene"))}
    for kind in RESOURCE_KINDS:
        names[kind[:-1]] = Counter(r.get("name") for r in (obj.get("sprite") or {}).get(kind, []))
    ids: dict[str, tuple[str, Any]] = {s.get("id"): ("scene", s.get("name")) for s in project.get("scenes", [])}
    for other in project.get("objects", []):
        ids[other.get("id")] = ("object", other.get("name"))
    for kind in RESOURCE_KINDS:
        for res in (obj.get("sprite") or {}).get(kind, []):
            ids[res.get("id")] = (kind[:-1], res.get("name"))
    count = 0
    for block in _walk(threads):
        for param in block.get("params") or []:
            if isinstance(param, str) and param in ids:
                kind, name = ids[param]
                count += names[kind][name] > 1
    return count


def _walk(node: Any):
    if isinstance(node, dict) and "type" in node:
        yield node
        for p in node.get("params") or []:
            yield from _walk(p)
        for st in node.get("statements") or []:
            if isinstance(st, list):
                for b in st:
                    yield from _walk(b)
    elif isinstance(node, list):
        for x in node:
            yield from _walk(x)


def _types(block: Any) -> list[str]:
    """Flattened block-type sequence of one block tree (params and statements)."""
    return [b["type"] for b in _walk(block)]


def _thread_key(thread: list[dict], alias: dict[str, str]) -> str:
    return _digest(json.loads(ent_inspect.canonical_script([thread], alias)))


def _head(thread: list[dict], alias: dict[str, str]) -> dict:
    if not thread:
        return {"type": "(empty)", "refs": []}
    head = thread[0]
    return {"type": head.get("type", "?"),
            "refs": [alias[p] for p in head.get("params") or [] if isinstance(p, str) and p in alias]}


def _resource_key(res: dict, assets: dict[str, tuple[str, int]] | None) -> tuple:
    url = (res.get("fileurl") or res.get("filename") or "").lstrip("./")
    if not url.startswith("temp/"):
        # A built-in editor/library file (not stored in the archive): compare the path itself.
        content = "builtin:" + _digest(url)
    else:
        content = assets.get(url, (None, None))[0] if assets is not None else None
    return (res.get("name"), res.get("ext"), res.get("duration"), content)


def _signature(obj: dict, alias: dict[str, str], assets: dict[str, tuple[str, int]] | None) -> dict:
    threads, error = ent_inspect.parse_script_checked(obj.get("script"))
    sprite = obj.get("sprite") or {}
    keys = {kind: [_resource_key(r, assets) for r in sprite.get(kind, [])] for kind in RESOURCE_KINDS}
    return {
        "threads": threads,
        "parse_error": error is not None,
        "missing_assets": sum(1 for kind in RESOURCE_KINDS for key in keys[kind] if key[3] is None),
        "script": _digest(json.loads(ent_inspect.canonical_script(threads, alias))),
        "thread_keys": [_thread_key(t, alias) for t in threads],
        "resources": _digest({kind: sorted(keys[kind], key=repr) for kind in RESOURCE_KINDS}),
        "attributes": _digest({k: v for k, v in obj.items() if k not in IGNORED_OBJECT_FIELDS and k != "entity"}),
        "entity": _digest(obj.get("entity")),
    }


def _thread_diff(ref: list[dict], other: list[dict], alias: dict[str, str]) -> dict:
    """Instance-level diff: equal threads are consumed one-for-one; only the surplus remains."""
    pool: dict[str, list[int]] = defaultdict(list)
    for i, t in enumerate(other):
        pool[_thread_key(t, alias)].append(i)
    only_ref, matched_other = [], set()
    for t in ref:
        bucket = pool.get(_thread_key(t, alias))
        if bucket:
            matched_other.add(bucket.pop(0))
        else:
            only_ref.append(t)
    remaining = [t for i, t in enumerate(other) if i not in matched_other]
    pairs, unpaired_ref = [], []
    # Pair a surplus reference thread with the first surplus variant thread of the same head.
    for t in only_ref:
        index = next((i for i, u in enumerate(remaining) if _head(u, alias) == _head(t, alias)), None)
        if index is None:
            unpaired_ref.append(t)
            continue
        match = remaining.pop(index)
        a, b = _types(t), _types(match)
        opcodes = difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
        pairs.append({
            "head": _head(t, alias), "blocks": [len(a), len(b)],
            "type_ops": dict(Counter(tag for tag, *_ in opcodes if tag != "equal")),
            "changed_types": sorted({x for tag, i1, i2, j1, j2 in opcodes if tag != "equal"
                                     for x in a[i1:i2] + b[j1:j2]})[:12],
            "only_parameter_values_differ": a == b,
        })
    return {
        "common_threads": len(matched_other),
        "only_in_reference": [{"head": _head(t, alias), "blocks": len(_types(t))} for t in unpaired_ref],
        "only_in_variant": [{"head": _head(t, alias), "blocks": len(_types(t))} for t in remaining],
        "changed_threads": pairs,
    }


def compare(project: dict, names: tuple[str, ...] = DEFAULT_NAMES,
            assets: dict[str, tuple[str, int]] | None = None) -> dict:
    """assets=None means no archive bytes: resource contents are unknown (incomplete evidence)."""
    alias = _aliases(project)
    scenes = {s["id"]: s.get("name", "") for s in project.get("scenes", [])}
    report: dict[str, Any] = {"objects": {}}
    for name in names:
        clones = [o for o in project.get("objects", []) if o.get("name") == name]
        sigs = {o["id"]: _signature(o, alias, assets) for o in clones}
        groups: dict[str, list[dict]] = defaultdict(list)
        for obj in clones:
            groups[_digest({k: sigs[obj["id"]][k] for k in GROUP_FIELDS})].append(obj)
        variants = sorted(groups.values(), key=lambda g: (-len(g), scenes.get(g[0]["scene"], "")))
        problems = []
        if len(clones) < 2:
            problems.append("missing" if not clones else "single clone")
        if any(s["parse_error"] for s in sigs.values()):
            problems.append("unparsable script")
        if sum(s["missing_assets"] for s in sigs.values()):
            problems.append("resource content unknown" if assets is None else "resource content missing")
        entry: dict[str, Any] = {
            "clones": len(clones),
            "evidence": "complete" if not problems else "incomplete: " + ", ".join(problems),
            "ambiguous_references": sum(_ambiguous_references(o, sigs[o["id"]]["threads"], project) for o in clones),
            "variants": [],
        }
        if assets is not None:
            files: set[str] = set()
            contents: dict[str, int] = {}
            stored = 0
            for obj in clones:
                for kind in RESOURCE_KINDS:
                    for res in (obj.get("sprite") or {}).get(kind, []):
                        url = (res.get("fileurl") or "").lstrip("./")
                        if url in assets and url not in files:
                            files.add(url)
                            digest, size = assets[url]
                            stored += size
                            contents[digest] = max(contents.get(digest, 0), size)
            if files:
                entry["asset_copies"] = {"files": len(files), "distinct_contents": len(contents),
                                         "stored_bytes": stored, "distinct_content_bytes": sum(contents.values())}
        if variants:
            reference = sigs[variants[0][0]["id"]]
            for index, group in enumerate(variants):
                sig = sigs[group[0]["id"]]
                item: dict[str, Any] = {
                    "variant": index,
                    "scenes": [scenes.get(o["scene"], "?") for o in group],
                    "script_hash": sig["script"],
                    "threads": len(sig["thread_keys"]),
                    "blocks": len(_types(sig["threads"])),
                }
                if index:
                    item["differs_in"] = [k for k in GROUP_FIELDS if sig[k] != reference[k]]
                    if sig["script"] != reference["script"]:
                        item["script_diff"] = _thread_diff(reference["threads"], sig["threads"], alias)
                entry["variants"].append(item)
            entry["reference_scene"] = entry["variants"][0]["scenes"][0]
        report["objects"][name] = entry
    report["evidence_complete"] = all(e["evidence"] == "complete" for e in report["objects"].values())
    report["all_identical"] = report["evidence_complete"] and all(
        len(e["variants"]) == 1 for e in report["objects"].values())
    return report


def redact(report: dict) -> dict:
    """Same report with every user-controlled name replaced by an opaque label, no hashes."""
    labels: dict[tuple[str, str], str] = {}

    def label(kind: str, value: str) -> str:
        key = (kind, value)
        if key not in labels:
            labels[key] = f"{kind}-{sum(1 for k in labels if k[0] == kind) + 1}"
        return labels[key]

    def head(h: dict) -> dict:
        return {"type": h["type"], "refs": [r.split(":", 1)[0] + ":" + label("ref", r) for r in h["refs"]]}

    out: dict[str, Any] = {"redacted": True, "objects": {},
                           "evidence_complete": report["evidence_complete"],
                           "all_identical": report["all_identical"]}
    for name, entry in report["objects"].items():
        new = {k: v for k, v in entry.items() if k not in ("variants", "reference_scene")}
        new["variants"] = []
        for v in entry["variants"]:
            item = {k: v[k] for k in ("variant", "threads", "blocks")}
            item["scenes"] = [label("scene", s) for s in v["scenes"]]
            if "differs_in" in v:
                item["differs_in"] = v["differs_in"]
            if "script_diff" in v:
                d = v["script_diff"]
                item["script_diff"] = {
                    "common_threads": d["common_threads"],
                    "only_in_reference": [{"head": head(t["head"]), "blocks": t["blocks"]} for t in d["only_in_reference"]],
                    "only_in_variant": [{"head": head(t["head"]), "blocks": t["blocks"]} for t in d["only_in_variant"]],
                    "changed_threads": [dict(c, head=head(c["head"])) for c in d["changed_threads"]],
                }
            new["variants"].append(item)
        if entry.get("reference_scene") is not None:
            new["reference_scene"] = label("scene", entry["reference_scene"])
        out["objects"][label("object", name)] = new
    return out


def _render_head(h: dict) -> str:
    return h["type"] + (f"({', '.join(h['refs'])})" if h["refs"] else "")


def to_text(report: dict) -> str:
    lines = []
    for name, entry in report["objects"].items():
        lines.append(f"{name}: {entry['clones']} clone(s), {len(entry['variants'])} variant(s); "
                     f"evidence {entry['evidence']}; ambiguous references {entry['ambiguous_references']}")
        copies = entry.get("asset_copies")
        if copies:
            lines.append(f"  assets: {copies['files']} member paths, {copies['distinct_contents']} distinct contents, "
                         f"{copies['stored_bytes']} payload bytes stored (distinct content "
                         f"{copies['distinct_content_bytes']} bytes; hard links add no payload bytes)")
        for v in entry["variants"]:
            tag = "reference" if v["variant"] == 0 else f"variant {v['variant']}"
            script = f" script={v['script_hash']}" if "script_hash" in v else ""
            lines.append(f"  [{tag}] scenes={','.join(v['scenes'])} threads={v['threads']} blocks={v['blocks']}{script}")
            if v.get("differs_in"):
                lines.append(f"    differs in: {', '.join(v['differs_in'])}")
            diff = v.get("script_diff")
            if diff:
                lines.append(f"    common threads={diff['common_threads']}")
                for t in diff["only_in_reference"]:
                    lines.append(f"    - only in reference: {_render_head(t['head'])} ({t['blocks']} blocks)")
                for t in diff["only_in_variant"]:
                    lines.append(f"    + only in variant:   {_render_head(t['head'])} ({t['blocks']} blocks)")
                for c in diff["changed_threads"]:
                    detail = ("same block types; parameter values differ" if c["only_parameter_values_differ"]
                              else f"type ops {c['type_ops']}; types {', '.join(c['changed_types'])}")
                    lines.append(f"    ~ changed: {_render_head(c['head'])} blocks {c['blocks'][0]}->{c['blocks'][1]}: {detail}")
    if not report["evidence_complete"]:
        lines.append("evidence incomplete (see above); nothing was modified")
    else:
        lines.append("all identical" if report["all_identical"] else "clones differ (report only; nothing was modified)")
    return "\n".join(lines)


EXPECT = re.compile(r"(?P<name>[^=]+)=(?P<clones>\d+):(?P<variants>\d+)")


def check_expectations(report: dict, expectations: list[tuple[str, int, int]]) -> list[str]:
    """Names (as given) whose evidence is incomplete or whose clone/variant counts differ."""
    failed = []
    for name, clones, variants in expectations:
        entry = report["objects"].get(name)
        if (entry is None or entry["evidence"] != "complete"
                or (entry["clones"], len(entry["variants"])) != (clones, variants)):
            failed.append(name)
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help=".ent archive or project.json")
    parser.add_argument("--names", default=",".join(DEFAULT_NAMES),
                        help="comma-separated object names, or '*' for every name used in more than one scene")
    parser.add_argument("--json", action="store_true", help="print the JSON report")
    parser.add_argument("--redact", action="store_true", help="opaque labels instead of names; no hashes")
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument("--strict", action="store_true",
                      help="exit 1 unless evidence is complete and every object has one variant")
    gate.add_argument("--expect", action="append", default=[], metavar="NAME=CLONES:VARIANTS",
                      help="exit 1 unless NAME has complete evidence and exactly these counts (repeatable)")
    args = parser.parse_args(argv)
    expectations = []
    for item in args.expect:
        match = EXPECT.fullmatch(item)
        if not match:
            parser.error("--expect takes NAME=CLONES:VARIANTS")
        expectations.append((match["name"], int(match["clones"]), int(match["variants"])))
    try:
        if args.archive.suffix == ".json":
            project, assets = json.loads(args.archive.read_text(encoding="utf-8")), None
        else:
            project, assets = load_archive(args.archive)
    except CloneDiffError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(f"error: input unreadable: {type(error).__name__}", file=sys.stderr)
        return 2
    if args.names.strip() == "*":
        seen: dict[str, set] = defaultdict(set)
        for obj in project.get("objects", []):
            seen[obj.get("name", "")].add(obj.get("scene"))
        names = tuple(sorted(n for n, sc in seen.items() if len(sc) > 1))
    else:
        names = tuple(n for n in (x.strip() for x in args.names.split(",")) if n)
    names = tuple(dict.fromkeys(names + tuple(name for name, _, _ in expectations)))
    report = compare(project, names, assets)
    shown = redact(report) if args.redact else report
    print(json.dumps(shown, ensure_ascii=False, indent=2) if args.json else to_text(shown))
    if args.strict:
        return 0 if report["all_identical"] else 1
    if expectations:
        failed = check_expectations(report, expectations)
        if failed:
            print(f"expectation not met for {len(failed)} object(s)", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
