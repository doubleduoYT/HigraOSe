#!/usr/bin/env python3
"""Extract, package, compare and validate HigraOSe Entry archives."""
import argparse
import gzip
import hashlib
import json
from itertools import islice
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
    parts = name.split("/")
    if (
        parts[0] != "temp"
        or any(part in {"", ".", ".."} for part in parts)
        or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', name)
        or any(part.endswith((".", " ")) or PureWindowsPath(part).is_reserved() for part in parts)
        or len(name.encode("utf-8")) > 1024
        or len(parts) > 32
    ):
        raise PackageError(f"unsafe archive path: {name!r}")
    return name


def read_archive(path, destination=None, *, capture_project=False):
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
            tree.replace(destination)
        except OSError:
            destination.rmdir()
            raise


def normalize_metadata(info):
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    info.mode = 0o755 if info.isdir() else 0o644
    return info


def pack(source, destination):
    if os.path.lexists(destination):
        raise PackageError(f"destination already exists: {destination}")
    if source.is_symlink() or not source.is_dir():
        raise PackageError("input must be an extracted directory")
    if destination.parent.resolve().is_relative_to(source.resolve()):
        raise PackageError("output must be outside the input directory")
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        output = Path(staging) / "output.ent"
        with output.open("xb") as raw, gzip.GzipFile(
            filename="", fileobj=raw, mode="wb", mtime=0
        ) as compressed, tarfile.open(fileobj=compressed, mode="w|") as archive:
            paths = sorted(islice(source.rglob("*"), MAX_MEMBERS + 1))
            if len(paths) > MAX_MEMBERS:
                raise PackageError("input has too many members")
            inodes = set()
            total = 0
            for path in paths:
                name = member_path(path.relative_to(source).as_posix())
                info = path.lstat()
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    raise PackageError(f"unsupported input file type: {name}")
                if stat.S_ISREG(info.st_mode):
                    limit = MAX_PROJECT if name == PROJECT else MAX_FILE
                    inode = (info.st_dev, info.st_ino)
                    if name == PROJECT or inode not in inodes:
                        total += info.st_size
                    inodes.add(inode)
                    if info.st_size > limit or total > MAX_STREAM:
                        raise PackageError(f"input exceeds size limit: {name}")
                # Keep project.json regular even if its inode is shared in the source.
                archive.dereference = name == PROJECT
                archive.add(path, arcname=name, recursive=False, filter=normalize_metadata)
        read_archive(output)
        os.link(output, destination)


def compare(first, second):
    left, _ = read_archive(first)
    right, _ = read_archive(second)
    removed = sorted(left.keys() - right.keys())
    added = sorted(right.keys() - left.keys())
    changed = sorted(name for name in left.keys() & right.keys() if left[name] != right[name])
    for label, paths in (("missing", removed), ("added", added), ("changed", changed)):
        for path in paths:
            print(f"{label}: {path}", file=sys.stderr)
    if removed or added or changed:
        raise PackageError("archive paths or contents differ")
    files = sum(value is not None for value in left.values())
    print(f"identical: {files} file SHA-256 hashes and {len(left) - files} directory paths")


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
    ):
        subparser = commands.add_parser(name)
        for argument in arguments:
            subparser.add_argument(argument, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "unpack":
            unpack(args.archive, args.directory)
        elif args.command == "pack":
            pack(args.directory, args.archive)
        elif args.command == "compare":
            compare(args.original, args.repacked)
        else:
            validate(args.archive)
    except (OSError, EOFError, ValueError, RecursionError, tarfile.TarError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
