#!/usr/bin/env bash
# Historical upload helper retired: the six archives have been uploaded already.
# Do not accidentally publish the old 359 MB alternate baseline.
set -euo pipefail
repo=doubleduoYT/HigraOSe
tag=entry-originals
if gh release view "$tag" -R "$repo" >/dev/null 2>&1; then
  echo 'Original archives already published. See archives/README.md for verification.'
  gh release view "$tag" -R "$repo"
else
  echo 'Release unavailable. Investigate before uploading or replacing any originals.' >&2
  exit 1
fi
