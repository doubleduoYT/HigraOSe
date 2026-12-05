# Canonical private Entry build

The single pipeline is `tools/ent_patch.py pipeline` with `patches/pipeline.json`. It uses #30's shared policy and the data-only SHA-256 `ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59`. The prior separate Codex orchestration in #7 is superseded by this path once integrated. Preserve it in the earlier branch as handoff history.

```sh
umask 077
python3 tools/ent_sanitize.py /private/original.ent privacy/policy.json /private/data-only.ent
python3 tools/ent_privacy.py verify /private/original.ent /private/data-only.ent --policy privacy/policy.json
python3 tools/ent_patch.py pipeline /private/data-only.ent /private/new-candidate-dir
for candidate in /private/new-candidate-dir/*.ent; do
  python3 tools/ent_inspect.py "$candidate" --strict --json >/dev/null
  python3 tools/ent_package.py validate "$candidate"
done
```

The input SHA and all registered patch IDs are checked before generating output. The manifest lists the cumulative privacy, shell, contacts, phone and messages files plus independently testable stage files. Phone and messages each apply contacts to their independent files. The cumulative file is `05-messages.ent`. A missing, unexpected or failing patch does not produce a complete candidate directory. Publish neither source nor candidates before approval. Never reuse a project saved after an interactive session as the release candidate. Generate a fresh archive using the pinned pipeline.

## Runtime

Unpack the private cumulative archive with `ent_package.py`, and use the pinned Tess checkout `f38c1509e164c5cc836770297989983eaeb4aa90` only as a local EntryJS 4.0.22 player. The candidate code is native Entry. The smoke test supplies fixed player dependencies, routes project data only to loopback, and blocks app API traffic. It exercises native scene events and modal input with synthetic content. It does not exercise official editor file import, physical pointer hitboxes or re-save.

```sh
node integration/entryjs-smoke.mjs /path/to/pinned-tess /path/to/playwright/index.mjs \
  /usr/bin/chromium /private/unpacked-candidate
```

Official Offline 2.1.37 has no attached Linux binary on GitHub; the upstream package defines Windows/macOS packaging and the official download page did not advertise Linux. Use a supported Windows/macOS host for #18 offline import/re-save, or evaluate a separate Linux source build. #18 still needs layout, hitboxes, modal cancellation during navigation, timeout duration and visuals, audio interaction, and saved-state checks. Incoming calls use a visible prompt pending the ringtone/asset choice. Both apps remain local and the existing music service and transition animation are preserved.

The new app patches use the #31/#32 state schemas and one #28 catalog. Contact fields become parallel local ID, number, and label lists. The native contract uses history caps of 20 calls and 100 messages, with a 100-unit message length limit from the Claude design. Phone status and recent outcome are rendered; messenger shows the selected conversation and one navigable message bubble at a time. Older experimental Python hooks remain on their branches.
