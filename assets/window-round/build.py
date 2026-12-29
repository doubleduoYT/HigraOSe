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


def widget_images(theme: dict):
    """홈 위젯 카드 (619): 시계·날씨. theme `widgets`의 크기·모서리·색."""
    wd = theme["widgets"]
    for name in ("clock", "weather"):
        _, _, w, h = wd[name]
        im = Image.new("RGBA", (w * PX, h * PX))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, w * PX - 1, h * PX - 1), wd["radius"] * PX, fill=wd["color"])
        yield "widget_" + name, im


def app_icons(theme: dict):
    """새 앱 아이콘 (618): 계산기·시계·메모. 런처가 정사각 아이콘으로 복제한다. 직접 그린 단순 도형."""
    c = theme["apps"]
    n = 32 * PX
    def base():
        # 바탕 없음: 런처의 둥근 단추 바탕 위에 그림만 (바탕 사각형을 넣으면 원 안에 네모가 겹쳐 보였다)
        im = Image.new("RGBA", (n, n))
        return im, ImageDraw.Draw(im)
    im, d = base()  # 계산기: 화면 한 줄 + 3×3 단추
    u = n / 32
    d.rounded_rectangle((7 * u, 5 * u, 25 * u, 11 * u), 2 * u, fill=c["icon_fg"])
    for i in range(3):
        for j in range(3):
            x, y = 7 * u + i * 6.5 * u, 14 * u + j * 4.5 * u
            d.rounded_rectangle((x, y, x + 5 * u, y + 3.5 * u), u, fill=c["icon_accent"] if (i, j) == (2, 2) else c["icon_fg"])
    yield "icon_calc", im
    im, d = base()  # 시계: 원 + 바늘
    d.ellipse((5 * u, 5 * u, 27 * u, 27 * u), outline=c["icon_fg"], width=int(2.5 * u))
    d.line((16 * u, 16 * u, 16 * u, 9 * u), fill=c["icon_fg"], width=int(2.5 * u))
    d.line((16 * u, 16 * u, 21 * u, 19 * u), fill=c["icon_accent"], width=int(2.5 * u))
    yield "icon_clock", im
    im, d = base()  # 메모: 종이 + 줄
    d.rounded_rectangle((8 * u, 5 * u, 24 * u, 27 * u), 2 * u, fill=c["icon_fg"])
    for k in range(4):
        y = 10 * u + k * 4 * u
        d.line((11 * u, y, 21 * u if k < 3 else 17 * u, y), fill="#33496b", width=int(1.5 * u))
    d.polygon(((19 * u, 27 * u), (24 * u, 22 * u), (24 * u, 27 * u)), fill=c["icon_accent"])
    yield "icon_memo", im
    im, d = base()  # 파일: 폴더 (탭 + 몸통)
    d.rounded_rectangle((5 * u, 8 * u, 15 * u, 13 * u), 1.5 * u, fill=c["icon_accent"])
    d.rounded_rectangle((5 * u, 11 * u, 27 * u, 25 * u), 2 * u, fill=c["icon_fg"])
    d.line((8 * u, 15 * u, 24 * u, 15 * u), fill="#33496b", width=int(1.2 * u))
    yield "icon_files", im
    im, d = base()  # 날씨: 해 + 구름
    d.ellipse((6 * u, 6 * u, 18 * u, 18 * u), fill=c["icon_accent"])
    d.ellipse((9 * u, 14 * u, 19 * u, 24 * u), fill=c["icon_fg"])
    d.ellipse((15 * u, 11 * u, 27 * u, 23 * u), fill=c["icon_fg"])
    d.rounded_rectangle((8 * u, 18 * u, 27 * u, 25 * u), 3 * u, fill=c["icon_fg"])
    yield "icon_weather", im


def outputs(theme: dict):
    manifest = {}
    images = {}
    for app in theme["window"]["rounded"]["apps"]:  # 같은 크기의 창은 그림 한 장 (manifest filename이 겹치면 안 됨)
        images.setdefault(frame_name(theme, str(app)), lambda app=app: frame_image(theme, str(app)))
    images = list(images.items())
    images += [(name, lambda image=image: image) for name, image in launcher_images(theme)]
    images += [(name, lambda image=image: image) for name, image in system_images(theme)]
    images += [(name, lambda image=image: image) for name, image in app_icons(theme)]
    images += [(name, lambda image=image: image) for name, image in widget_images(theme)]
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
