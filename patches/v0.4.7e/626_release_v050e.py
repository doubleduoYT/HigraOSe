"""릴리스: 버전을 v0.5.0e로 (사용자 결정 2026-12-29 "v0.5.0e 출시 준비 해").

창 UI(601–625)로 화면 구조가 바뀌어 0.4.x 다음 작은 버전이 아니라 0.5.0으로 올린다(docs/RELEASE_v0.5.0e.md).
- 작품 이름 "HigraOS Beta v0.4.7e" → "HigraOS Beta v0.5.0e".
- `OS 버전`(050, 숨김 로컬 변수) "0.4.3e" → "0.5.0e". 셸 출력 중 050이 이미 이 변수로 바꾼 곳은 따라 바뀐다.
  neofetch·`uname -a`·reboot 글이 모두 이 변수를 읽는다. 함수 안 "0.3.5e"는 함수 호출 블록의 `_backupParams`(엔트리가 예전
  함수 모양을 보관하는 사본, 실행에 안 쓰임)에만 남아 있어 그대로 둔다.
- 가상 파일 /etc/os-release(`셸 FS 내용`)의 PRETTY_NAME·VERSION을 새 버전으로.
- 그림은 건드리지 않는다: window-demo의 boot·welcome 캡처에 버전 글자가 보이지 않는다(2026-12-29).
"""
ID = "v050-release-version"
ISSUE = 0
NATIVE_NAMES = True
TITLE = "릴리스: 버전 v0.5.0e"

VERSION = "0.5.0e"
NAME = f"HigraOS Beta v{VERSION}"
OLD = "0.3.5e"


def apply(ctx):
    ctx.expect(ctx.project.get("name") == "HigraOS Beta v0.4.7e", f"작품 이름이 다름: {ctx.project.get('name')}")
    ctx.project["name"] = NAME
    var = ctx.variable("OS 버전")
    ctx.expect(var["value"] == "0.4.3e", f"OS 버전 값이 다름: {var['value']}")
    var["value"] = VERSION

    fs = ctx.variable("셸 FS 내용")
    m = 0
    for item in fs["array"]:
        if "PRETTY_NAME=" in str(item.get("data")):
            item["data"] = str(item["data"]).replace(f"Beta {OLD}", f"Beta {VERSION}").replace(f"VERSION={OLD}", f"VERSION={VERSION}")
            ctx.expect(OLD not in item["data"], "os-release에 옛 버전이 남음")
            m += 1
    ctx.expect(m == 1, f"os-release가 {m}개")
