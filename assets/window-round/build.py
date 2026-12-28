"""둥근 창 틀 그림을 theme.json에서 만든다 (docs/THEME.md, WINDOW_SPEC §22).

앱마다 창 크기가 정해져 있으므로(theme `window.float`), 늘리면 모서리가 찌그러지는 대신 앱별로 정확한 크기의
그림을 만든다: 제목 표시줄 띠 + 본문, 네 모서리 둥글게, 테두리 한 줄. 무대 1단위 = 그림 2픽셀.
theme.json을 바꾸면 `python3 assets/window-round/build.py`로 다시 만들고, `--check`로 커밋한 파일과 같은지 본다.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
THEME = HERE.parents[1] / "patches" / "v0.4.7e" / "theme.json"
PX = 2  # 무대 1단위당 픽셀


def frame_size(theme: dict, app: str) -> tuple[float, float]:
    """창 틀(제목 표시줄 포함)의 무대 크기. _window.Frame과 같은 식."""
    k = theme["window"]["float"][app][2]
    return 2 * (240 * k + 2), 2 * (135 * k + 2) + theme["window"]["title_h"]


def frame_name(theme: dict, app: str) -> str:
    """그림 이름은 크기로: frame_<너비>x<높이> (픽셀). _window.round_frame도 같은 식으로 찾는다."""
    w, h = frame_size(theme, app)
    return f"frame_{round(w * PX)}x{round(h * PX)}"


def frame_image(theme: dict, app: str) -> Image.Image:
    win, rnd = theme["window"], theme["window"]["rounded"]
    w, h = frame_size(theme, app)
    W, H, r, t = round(w * PX), round(h * PX), rnd["radius"] * PX, win["title_h"] * PX
    mask = Image.new("L", (W, H))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), r, fill=255)
    color = Image.new("RGBA", (W, H), win["colors"]["body"])
    ImageDraw.Draw(color).rectangle((0, 0, W - 1, t - 1), fill=win["colors"]["title"])
    image = Image.new("RGBA", (W, H))
    image.paste(color, (0, 0), mask)
    ImageDraw.Draw(image).rounded_rectangle((0, 0, W - 1, H - 1), r, outline=rnd["border"], width=PX)
    return image


def sheet_image(theme: dict) -> Image.Image:
    """설정 앱 아래 판(longDock) 대신 쓸 짧은 판: 원래 그림처럼 둥근 사각형 한 장, 창 안에 들어가는 높이 (615)."""
    sh = theme["window"]["rounded"]["settings_sheet"]
    image = Image.new("RGBA", (sh["width"], sh["height"]))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, sh["width"] - 1, sh["height"] - 1), sh["radius"], fill=sh["color"])
    return image


def launcher_images(theme: dict):
    """사분원 런처(614): 왼쪽 아래 모서리가 중심인 사분원 판과 둥근 단추 바탕."""
    L = theme["launcher"]
    r = L["radius"] * PX
    disc = Image.new("RGBA", (r, r))
    d = ImageDraw.Draw(disc)
    d.pieslice((-r, 0, r - 1, 2 * r - 1), 270, 360, fill=L["colors"]["disc"])  # 중심 = 그림 왼쪽 아래
    d.arc((-r, 0, r - 1, 2 * r - 1), 270, 360, fill=L["colors"]["edge"], width=PX)
    yield "launcher_disc", disc
    c = L["circle"] * PX
    circle = Image.new("RGBA", (c, c))
    ImageDraw.Draw(circle).ellipse((0, 0, c - 1, c - 1), fill=L["colors"]["circle"])
    yield "launcher_circle", circle


def system_images(theme: dict):
    """트레이(오른쪽 아래), 알림(오른쪽 위), 독 표시점 (616)."""
    tr, to, dot = theme["tray"], theme["toast"], theme["dock_dot"]
    w, h = tr["width"] * PX, tr["height"] * PX
    tray = Image.new("RGBA", (w, h))
    ImageDraw.Draw(tray).rounded_rectangle((0, 0, w - 1, h - 1), tr["radius"] * PX, fill=tr["color"])
    yield "tray", tray
    w, h = to["width"] * PX, to["height"] * PX
    toast = Image.new("RGBA", (w, h))
    ImageDraw.Draw(toast).rounded_rectangle((0, 0, w - 1, h - 1), to["radius"] * PX, fill=to["color"],
                                            outline=to["border"], width=PX)
    yield "toast", toast
    d = dot["size"] * PX
    circle = Image.new("RGBA", (d, d))
    ImageDraw.Draw(circle).ellipse((0, 0, d - 1, d - 1), fill=dot["color"])
    yield "dock_dot", circle


def outputs(theme: dict):
    manifest = {}
    images = {}
    for app in theme["window"]["rounded"]["apps"]:  # 같은 크기의 창은 그림 한 장 (manifest filename이 겹치면 안 됨)
        images.setdefault(frame_name(theme, str(app)), lambda app=app: frame_image(theme, str(app)))
    images = list(images.items())
    images.append(("settings_sheet", lambda: sheet_image(theme)))
    images += [(name, lambda image=image: image) for name, image in launcher_images(theme)]
    images += [(name, lambda image=image: image) for name, image in system_images(theme)]
    for name, draw in images:
        encoded = io.BytesIO()
        draw().save(encoded, format="PNG", compress_level=9)
        data = encoded.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        image = Image.open(io.BytesIO(data))
        manifest[name] = {"source": name + ".png", "filename": digest[:32], "sha256": digest, "bytes": len(data),
                          "width": image.width, "height": image.height}
        yield name + ".png", data
    yield "manifest.json", (json.dumps({"pictures": manifest}, indent=2) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="커밋한 PNG·manifest가 theme.json과 맞는지 확인")
    args = parser.parse_args()
    theme = json.loads(THEME.read_text(encoding="utf-8"))
    wanted = dict(outputs(theme))
    if args.check:
        stale = [n for n, data in wanted.items() if not (HERE / n).is_file() or (HERE / n).read_bytes() != data]
        extra = [p.name for p in HERE.glob("*.png") if p.name not in wanted]
        if stale or extra:
            parser.exit(1, f"theme.json과 다름: {stale + extra}. build.py로 다시 만드세요\n")
        return
    for p in HERE.glob("*.png"):
        if p.name not in wanted:
            p.unlink()
    for name, data in wanted.items():
        (HERE / name).write_bytes(data)


if __name__ == "__main__":
    main()
