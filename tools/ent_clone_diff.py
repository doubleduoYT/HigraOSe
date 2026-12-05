#!/usr/bin/env python3
"""Compare per-scene clones of the same object (default: MusicService, MusicSpectrumDriver).

Read-only. Nothing in the archive is modified, re-synchronised or republished.
Block IDs and editor coordinates are ignored; sound/picture IDs, object IDs and scene IDs
are compared by resource/object/scene name, so a faithful per-scene copy is "identical".

Output reports structure only: scene names, thread heads, block types, block counts,
parameter positions and hashes. Parameter values (texts, numbers) are never printed.

    python3 tools/ent_clone_diff.py candidate.ent [--names A,B] [--json] [--strict]

--strict exits 1 when an object has more than one variant (for CI/regression gates).
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import sys
import tarfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ent_inspect  # noqa: E402

DEFAULT_NAMES = ("MusicService", "MusicSpectrumDriver")
# Fields that legitimately differ per clone or only describe the editor view.
IGNORED_OBJECT_FIELDS = {"id", "scene", "script", "sprite", "selectedPictureId"}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def _aliases(project: dict) -> dict[str, str]:
    alias: dict[str, str] = {}
    for scene in project.get("scenes", []):
        alias[scene["id"]] = f"scene:{scene['name']}"
    for obj in project.get("objects", []):
        alias[obj["id"]] = f"object:{obj['name']}"
        sprite = obj.get("sprite") or {}
        for kind in ("pictures", "sounds"):
            for res in sprite.get(kind, []):
                if res.get("id"):
                    alias[res["id"]] = f"{kind[:-1]}:{res.get('name', '')}"
    return alias


def _types(block: Any) -> list[str]:
    """Flattened block-type sequence of one block tree (params and statements)."""
    out: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict) and "type" in node:
            out.append(node["type"])
            for p in node.get("params") or []:
                walk(p)
            for st in node.get("statements") or []:
                if isinstance(st, list):
                    for b in st:
                        walk(b)
        elif isinstance(node, list):
            for x in node:
                walk(x)
    walk(block)
    return out


def _thread_key(thread: list[dict], alias: dict[str, str]) -> str:
    return _digest(json.loads(ent_inspect.canonical_script([thread], alias)))


def _head(thread: list[dict], alias: dict[str, str]) -> str:
    if not thread:
        return "(empty)"
    head = thread[0]
    refs = [alias.get(p, "") for p in head.get("params") or [] if isinstance(p, str)]
    refs = [r for r in refs if r]
    return head.get("type", "?") + (f"({', '.join(refs)})" if refs else "")


def asset_digests(path: Path) -> dict[str, tuple[str, int]]:
    """sha256 and size of every file member of a .ent tar, keyed by member name."""
    out: dict[str, tuple[str, int]] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(path.read_bytes()), mode="r:*") as tf:
            links = []
            for m in tf.getmembers():
                if m.isfile():
                    fh = tf.extractfile(m)
                    if fh is not None:
                        out[m.name.lstrip("./")] = (hashlib.sha256(fh.read()).hexdigest(), m.size)
                elif m.islnk():
                    links.append((m.name.lstrip("./"), m.linkname.lstrip("./")))
            # A hard link shares its target's bytes; it is reported with size 0 (no extra storage).
            for name, target in links:
                if target in out:
                    out[name] = (out[target][0], 0)
    except tarfile.TarError:
        return {}
    return out


def _resource_key(res: dict, assets: dict[str, tuple[str, int]]) -> tuple:
    url = (res.get("fileurl") or res.get("filename") or "").lstrip("./")
    content = assets.get(url, (None, None))[0]
    # Same content (or, without archive bytes, same name/ext/duration) is the same resource.
    return (res.get("name"), res.get("ext"), res.get("duration"), content)


def _resources(obj: dict, assets: dict[str, tuple[str, int]]) -> dict:
    sprite = obj.get("sprite") or {}
    return {kind: sorted(_resource_key(r, assets) for r in sprite.get(kind, []))
            for kind in ("pictures", "sounds")}


def _signature(obj: dict, alias: dict[str, str], assets: dict[str, tuple[str, int]]) -> dict:
    threads = ent_inspect.parse_script(obj.get("script"))
    return {
        "script": _digest(json.loads(ent_inspect.canonical_script(threads, alias))),
        "threads": [_thread_key(t, alias) for t in threads],
        "resources": _digest(_resources(obj, assets)),
        "attributes": _digest({k: v for k, v in obj.items() if k not in IGNORED_OBJECT_FIELDS and k != "entity"}),
        "entity": _digest(obj.get("entity")),
    }


def _thread_diff(ref: list[dict], other: list[dict], alias: dict[str, str]) -> dict:
    ref_keys = Counter(_thread_key(t, alias) for t in ref)
    other_keys = Counter(_thread_key(t, alias) for t in other)
    only_ref = [t for t in ref if ref_keys[_thread_key(t, alias)] > other_keys[_thread_key(t, alias)]]
    only_other = [t for t in other if other_keys[_thread_key(t, alias)] > ref_keys[_thread_key(t, alias)]]
    pairs = []
    # Pair unmatched threads that share a head (same event), to show what changed inside.
    remaining = list(only_other)
    for t in only_ref:
        match = next((u for u in remaining if _head(u, alias) == _head(t, alias)), None)
        if match is None:
            continue
        remaining.remove(match)
        a, b = _types(t), _types(match)
        ops = Counter(tag for tag, *_ in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
                      if tag != "equal")
        changed_types = sorted({x for tag, i1, i2, j1, j2 in
                                difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
                                if tag != "equal" for x in a[i1:i2] + b[j1:j2]})
        same_shape = a == b
        pairs.append({"head": _head(t, alias), "blocks": [len(a), len(b)],
                      "type_ops": dict(ops), "changed_types": changed_types[:12],
                      "only_parameter_values_differ": same_shape})
    unpaired_ref = [t for t in only_ref if not any(p["head"] == _head(t, alias) for p in pairs)]
    return {
        "common_threads": sum((ref_keys & other_keys).values()),
        "only_in_reference": [{"head": _head(t, alias), "blocks": len(_types(t))} for t in unpaired_ref],
        "only_in_variant": [{"head": _head(t, alias), "blocks": len(_types(t))} for t in remaining],
        "changed_threads": pairs,
    }


def compare(project: dict, names: tuple[str, ...] = DEFAULT_NAMES,
            assets: dict[str, tuple[str, int]] | None = None) -> dict:
    assets = assets or {}
    alias = _aliases(project)
    scenes = {s["id"]: s["name"] for s in project.get("scenes", [])}
    report: dict[str, Any] = {"objects": {}}
    for name in names:
        clones = [o for o in project.get("objects", []) if o.get("name") == name]
        groups: dict[str, list[dict]] = defaultdict(list)
        sigs = {}
        for obj in clones:
            sig = _signature(obj, alias, assets)
            sigs[obj["id"]] = sig
            groups[_digest({k: sig[k] for k in ("script", "resources", "attributes")})].append(obj)
        variants = sorted(groups.values(), key=lambda g: (-len(g), scenes.get(g[0]["scene"], "")))
        entry: dict[str, Any] = {"clones": len(clones), "variants": []}
        files, contents, total, unique = set(), {}, 0, 0
        for obj in clones:
            for kind in ("pictures", "sounds"):
                for res in (obj.get("sprite") or {}).get(kind, []):
                    url = (res.get("fileurl") or "").lstrip("./")
                    if url in assets and url not in files:
                        files.add(url)
                        digest, size = assets[url]
                        total += size
                        contents[digest] = max(contents.get(digest, 0), size)
        if files:
            unique = sum(contents.values())
            entry["asset_copies"] = {"files": len(files), "distinct_contents": len(contents),
                                     "stored_bytes": total, "distinct_content_bytes": unique}
        if not variants:
            report["objects"][name] = entry
            continue
        reference = variants[0][0]
        ref_threads = ent_inspect.parse_script(reference.get("script"))
        for index, group in enumerate(variants):
            first = group[0]
            sig = sigs[first["id"]]
            item: dict[str, Any] = {
                "variant": index,
                "scenes": [scenes.get(o["scene"], "?") for o in group],
                "script_hash": sig["script"],
                "threads": len(sig["threads"]),
                "blocks": len(_types(ent_inspect.parse_script(first.get("script")))),
                "entity_variants": len({sigs[o["id"]]["entity"] for o in group}),
            }
            if index:
                ref_sig = sigs[reference["id"]]
                item["differs_in"] = [k for k in ("script", "resources", "attributes") if sig[k] != ref_sig[k]]
                if sig["script"] != ref_sig["script"]:
                    item["script_diff"] = _thread_diff(ref_threads, ent_inspect.parse_script(first.get("script")), alias)
            entry["variants"].append(item)
        entry["reference_scene"] = entry["variants"][0]["scenes"][0]
        report["objects"][name] = entry
    report["all_identical"] = all(len(v["variants"]) <= 1 for v in report["objects"].values())
    return report


def to_text(report: dict) -> str:
    lines = []
    for name, entry in report["objects"].items():
        lines.append(f"{name}: {entry['clones']} clone(s), {len(entry['variants'])} variant(s)")
        copies = entry.get("asset_copies")
        if copies:
            lines.append(f"  assets: {copies['files']} member paths, {copies['distinct_contents']} distinct contents, "
                         f"{copies['stored_bytes']} bytes stored (distinct content {copies['distinct_content_bytes']} bytes; "
                         "hard links cost nothing)")
        for v in entry["variants"]:
            tag = "reference" if v["variant"] == 0 else f"variant {v['variant']}"
            lines.append(f"  [{tag}] scenes={','.join(v['scenes'])} threads={v['threads']} blocks={v['blocks']} "
                         f"script={v['script_hash']} entity_variants={v['entity_variants']}")
            if v.get("differs_in"):
                lines.append(f"    differs in: {', '.join(v['differs_in'])}")
            diff = v.get("script_diff")
            if diff:
                lines.append(f"    common threads={diff['common_threads']}")
                for t in diff["only_in_reference"]:
                    lines.append(f"    - only in reference: {t['head']} ({t['blocks']} blocks)")
                for t in diff["only_in_variant"]:
                    lines.append(f"    + only in variant:   {t['head']} ({t['blocks']} blocks)")
                for c in diff["changed_threads"]:
                    detail = ("same block types; parameter values differ" if c["only_parameter_values_differ"]
                              else f"type ops {c['type_ops']}; types {', '.join(c['changed_types'])}")
                    lines.append(f"    ~ changed: {c['head']} blocks {c['blocks'][0]}->{c['blocks'][1]}: {detail}")
    lines.append("all identical" if report["all_identical"] else "clones differ (report only; nothing was modified)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help=".ent archive or project.json")
    parser.add_argument("--names", default=",".join(DEFAULT_NAMES),
                        help="comma-separated object names, or '*' for every name used in more than one scene")
    parser.add_argument("--json", action="store_true", help="print the JSON report")
    parser.add_argument("--strict", action="store_true", help="exit 1 if any object has more than one variant")
    args = parser.parse_args(argv)
    if args.archive.suffix == ".json":
        project = json.loads(args.archive.read_text(encoding="utf-8"))
    else:
        project = ent_inspect.load_project(args.archive)
    if args.names.strip() == "*":
        seen: dict[str, set] = defaultdict(set)
        for obj in project.get("objects", []):
            seen[obj.get("name", "")].add(obj.get("scene"))
        names = tuple(sorted(n for n, sc in seen.items() if len(sc) > 1))
    else:
        names = tuple(n for n in (x.strip() for x in args.names.split(",")) if n)
    assets = asset_digests(args.archive) if args.archive.suffix != ".json" else {}
    report = compare(project, names, assets)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else to_text(report))
    return 1 if args.strict and not report["all_identical"] else 0


if __name__ == "__main__":
    sys.exit(main())
