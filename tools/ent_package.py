#!/usr/bin/env python3
"""Extract, package, compare and validate HigraOSe Entry archives."""
import argparse
import gzip
import hashlib
import json
from itertools import islice
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import sys
import tarfile
import tempfile

CHUNK = 1024 * 1024
MAX_STREAM = 256 * CHUNK
MAX_FILE = 64 * CHUNK
MAX_PROJECT = 16 * CHUNK
MAX_MEMBERS = 20_000
PROJECT = "temp/project.json"
BUILTIN = "./bower_components/entry-js/images/"
is_reserved = getattr(ntpath, "isreserved", lambda part: PureWindowsPath(part).is_reserved())


class PackageError(ValueError):
    pass


class BoundedReader:
    def __init__(self, source):
        self.source = source
        self.remaining = MAX_STREAM

    def read(self, size):
        data = self.source.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise PackageError("decompressed archive exceeds the size limit")
        return data


def member_path(name):
    if not isinstance(name, str):
        raise PackageError(f"unsafe archive path: {name!r}")
    parts = name.split("/")
    if (
        parts[0] != "temp"
        or any(part in {"", ".", ".."} for part in parts)
        or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', name)
        or any(part.endswith((".", " ")) or is_reserved(part) for part in parts)
        or len(name.encode("utf-8")) > 1024
        or len(parts) > 32
    ):
        raise PackageError(f"unsafe archive path: {name!r}")
    return name


def read_archive(path, destination=None, *, capture_project=False, links=None):
    """Check paths while streaming and hash each logical regular file."""
    manifest = {}
    regular = set()
    folded_names = set()
    project = None
    with gzip.open(path, "rb") as compressed:
        reader = BoundedReader(compressed)
        with tarfile.open(fileobj=reader, mode="r|") as archive:
            for member in archive:
                name = member_path(member.name)
                if len(manifest) >= MAX_MEMBERS:
                    raise PackageError("archive has too many members")
                if name.casefold() in folded_names:
                    raise PackageError(f"duplicate archive path: {name}")
                folded_names.add(name.casefold())
                parent, _, _ = name.rpartition("/")
                if parent and (parent not in manifest or manifest[parent] is not None):
                    raise PackageError(f"missing directory before {name}")
                if name == "temp" and not member.isdir():
                    raise PackageError("temp must be a directory")
                target = destination / name if destination is not None else None
                if member.isdir() and member.size == 0:
                    if target is not None:
                        target.mkdir()
                    manifest[name] = None
                elif member.islnk() and member.size == 0:
                    link = member_path(member.linkname)
                    if name == PROJECT or link not in regular:
                        raise PackageError(f"invalid hard-link target for {name}: {link}")
                    if target is not None:
                        os.link(destination / link, target)
                    manifest[name] = manifest[link]
                    if links is not None:
                        links[name] = link
                elif member.type in {tarfile.REGTYPE, tarfile.AREGTYPE} and not member.issparse():
                    limit = MAX_PROJECT if name == PROJECT else MAX_FILE
                    if not 0 <= member.size <= limit:
                        raise PackageError(f"file size exceeds limit: {name}")
                    digest = hashlib.sha256()
                    with archive.extractfile(member) as source:
                        if name == PROJECT and capture_project:
                            project = source.read()
                            digest.update(project)
                        else:
                            if target is not None:
                                with target.open("xb") as output:
                                    for data in iter(lambda: source.read(CHUNK), b""):
                                        output.write(data)
                                        digest.update(data)
                            else:
                                for data in iter(lambda: source.read(CHUNK), b""):
                                    digest.update(data)
                    manifest[name] = digest.hexdigest()
                    regular.add(name)
                else:
                    raise PackageError(f"unsupported archive member: {name} ({member.type!r})")
        # Read through the gzip trailer to validate its CRC and size.
        while reader.read(CHUNK):
            pass
    if PROJECT not in regular:
        raise PackageError(f"missing regular file: {PROJECT}")
    return manifest, project


