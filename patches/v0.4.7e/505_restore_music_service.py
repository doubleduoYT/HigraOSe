"""v0.4.7e: 임시로 뺀 MusicService를 빌드 결과에 다시 넣는다.

DoubDu 메모(boot › HGLogo, comment 블록): "프로젝트 파일을 내보낼 때 파일 용량이 커지는 것을 방지하기 위해
music 장면을 제외한 나머지 장면들의 MusicService 오브젝트를 임시로 제거함."
그래서 원본은 가볍게 두고, 파이프라인 결과에만 다시 넣는다 (2026-12-27 결정).

v0.4.3e에서 MusicService는 16곳에 있었고, music 장면 것만 `_if` 하나가 더 있는 다른 변형이다
(docs/MUSIC_CLONES.md). 나머지 15개는 구조가 같다. v0.4.7e에는 music 장면 것과 bootL 것만 남았고,
bootL 것이 그 15개와 같은 변형이다.

다시 넣는 곳 (15곳, v0.4.3e와 같은 장면들):
- MusicSpectrumDriver가 남아 있는 13개 장면 (home, call, mesg, shell, more, powermenu, lock, hgai1–6):
  v0.4.3e와 같이 MusicSpectrumDriver 바로 앞.
- 새 boot·welcome (2026-12-27 결정): MusicSpectrumDriver가 없으므로 장면의 마지막 오브젝트 뒤.
  v0.4.3e에서도 MusicService는 장면의 거의 마지막(MusicSpectrumDriver 앞)이었다.
  MusicSpectrumDriver는 넣지 않는다 (메모가 말한 제거 대상이 아님).
스크립트는 자기 모양·소리만 참조하므로 그 ID만 새 ID로 바꾼다 (clone_object).

넣지 않는 곳: welcomeL(도달하지 않음), poweroff(v0.4.3e에도 없었음).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from ent_patch import iter_blocks  # noqa: E402

ID = "v047-restore-music-service"
ISSUE = 0
NATIVE_NAMES = True  # v0.4.7e의 실제 오브젝트 이름 사용
TITLE = "임시로 뺀 MusicService를 15개 장면에 다시 넣음 (bootL 복제)"

NEW_SCENES = ("boot", "welcome")
SCENES = ("home", "call", "mesg", "shell", "more", "powermenu", "lock",
          "hgai1", "hgai2", "hgai3", "hgai4", "hgai5", "hgai6")
TEMPLATE = ("bootL", "MusicService")
TEMPLATE_ID = "fowg"


def apply(ctx):
    objs = ctx.project["objects"]
    names = {sid: name for sid, name in ctx.scenes.items()}
    have = sorted(names[o["scene"]] for o in objs if o["name"] == "MusicService")
    ctx.expect(have == ["bootL", "music"], f"MusicService가 있는 장면이 예상과 다름: {have}")
    src = ctx.object(*TEMPLATE)
    ctx.expect(src.owner["id"] == TEMPLATE_ID, "bootL MusicService ID가 다름")
    own = {r["id"] for r in src.owner["sprite"]["pictures"] + src.owner["sprite"]["sounds"]}
    other = {o["id"] for o in objs} | set(ctx.scenes)
    for th in src.threads:
        for b, _, _ in iter_blocks(th):
            for x in b.get("params") or []:
                ctx.expect(not (isinstance(x, str) and x in other and x not in own),
                           "MusicService 스크립트가 다른 오브젝트·장면을 참조함")
    for scene in SCENES:
        ctx.object(scene, "MusicSpectrumDriver")  # 정확히 1개인지 확인
        ctx.clone_object(*TEMPLATE, scene, "MusicService", keep_script=True, before="MusicSpectrumDriver")
    for scene in NEW_SCENES:
        sid = ctx.scene_id(scene)
        ctx.expect(not any(o["scene"] == sid and o["name"] == "MusicSpectrumDriver" for o in objs),
                   f"{scene}에 MusicSpectrumDriver가 생김: 위치 규칙을 다시 정해야 함")
        ctx.clone_object(*TEMPLATE, scene, "MusicService", keep_script=True)
