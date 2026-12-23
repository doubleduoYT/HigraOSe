# Canonical private Entry build

The single pipeline is `tools/ent_patch.py pipeline` with `patches/pipeline.json`. It uses #30's shared policy and the data-only SHA-256 `ea9c25f07bbf13d67c3c3624656291e18adaa3443dbd5cadbe4d102fe94dae59`. The prior separate Codex orchestration in #7 is superseded by this path once integrated. Preserve it in the earlier branch as handoff history.

```sh
umask 077
python3 tools/ent_sanitize.py /private/original.ent privacy/policy.json /private/data-only.ent
python3 tools/ent_privacy.py verify /private/original.ent /private/data-only.ent --policy privacy/policy.json
python3 tools/ent_patch.py pipeline /private/data-only.ent /private/new-candidate-dir \
  --ringtone /private/HG-Incoming-Call.mp3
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

Official Offline 2.1.37 has no attached Linux binary on GitHub; the upstream package defines Windows/macOS packaging and the official download page did not advertise Linux. Use a supported Windows/macOS host for #18 offline import/re-save, or evaluate a separate Linux source build. #18 still needs layout, hitboxes, modal cancellation during navigation, timeout duration and visuals, audio interaction, and saved-state checks. Incoming calls use HG OS 2 Beta v2.0.6’s existing `HG Incoming Call (1).mp3`. Only the SHA-pinned asset is injected at the phone stage. The build requires that file locally. Both apps remain local and the existing music service and transition animation are preserved.

The new app patches use the #31/#32 state schemas and one #28 catalog. Contact fields become parallel local ID, number, and label lists. The native contract uses history caps of 20 calls and 100 messages, with a 100-unit message length limit from the Claude design. Phone status and recent outcome are rendered; messenger shows the selected conversation and one navigable message bubble at a time. Older experimental Python hooks remain on their branches.

## Previous validated build (before the first user test)

| Stage | Cumulative SHA-256 | Independent SHA-256 |
| --- | --- | --- |
| privacy | `95726964dc2148dbd8fd33136f939fe63819f465dbd96540dc8a6359c2f8f31a` | `95726964dc2148dbd8fd33136f939fe63819f465dbd96540dc8a6359c2f8f31a` |
| shell | `75d0d6919f88b3f752b1ce6e0388e3eb6a0d5d1cddfc91b8d8c42e4db3bc5b86` | `ec2ab99e7e6b0dbf8f86b194922dcab2d9d8c7f95c64b65f6af449aa9cdde367` |
| communications | `1e4d28ddbd69b31ce1f954cc5fd7964b8dc47e9fa0b69270570a81cabb4796c3` | `184062a105ae8b9f1c280605952b9da3cdebcb65869682b1ee2cd06012c3a50a` |
| phone | `722a6114ed4d0126ff7cef3416f7283dc8f1e3d9acbd906363676df33c8d2bec` | `42f3f50802d2fd033590c9ea7f077ad5dce7e9594513f32a77acd9973d47990d` |
| messages | `fa472051c6025ee0a8ee1a21196bda82aa7e48391a963f3a7ed42a0a381236cb` | `87c0d71d586f8d0e31c48cfee14801b6b993189e4fd35e53b6dabbb039595f3d` |

Strict block/reference checks and package resource validation passed on all 10 archives. The full candidate produced the same bytes when built through the pipeline or by applying the complete ordered patch set once. EntryJS passed simulated incoming/answer/end, outgoing acceptance, compose/send, page navigation, deletion, leaving a conversation, simulated reception, and marking it read. External fonts were blocked in the isolated browser check. This is a private test candidate, pending official editor validation and approval.

For the first user test see [USERTEST.md](../integration/USERTEST.md). Extract the ringtone privately from the original HG OS 2 archive at the path pinned in pipeline.json. Do not add the original archive or standalone media to Git. Run `python3 tools/verify_usertest.py /private/data-only.ent /private/new-candidate-dir/05-messages.ent` to check fresh state and compare existing scenes, assets and unrelated scripts.

## Input stage (`07-input.ent`, #42, #44)

`input` runs after `system` and leaves stages 1–6 byte-identical (#43 stays `2d6e3ca8…`).
It routes shell keys through an ordered bounded queue (430, #42; see `integration/KEY_QUEUE.md`)
and runs one shell command at a time from the keyboard or the mobile input box (440, #44; see
`integration/SHELL_LOCK.md`). Its standalone file applies the `shell` stage first, because 440
changes the mobile input handlers that stage adds. The `--key-queue` scope covers both.
Verify with `python3 tools/verify_usertest.py BASELINE 07-input.ent --key-queue --expected-sha256 HASH`.

## UI stage (`07-ui.ent`, #22 #23 redesign)

The `ui` stage runs after `system` and leaves stages 1–6 byte-identical (the #43 candidate keeps
its SHA-256). It adds the pictures listed in `assets/comm-ui/manifest.json`: each file's SHA-256
and size are checked before it is written to `temp/aa/bb/image/` and `temp/aa/bb/thumb/`.
All pictures are original (drawn with PIL by `assets/comm-ui/build.py`); no HG OS 2 artwork.
Verify with `python3 tools/verify_usertest.py BASELINE 07-ui.ent --comm-ui --expected-sha256 HASH`.

In the UT3 integration build the stages run `system`, `input`, `ui`: the UI file is `08-ui.ent`
and is verified with both `--key-queue --comm-ui`.
