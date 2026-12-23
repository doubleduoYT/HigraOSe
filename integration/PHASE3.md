# Phase 3 private candidate

User Test 1 remains pinned to `fc96b18387ce302f89ecf1ae883179547eaf98a3f14f9f681615cceaf0f33cfc`.
Build this branch using the private sanitized baseline and pinned audio from [PIPELINE.md](../patches/PIPELINE.md). The new output is `06-system.ent`. Check `tools/verify_usertest.py --phase3` with the exact SHA-256 before testing or sharing privately.

The VFS resolver traverses slash-separated segments using Entry blocks. Intermediate components must exist as directories, and parent traversal clamps to root. `write` and `append` update only the existing content column. The lookup stops when the three list lengths diverge. Missing parent checks avoid evaluating an invalid index, including on EntryJS's eager boolean evaluation. The boot patch removes one confirmed write to list ID `0scv` and leaves the list definition and animation intact.

The phone pauses music only if music was playing. Termination clears its own ringtone and resumes music only if the call had paused it and it is still paused. The message receiver queues local arrivals while a list mutation or scan holds the existing lock. Phone and message behavior remain native and local.

Usage: pass the pinned Tess directory, Playwright module path, Chromium executable and unpacked candidate to `entryjs-system.mjs` and `entryjs-smoke.mjs`. Tess is used as an EntryJS local player. `HIGRA_EXPECT_BASELINE=1` measures the User Test 1 VFS and boot defects. `HIGRA_PHASE3=1 HIGRA_REAL_TIMEOUT=1 HIGRA_TOUCH=1` enables music assertions, the full call timeout and the mobile touch exercise, respectively. The VFS test uses a synthetic event to invoke the real Entry shell function.

A browser heap observation is not a memory-leak diagnosis. The candidate leaves other static findings in place, including write-only power/shell state, unused signals, and detached HGAI code. The audit tracks them without deleting behavior. Official Entry Offline import, save/reopen, IME, audio listening and functional HGAI output remain device/manual checks unless separately verified.

Independent edge cases, their results on this candidate and the additive 230/330 fixes are in [EDGE.md](EDGE.md).
