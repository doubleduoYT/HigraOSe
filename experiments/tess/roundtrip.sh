#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  echo "usage: $0 TESS_DIR ORIGINAL_ENT NEW_OUTPUT_DIR" >&2
  exit 2
fi

upstream="$(realpath "$1")"
original="$(realpath "$2")"
output="$(realpath -m "$3")"
experiment="$(dirname "$(realpath "$0")")"
expected_commit=f38c1509e164c5cc836770297989983eaeb4aa90
expected_sha=ca23cd1740eb48ccc877cd3b230aeb4144fbf34cc0a697253ae29036d32845df

test "$(git -C "$upstream" rev-parse HEAD)" = "$expected_commit"
git -C "$upstream" diff HEAD --exit-code --quiet
printf '%s  %s\n' "$expected_sha" "$original" | sha256sum --check --strict
mkdir "$output"
cp "$original" "$output/original.ent"
cd "$upstream"

time -p node packages/cli/index.ts decompile "$output/original.ent" \
  --warnings --keep-svg -o "$output/decompiled"
time -p node packages/cli/index.ts check "$output/decompiled/main.tess"
time -p node packages/cli/index.ts build "$output/decompiled/main.tess" \
  --strict -o "$output/rebuilt.ent"
python3 "$experiment/compare.py" "$output/original.ent" "$output/rebuilt.ent" > "$output/comparison.json"
cat "$output/comparison.json"
