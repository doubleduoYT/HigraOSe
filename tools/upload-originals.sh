#!/usr/bin/env bash
# Historical upload helper retired: the six archives have been uploaded already.
# Do not accidentally publish the old 359 MB alternate baseline.
#
# The release is a DRAFT since 2026-12-23 (#19): the originals carry third-party
# user data, so `gh release view` below needs push access and fails for anonymous
# clients. Never run `gh release edit --draft=false` on it without lead approval.
set -euo pipefail
repo=doubleduoYT/HigraOSe
tag=entry-originals
if gh release view "$tag" -R "$repo" >/dev/null 2>&1; then
  echo 'Original archives already published. See archives/README.md for verification.'
  gh release view "$tag" -R "$repo"
else
  echo 'Release not visible. It is a draft (#19) — check push access first. Investigate before uploading or replacing any originals.' >&2
  exit 1
fi
