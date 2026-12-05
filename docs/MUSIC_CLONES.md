# MusicService / MusicSpectrumDriver clones (static)

Generated with `tools/ent_clone_diff.py` (read-only). **Static analysis only.** Nothing was rewritten or re-synchronised, and no runtime behaviour was inferred from it.

| Archive | MusicService | MusicSpectrumDriver |
| --- | --- | --- |
| original v0.4.3e (`ca23cd17…45df`) | 16 clones, 2 variants | 16 clones, 1 variant |
| User Test 2 `a84cdd35…de03` | same as original | same |
| Follow-up `f47390ab…ccb7` | same as original | same |

Details (v0.4.3e and both candidates):

- **MusicService.** The 15 clones in boot, welcome, home, call, mesg, shell, more, powerMenu, lock and HGAI1–6 are identical: 5 threads, 440 blocks. The `music` scene clone shares 4 of the 5 threads. Its `when_scene_start` thread has 26 more blocks (134 → 160): one inserted `_if` that reads a variable and the project timer and sets a variable. This is the only script difference.
- **Resources.** The 16 clones reference 64 sound/picture member paths but only 4 distinct audio contents, 21,516,459 bytes in total. The archive stores each content once and uses hard links for the other paths, so the copies cost no extra storage. Runtime memory per scene was **not** measured.
- **MusicSpectrumDriver.** All 16 clones are identical (1 thread, 128 blocks).
- The project patches (privacy, shell, communications, system, 230/330, 240/340) do not change any clone.

Implications (proposals, not done):

- Any future change to MusicService has to be made in all 16 copies. The music-scene copy has to keep its extra `_if`. Run `ent_clone_diff.py --strict` after such a change. The expected result is exactly the two known variants.
- An automatic sync tool would have to preserve the music-scene difference. It is out of scope until the lead approves structural changes.

Other names used in more than one scene (`--names '*'`) are `bg1` (4 clones, 4 variants) and `time` (2 clones, 2 variants). They are scene-specific by design and were not reviewed further.
