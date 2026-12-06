# Post-User-Test-2 follow-up (not a test candidate yet)

User Test 1 `fc96b183…3cfc` and User Test 2 `a84cdd35…de03` stay frozen. This branch adds two
lead-requested policy patches and builds a **separate** candidate:

`06-system.ent` = `f47390ab666a960672d1beb8c85dfee7663043144d83fdd1167d9a43b8ddccb7`
(`04-phone` `8a517edb…b023`, `05-messages` `1f6abb0f…8639`; same baseline, policy and ringtone).

| Patch | Behaviour |
| --- | --- |
| `240_phone_music_last_action` | The call's own pause/resume casts (14) are bracketed by the local marker `전화 음악 자체 조작`. Any 음악 재생/일시정지/다음/이전 signal received while a call is active and the marker is 0 clears `전화 음악 재개`, so the music state the user left is kept at call end. |
| `340_messages_overflow_notice` | The 100-entry pending bound is unchanged. An arrival over the bound increments the local `문자 누락 수`; the title reads `문자 · 놓친 메시지 N건` while N > 0. Tapping the title dismisses it; a fresh boot resets it. |

Verify with (accepts the two new zero-initialised scalars; `--phase3` alone rejects them as
unreviewed; `--followup` implies the Phase 3 checks):

```sh
python3 tools/verify_usertest.py BASELINE.ent 06-system.ent --followup \
  --expected-sha256 f47390ab666a960672d1beb8c85dfee7663043144d83fdd1167d9a43b8ddccb7
```

Runtime (Claude-run, local EntryJS, injected events): `entryjs-edge.mjs` normative 22/22,
invariant 11/11 (new P9a–d, M7; B2 also checks both scalars reset on boot); stress cases added
after review: M8a pending bound 99/100/101 → pending/dropped `[99,0] [100,0] [100,1]` PASS, M8b
dismiss + over-bound arrival in one frame keeps the title equal to the counter PASS, M8c the
counter and title survive leaving and re-entering `mesg` (info), P9e (info, see Limits); latest full run (`EDGE_ONLY=PMVBA`) normative 23/23,
invariant 12/12. **Open:** in 2 of 5 full runs M7 timed out; the recurrence showed the counter
at 12 instead of 10, i.e. two more arrivals counted over the bound. M7/M8 now wait for an empty
pending queue before starting and print `pendingAtStart`; 3/3 full runs passed after that, all
with `pendingAtStart=0`, so leftover queued arrivals are a hypothesis, not a confirmed cause; `entryjs-system.mjs`
pass; `entryjs-smoke.mjs` with phase 3/real timeout/touch pass (2/2 reruns; one earlier run
failed before the project started because the player's debug panel covered `#start-gate`).

Scope of 340: it counts only arrivals that reach the receiver in `mesg` while 100 are already
pending. Entry delivers signals only to the current scene, so an arrival raised while another
scene is shown is not received and not counted (EDGE M4). The title text is kept as built so the
candidate bytes do not change.

Known pre-existing bug in this candidate too: Enter while the shell prints stops the project
(#42, EDGE K1/K3). It is fixed only in the separate candidate on `claude/shell-print-lock`.

Limits: manual music control during a call is only reachable through signals today (the music
app's buttons are in another scene, and leaving the call scene ends the call). A manual action
in the same frame as the call's own cast is not distinguished by design; in this player (EDGE
P9e) a manual pause raised in the incoming call's frame was still handled as manual (music stayed
paused, resume flag 0), but that depends on Entry's thread order and is not guaranteed. Not verified: official
Offline import/re-save, audible sound, physical touch.
