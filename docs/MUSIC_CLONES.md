# MusicService / MusicSpectrumDriver clones (static)

Generated with `tools/ent_clone_diff.py` (read-only). **Static analysis only.** Nothing was rewritten or re-synchronised, and no runtime behaviour was inferred from it.

| Archive | MusicService | MusicSpectrumDriver |
| --- | --- | --- |
| original v0.4.3e (`ca23cd17…45df`) | 16 clones, 2 variants | 16 clones, 1 variant |
| User Test 2 `a84cdd35…de03` | same as original | same |
| Follow-up `f47390ab…ccb7` | same as original | same |

Details (v0.4.3e and both candidates):

- **MusicService.** The 15 clones in boot, welcome, home, call, mesg, shell, more, powerMenu, lock and HGAI1–6 are identical: 5 threads, 440 blocks. The `music` scene clone shares 4 of the 5 threads. Its `when_scene_start` thread has 26 more blocks (134 → 160): one inserted `_if` that reads a variable and the project timer and sets a variable. This is the only script difference.
- **Resources.** The 16 clones reference 64 sound/picture member paths but only 4 distinct audio contents, 21,516,459 payload bytes in total. The archive stores each content once and uses hard links for the other paths, so the copies add no payload bytes (each link still has a tar header). One picture per clone is a built-in library file outside `temp/` and is compared by path. Runtime memory per scene was **not** measured.
- **MusicSpectrumDriver.** All 16 clones are identical (1 thread, 128 blocks).
- The project patches (privacy, shell, communications, system, 230/330, 240/340) do not change any clone.

Implications (proposals, not done):

- Any future change to MusicService has to be made in all 16 copies. The music-scene copy has to keep its extra `_if`. After such a change run the expected-profile gate (exit 0 only with complete evidence and exactly these counts):

  ```sh
  python3 tools/ent_clone_diff.py CANDIDATE.ent --expect MusicService=16:2 --expect MusicSpectrumDriver=16:1
  ```

  `--strict` (every object one variant) is expected to fail on this project because of the intentional music-scene variant.
  `--expect` checks counts and complete evidence only. A different variant with the same counts still passes; when the exact content matters, keep the `--json` report (script hash per variant) and compare it.
- An automatic sync tool would have to preserve the music-scene difference. It is out of scope until the lead approves structural changes.

## What "identical" means

The comparison is structural and read-only. Block IDs and coordinates are ignored; scene, object,
picture and sound IDs are replaced by kind + name, so two different targets with the same name
compare equal. The report counts references whose name is not unique where Entry looks it up
(the object's own resources, objects of the same scene, all scenes): 0 for both objects here.
Parameter literals are compared but never printed; script hashes are derived from them, so use
`--redact` (opaque labels, no hashes) for anything public. Object fields other than id/scene/
script/sprite/selected picture, including `entity`, must match exactly. Evidence is incomplete
(gates fail) when an object is missing or has one clone, a script does not parse, or a `temp/`
resource has no archive content (always the case for a bare `project.json`). The archive is read
with the bounded `ent_privacy` reader, which rejects duplicate member paths, unsafe links and size
overruns; any read error stops the tool with exit 2 and no report.

Malformed input also stops with exit 2 and a fixed message: a project whose shapes are not
supported (objects not a list, names or resource paths that are not text, ...), nesting too deep
to walk, or a selection with no object (`--names` empty or `'*'` with no shared name). The text
report escapes control, bidi and zero-width characters. `--redact` limits only what the report
prints: names become labels, hashes are dropped, a block type is shown only when it looks like an
Entry block type (lowercase identifier), others become `type-N` and user function blocks become
`function-N`. Error messages are fixed strings in every mode.

Other names used in more than one scene (`--names '*'`) are `bg1` (4 clones, 4 variants) and `time` (2 clones, 2 variants). They are scene-specific by design and were not reviewed further.
