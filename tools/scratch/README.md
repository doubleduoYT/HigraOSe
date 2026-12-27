# Entry → Scratch 3 converter (English port)

`ent2sb3.py` converts an Entry project (`.ent`) into a Scratch 3 project
(`.sb3`) and translates its text into English. It has been used on
**HigraOS Beta v0.4.3e** and **HG OS 2 Beta v2.0.6**.

The output is meant for **TurboWarp** (turbowarp.org, the desktop app or the
TurboWarp Packager). Each project stores TurboWarp settings in a stage
comment: 60 fps, a 480×270 stage (Entry's size), no fencing, no clone limit.
Vanilla Scratch can open the file but runs it at 4:3 and 30 fps. A
`_Letterbox` sprite covers the extra stage area there.

## Usage

```
# 1. only convert sanitized copies (privacy issue #19)
python3 tools/ent_sanitize.py ORIGINAL.ent privacy/policy.json X-public.ent
# 2. fonts: NanumGothic + NanumGothicCoding (OFL, github.com/google/fonts)
#    and DejaVuSans + DejaVuSansMono as fallback, all in one folder
HIGRA_FONT_DIR=/path/to/fonts python3 tools/scratch/ent2sb3.py \
    X-public.ent X.sb3 --i18n tools/scratch/i18n/higraos-0.4.3e.en.json \
    --report report.json
```

`tools/ent_sanitize.py` and `privacy/policy.json` are on the
`claude/a1-offline-import` branch. The report lists warnings, text left
untranslated and image overrides that matched nothing.

## Files

| file | purpose |
| --- | --- |
| `ent2sb3.py` | converter: objects → sprites, scenes, Entry block semantics |
| `sb3.py` | small sb3 writer (blocks, inputs, procedures, assets) |
| `textrender.py` | renders Entry text boxes and pen glyphs with Pillow |
| `imgtext.py` | replaces Korean text drawn in pictures (the `images` table) |
| `i18n/*.en.json` | translations: `exact` strings, `substr` rules for names, `keep` (Korean the program matches but never shows), `images` |

## How Entry behaviour is kept

* **Scenes**: a global `_scene`; sprites of other scenes hide and stop.
* **Messages**: Entry runs every "when message received" thread in parallel,
  while Scratch restarts a running one. Each handler gets four parallel hats
  and senders rotate through them.
* **Sizes**: Entry size is the average of width and height. Costumes are
  resampled per sprite and transparent borders are cropped.
* **Text boxes**: static text becomes a rendered costume. Text that only
  takes fixed values gets one costume per value. Any other text is drawn by
  the `_Pen` sprite from glyph costumes; sprites under it are redrawn with pen
  as well, so the layering stays right. English text wraps at spaces (Entry
  wraps per character).
* **Timer, `break`/`continue`, string functions, Entry's `+`** are emulated.

## Known limits

* The HGAI chatbot (HigraOS) still matches **Korean** input, and its
  answers come from the original Korean data lists. Its UI is in English.
* Pausing and resuming music cannot seek: a song restarts from the start.
* Weather blocks have no Scratch source and show `-`.
* Typing while the shell prints mixes the output, as it does in Entry
  (parallel message threads).
* The Tab key (Entry key 9) does not exist in Scratch.
* Three library assets are not in the archives and stay blank or silent:
  two Entrybot walking pictures and a dog bark sound.
* The Entry "제작중" (under construction) sticker in HG OS 2's screen share
  scene is an SVG and still shows Korean.
* Cloud and real-time data were cleared by the privacy sanitizer, so
  accounts, messages and the song list start empty.