def unpack(source, destination):
    if os.path.lexists(destination):
        raise PackageError(f"destination already exists: {destination}")
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        tree = Path(staging) / "tree"
        tree.mkdir()
        read_archive(source, tree)
        # Reserve the name without replacing an existing destination.
        destination.mkdir()
        try:
            (tree / "temp").rename(destination / "temp")
        except OSError:
            destination.rmdir()
            raise


def normalize_metadata(info):
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o755 if info.isdir() else 0o644
    return info


def extract_layout(path):
    links = {}
    manifest, _ = read_archive(path, links=links)
    directories = sorted(name for name, digest in manifest.items() if digest is None)
    return {"directories": directories, "hardlinks": links}


def same_file_bytes(left, right):
    with left.open("rb") as a, right.open("rb") as b:
        while True:
            first, second = a.read(CHUNK), b.read(CHUNK)
            if first != second:
                return False
            if not first:
                return True


def pack(source, destination, layout=None):
    if os.path.lexists(destination):
        raise PackageError(f"destination already exists: {destination}")
    if source.is_symlink() or not source.is_dir():
        raise PackageError("input must be an extracted directory")
    if destination.parent.resolve().is_relative_to(source.resolve()):
        raise PackageError("output must be outside the input directory")
    directories, links = set(), {}
    if layout is not None:
        data = json.loads(layout.read_text(encoding="utf-8"), object_pairs_hook=unique_json_keys)
        if not isinstance(data, dict) or set(data) != {"directories", "hardlinks"} or not (
            isinstance(data["directories"], list) and isinstance(data["hardlinks"], dict)
        ):
            raise PackageError("invalid layout manifest")
        directories = {member_path(path) for path in data["directories"]}
        links = {member_path(path): member_path(target) for path, target in data["hardlinks"].items()}
        if any(path == PROJECT or path == target or target in links for path, target in links.items()):
            raise PackageError("invalid layout hard-link mapping")
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        output = Path(staging) / "output.ent"
        with output.open("xb") as raw, gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", mtime=0
        ) as compressed, tarfile.open(fileobj=compressed, mode="w|") as archive:
            paths = {}
            for path in islice(source.rglob("*"), MAX_MEMBERS + 1):
                name = member_path(path.relative_to(source).as_posix())
                info = path.lstat()
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    raise PackageError(f"unsupported input file type: {name}")
                paths[name] = info
            names = paths.keys() | directories
            if len(names) > MAX_MEMBERS:
                raise PackageError("input has too many members")
            for name, target in links.items():
                if (
                    name not in paths or target not in paths
                    or not stat.S_ISREG(paths[name].st_mode)
                    or not stat.S_ISREG(paths[target].st_mode)
                ):
                    raise PackageError(f"layout hard link needs two regular files: {name} -> {target}")
                if not same_file_bytes(source / name, source / target):
                    raise PackageError(f"layout hard-link bytes differ: {name} -> {target}")
            inodes = set()
            total = 0
            for name in sorted(names - links.keys()):
                info = paths.get(name)
                if name in directories and info is not None and not stat.S_ISDIR(info.st_mode):
                    raise PackageError(f"layout expects a directory: {name}")
                if info is None:
                    entry = tarfile.TarInfo(name)
                    entry.type = tarfile.DIRTYPE
                    archive.addfile(normalize_metadata(entry))
                    continue
                if stat.S_ISREG(info.st_mode):
                    limit = MAX_PROJECT if name == PROJECT else MAX_FILE
                    inode = (info.st_dev, info.st_ino)
                    if layout is not None or name == PROJECT or inode not in inodes:
                        total += info.st_size
                    inodes.add(inode)
                    if info.st_size > limit or total > MAX_STREAM:
                        raise PackageError(f"input exceeds size limit: {name}")
                # An explicit layout is the authority for hard links in a Git checkout.
                archive.dereference = layout is not None or name == PROJECT
                archive.add(source / name, arcname=name, recursive=False, filter=normalize_metadata)
            for name, target in sorted(links.items()):
                entry = tarfile.TarInfo(name)
                entry.type = tarfile.LNKTYPE
                entry.linkname = target
                archive.addfile(normalize_metadata(entry))
        read_archive(output)
        os.link(output, destination)


