"""Draw the phone keypad caps and write assets/comm-ui/manifest.json.

The round call icons (call_accept, call_end, call_ring, send) were drawn by hand with PIL
and are committed as they are; this script only adds the keypad caps and the manifest.
Every picture is original (no third-party artwork). Run: python3 -I assets/comm-ui/build.py
"""
from pathlib import Path
import hashlib
import json

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAVY, CAP = (32, 52, 84, 255), (234, 239, 246, 255)
KEYS = {"1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7", "8": "8", "9": "9",
        "0": "0", "back": "⌫", "clear": "×"}
ICONS = ("call_accept", "call_end", "call_ring", "send")


def keycap(label):
    w, h, s = 208, 96, 4          # 52 x 24 stage units at 4x
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, w - 3, h - 3), radius=h // 2 - 2, fill=CAP)
    font = ImageFont.truetype(FONT, 52 if len(label) == 1 and label.isdigit() else 46)
    box = d.textbbox((0, 0), label, font=font)
    d.text(((w - box[2] - box[0]) / 2, (h - box[3] - box[1]) / 2), label, font=font, fill=NAVY)
    return img


def main():
    for key, label in KEYS.items():
        keycap(label).save(HERE / f"key_{key}.png", optimize=True)
    pictures = {}
    for name in [f"key_{key}" for key in KEYS] + list(ICONS):
        data = (HERE / f"{name}.png").read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        with Image.open(HERE / f"{name}.png") as img:
            width, height = img.size
        pictures[name] = {"source": f"{name}.png", "filename": digest[:32], "sha256": digest,
                          "bytes": len(data), "width": width, "height": height}
    (HERE / "manifest.json").write_text(json.dumps({"pictures": pictures}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
