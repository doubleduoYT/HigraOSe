#!/usr/bin/env python3
"""Run the strict Entry analyzer and optionally compare its JSON reports."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("repacked", nargs="?", type=Path)
    parser.add_argument("--allow-missing", action="store_true")
    args = parser.parse_args()
    inspector = Path(__file__).with_name("ent_inspect.py")
    if not inspector.is_file():
        message = "ent_inspect.py is missing (#4)"
        if args.allow_missing:
            print(f"::notice::{message}")
            return
        parser.exit(1, f"error: {message}\n")

    def report(path):
        output = subprocess.check_output(
            [sys.executable, str(inspector), str(path), "--strict", "--json"],
            encoding="utf-8",
        )
        data = json.loads(output)
        archive = data.get("archive")
        if isinstance(archive, dict):
            for field in ("path", "sha256", "bytes"):
                archive.pop(field, None)
        return json.dumps(data, ensure_ascii=False, sort_keys=True)

    try:
        original = report(args.original)
        if args.repacked is not None and original != report(args.repacked):
            parser.exit(1, "error: static analysis reports differ\n")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"error: static analysis failed: {error}\n")
    print("strict static analysis passed" if args.repacked is None else "static analysis reports match")


if __name__ == "__main__":
    main()
