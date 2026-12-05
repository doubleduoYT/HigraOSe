#!/usr/bin/env bash
# Run locally after authenticating gh; pass the directory containing all original .ent files.
set -euo pipefail
repo=doubleduoYT/HigraOSe
tag=entry-originals
root="${1:-$HOME/storage/shared}"
command -v gh >/dev/null || { echo "Install GitHub CLI (gh) first." >&2; exit 1; }
gh auth status
[[ -d "$root" ]] || { echo "Directory not found: $root" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
assets=()
while IFS='|' read -r original asset hash; do
  file=$(find -L "$root" -type f -name "$original" -print -quit 2>/dev/null || true)
  [[ -n "$file" ]] || { echo "Missing: $original" >&2; exit 1; }
  cp -- "$file" "$tmp/$asset"
  printf '%s  %s\n' "$hash" "$tmp/$asset" | sha256sum -c -
  assets+=("$tmp/$asset")
done <<'MANIFEST'
HG OS v1_5_7.ent|HG-OS-v1.5.7.ent|e8cbd5026fb3c7656971fa99e652f8be6db4939f768d14196be7c03182afe200
HG OS_ v1_7_3.ent|HG-OS-Plus-v1.7.3.ent|246a8d95c233eeca66fc8a082b0b937a13a5114d5d0e40aa8c3e68642f48810d
HG OS Advanced v1_9_6.ent|HG-OS-Advanced-v1.9.6.ent|852fd0621a8f944684a7928fe7fd1568f0925f15a97c227df461de8fbae30000
HG OS 2 Beta _v2_0_6_(3).ent|HG-OS-2-Beta-v2.0.6.ent|3cff1aee69d36255e8bfdf8792d321af93af12effa177700f1441608a4c5748b
HigraOS Beta v0_4_3e.ent|HigraOS-Beta-v0.4.3e.ent|6ef991a3333b4ff162f4621a2789ce281adc67b9c9460a25557c13ae3e1bad7f
MANIFEST
if gh release view "$tag" -R "$repo" >/dev/null 2>&1; then
  echo "Release already exists; inspect it before changing any assets." >&2
  exit 1
fi
gh release create "$tag" "${assets[@]}" -R "$repo" --target develop --title "HG OS / HigraOSe original Entry archives" --notes "Five original Entry exports, 2024-series history through HigraOS Beta v0.4.3e. Preserved byte-for-byte. Archive collection, not a stable software release." --prerelease
gh release view "$tag" -R "$repo" --json url,assets
