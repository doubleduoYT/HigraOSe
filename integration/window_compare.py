"""window-demo.mjs 화면을 기준 화면과 비교한다 (리모델링·패치 회귀 확인, docs/THEME.md).

    python3 integration/window_compare.py BASE_DIR NEW_DIR [--threshold 3] [--diff OUT_DIR]

같은 이름의 PNG끼리 비교해 "바뀐 픽셀 비율"(채널 차이가 --tolerance보다 큰 픽셀)을 적는다. 위쪽 플레이어 막대와
아래 버튼 줄은 빼고 무대(Entry 캔버스) 영역만 본다. 기준보다 --threshold %를 넘게 바뀐 화면이 있으면 종료 코드 1.
움직이는 화면(음악 스펙트럼, 커서 깜빡임, 애니메이션 중간)은 같은 빌드끼리도 조금 바뀌므로 기준 두 번 실행의
차이를 보고 문턱을 정한다. --diff를 주면 바뀐 곳을 빨갛게 칠한 이미지를 쓴다.
기준 화면은 저장소에 넣지 않는다(작품 화면이므로 비공개 작업 폴더에 둔다).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

STAGE_BOX = (0, 52, 960, 592)  # window-demo 960×640 화면에서 무대 영역 (위 막대 52px, 아래 버튼 줄)


def _outside(src: Image.Image, other: Image.Image, size: int) -> Image.Image:
    """other의 픽셀이 src의 (size×size 이웃) 밝기 범위 밖으로 벗어난 정도."""
    lo, hi = src.filter(ImageFilter.MinFilter(size)), src.filter(ImageFilter.MaxFilter(size))
    return ImageChops.lighter(ImageChops.subtract(lo, other), ImageChops.subtract(other, hi))


def changed_ratio(a: Image.Image, b: Image.Image, tolerance: int, shift: int = 2) -> tuple[float, Image.Image]:
    """바뀐 픽셀 비율 %. shift>0이면 그만큼 밀린 것은 바뀐 것으로 안 본다(끌기 끝 위치가 1–2픽셀 다른 경우 등)."""
    ga, gb = a.convert("L"), b.convert("L")
    if shift > 0:
        size = 2 * shift + 1
        diff = ImageChops.lighter(_outside(ga, gb, size), _outside(gb, ga, size))
    else:
        diff = ImageChops.difference(ga, gb)
    mask = diff.point(lambda v: 255 if v > tolerance else 0)
    hist = mask.histogram()
    return hist[255] / (mask.width * mask.height) * 100, mask


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("--threshold", type=float, default=3.0, help="화면마다 허용하는 바뀐 픽셀 비율 %%")
    ap.add_argument("--tolerance", type=int, default=24, help="픽셀이 바뀌었다고 보는 밝기 차이 (0–255)")
    ap.add_argument("--allow", action="append", default=[], metavar="파일=%",
                    help="화면별 문턱 (예: 20-power-open.png=12, 계속 움직이는 HGAI 배경이 보이는 화면)")
    ap.add_argument("--shift", type=int, default=2, help="이만큼(픽셀) 밀린 것은 같다고 봄, 0이면 그대로 비교")
    ap.add_argument("--diff", type=Path, help="바뀐 곳 표시 이미지를 쓸 폴더")
    ap.add_argument("--json", action="store_true", help="결과를 JSON으로")
    args = ap.parse_args(argv)
    allow = {k: float(v) for k, v in (item.split("=", 1) for item in args.allow)}

    base = {p.name: p for p in args.base.glob("*.png")}
    new = {p.name: p for p in args.new.glob("*.png")}
    rows, bad = [], 0
    for name in sorted(base.keys() | new.keys()):
        if name not in base or name not in new:
            rows.append({"file": name, "status": "기준에만" if name in base else "새 화면에만"})
            bad += 1
            continue
        a, b = Image.open(base[name]).crop(STAGE_BOX), Image.open(new[name]).crop(STAGE_BOX)
        if a.size != b.size:
            rows.append({"file": name, "status": "크기 다름"})
            bad += 1
            continue
        ratio, mask = changed_ratio(a, b, args.tolerance, args.shift)
        ok = ratio <= allow.get(name, args.threshold)
        bad += not ok
        rows.append({"file": name, "changed_percent": round(ratio, 2), "status": "ok" if ok else "바뀜"})
        if args.diff and ratio > 0:
            args.diff.mkdir(parents=True, exist_ok=True)
            red = Image.new("RGB", b.size, (255, 0, 0))
            Image.composite(red, b.convert("RGB"), mask.point(lambda v: 160 if v else 0)).save(args.diff / name)
    if args.json:
        print(json.dumps({"threshold": args.threshold, "rows": rows, "failed": bad}, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            pct = f"{r['changed_percent']:6.2f}%" if "changed_percent" in r else "      -"
            print(f"{r['status']:6} {pct}  {r['file']}")
        print(f"\n{len(rows)}개 중 {bad}개가 문턱({args.threshold}%)을 넘거나 짝이 없음" if bad else f"\n{len(rows)}개 모두 문턱 안")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
