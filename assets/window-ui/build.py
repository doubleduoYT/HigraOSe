"""Draw the original window chrome and build its archive manifest."""

import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
NAVY = "#203454"
BORDER = "#60748f"
BODY = "#f8fafc"
BLUE = "#e5eef9"
WHITE = "#ffffff"
RED = "#a52d40"


def rounded(width, height, radius, fill, outline=None):
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=fill, outline=outline, width=2)
    return image, draw


def pictures():
    for size, width, height in (("", 400, 230), ("_medium", 320, 200), ("_small", 200, 150)):
        yield "frame" + size, rounded(2 * width, 2 * height, 16, BODY, BORDER)[0]
        yield "title_bar" + size, rounded(2 * width, 40, 12, NAVY)[0]
    minimize, draw = rounded(36, 36, 8, BLUE)
    draw.line((10, 22, 25, 22), fill=NAVY, width=3)
    yield "minimize", minimize
    close, draw = rounded(36, 36, 8, RED)
    draw.line((11, 11, 24, 24), fill=WHITE, width=3)
    draw.line((11, 24, 24, 11), fill=WHITE, width=3)
    yield "close", close
    yield "dock_slot", rounded(76, 72, 12, BLUE, BORDER)[0]


def outputs():
    manifest = {}
    for name, image in pictures():
        encoded = io.BytesIO()
        image.save(encoded, format="PNG", compress_level=9)
        data = encoded.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        filename = name + ".png"
        manifest[name] = {"source": filename, "filename": digest[:32], "sha256": digest, "bytes": len(data),
                          "width": image.width, "height": image.height}
        yield filename, data
    yield "manifest.json", (json.dumps({"pictures": manifest}, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed PNG and manifest bytes")
    args = parser.parse_args()
    for relative, data in outputs():
        target = HERE / relative
        if args.check:
            if not target.is_file() or target.read_bytes() != data:
                parser.exit(1, f"{relative} differs from the deterministic build\n")
        else:
            target.write_bytes(data)


if __name__ == "__main__":
    main()
