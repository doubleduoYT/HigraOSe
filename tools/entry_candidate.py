#!/usr/bin/env python3
"""Build and hash private Entry candidate stages using a reviewed patch checkout."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from ent_sanitize import sha256

STAGES = {
    "privacy": ("ki017-no-nickname-collection", "guest-display"),
    "shell": ("ki004-mobile-shell-input", "mobile-shell-modal-guard", "ki009-debug-overlay",
              "ki005-keyboard-modifiers", "ki008-lock-command", "ki006-dedupe-and-version"),
    "contacts": ("local-contacts",),
    "phone": ("local-phone-scene",),
    "messages": ("local-messages-scene",),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="data-only sanitized .ent")
    parser.add_argument("sha256", help="independently checked data-only SHA-256")
    parser.add_argument("runner", type=Path, help="reviewed local ent_patch.py checkout root")
    parser.add_argument("output", type=Path, help="new private directory")
    parser.add_argument("--through", choices=("privacy", "shell", "apps"), default="apps")
    parser.add_argument("--apps", choices=("both", "phone", "messages"), default="both")
    args = parser.parse_args()
    if not re.fullmatch("[a-f0-9]{64}", args.sha256) or sha256(args.baseline) != args.sha256:
        parser.exit(1, "error: data-only input SHA-256 mismatch\n")

    args.output.mkdir(mode=0o700)
    parent = args.baseline
    records = {"data": args.sha256}
    stages = ["privacy"]
    if args.through != "privacy":
        stages.append("shell")
    if args.through == "apps":
        stages.append("contacts")
        stages.extend(("phone", "messages") if args.apps == "both" else (args.apps,))

    def checked(program, arguments, label):
        result = subprocess.run([sys.executable, str(program), *map(str, arguments)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            parser.exit(1, f"error: {label} failed during {stage}; inspect privately\n")

    for index, stage in enumerate(stages, 1):
        candidate = args.output / f"{index:02}-{stage}.ent"
        flags = [item for patch in STAGES[stage] for item in ("--patch", patch)]
        checked(args.runner / "tools/ent_patch.py", ["apply", parent, candidate, *flags], "patch")
        candidate.chmod(0o600)
        checked(Path(__file__).with_name("ent_package.py"), ["validate", candidate], "resource validation")
        checked(args.runner / "tools/ent_inspect.py", [candidate, "--strict", "--json"], "strict inspection")
        records[stage] = sha256(candidate)
        parent = candidate

    (args.output / "manifest.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