def compare(first, second):
    left_links, right_links = {}, {}
    left, _ = read_archive(first, links=left_links)
    right, _ = read_archive(second, links=right_links)
    removed = sorted(left.keys() - right.keys())
    added = sorted(right.keys() - left.keys())
    changed = sorted(name for name in left.keys() & right.keys() if left[name] != right[name])
    for label, paths in (("missing", removed), ("added", added), ("changed", changed)):
        for path in paths:
            print(f"{label}: {path}", file=sys.stderr)
    if removed or added or changed:
        raise PackageError("archive paths or contents differ")
    def groups(links):
        members = {}
        for name, target in links.items():
            members.setdefault(target, {target}).add(name)
        return {frozenset(group) for group in members.values()}

    if groups(left_links) != groups(right_links):
        raise PackageError("archive hard-link groups differ")
    files = sum(value is not None for value in left.values())
    print(f"identical: {files} file SHA-256 hashes and {len(left) - files} directory paths and {len(left_links)} hard links")


def unique_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackageError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def reject_constant(value):
    raise PackageError(f"invalid JSON constant: {value}")


def object_list(value, label):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise PackageError(f"{label} must be an array of objects")
    return value


def validate(path):
    manifest, data = read_archive(path, capture_project=True)
    project = json.loads(
        data.decode("utf-8-sig"), object_pairs_hook=unique_json_keys, parse_constant=reject_constant
    )
    if not isinstance(project, dict):
        raise PackageError("project.json must be a JSON object")
    builtin_count = 0
    resource_count = 0
    errors = []
    for index, obj in enumerate(object_list(project.get("objects"), "objects")):
        label = f"objects[{index}]"
        sprite = obj.get("sprite", {})
        if not isinstance(sprite, dict):
            raise PackageError(f"{label}.sprite must be an object")
        for kind in ("pictures", "sounds"):
            location = f"{label}.sprite.{kind}"
            ids = set()
            for item, res in enumerate(object_list(sprite.get(kind, []), location)):
                field = f"{location}[{item}]"
                identifier = res.get("id")
                if not isinstance(identifier, str) or not identifier or identifier in ids:
                    errors.append(f"{field}: missing or duplicate resource ID {identifier!r}")
                else:
                    ids.add(identifier)
                url = res.get("fileurl")
                if isinstance(url, str) and url.startswith(BUILTIN):
                    member_path("temp/" + url.removeprefix(BUILTIN))
                    builtin_count += 1
                else:
                    group = "image" if kind == "pictures" else "sound"
                    if not isinstance(url, str) or not re.fullmatch(
                        rf"temp/[0-9a-z]{{2}}/[0-9a-z]{{2}}/{group}/[^/]+", url
                    ) or manifest.get(member_path(url)) is None:
                        errors.append(f"{field}: missing or invalid packaged resource {url!r}")
                    else:
                        resource_count += 1
            selected = obj.get("selectedPictureId")
            if kind == "pictures" and (selected is not None or ids):
                if not isinstance(selected, str) or selected not in ids:
                    errors.append(f"{label}.selectedPictureId: unknown picture {selected!r}")
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        raise PackageError(f"{len(errors)} resource integrity error(s)")
    print(f"valid project JSON and {resource_count} packaged resource references")
    print(f"Entry built-in resource references awaiting runtime check: {builtin_count}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, arguments in (
        ("unpack", ("archive", "directory")),
        ("pack", ("directory", "archive")),
        ("compare", ("original", "repacked")),
        ("validate", ("archive",)),
        ("layout", ("archive",)),
    ):
        subparser = commands.add_parser(name)
        for argument in arguments:
            subparser.add_argument(argument, type=Path)
        if name == "pack":
            subparser.add_argument("--layout", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "unpack":
            unpack(args.archive, args.directory)
        elif args.command == "pack":
            pack(args.directory, args.archive, args.layout)
        elif args.command == "compare":
            compare(args.original, args.repacked)
        elif args.command == "layout":
            print(json.dumps(extract_layout(args.archive), indent=2, sort_keys=True))
        else:
            validate(args.archive)
    except (OSError, EOFError, ValueError, RecursionError, tarfile.TarError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
