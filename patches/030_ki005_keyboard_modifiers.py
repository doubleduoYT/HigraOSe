"""KI-005 / #9: 키보드 대소문자·기호 입력 오류.

원인 (shell › keyb):
- capsLock 토글이 키 38(ArrowUp)에 걸려 있다. Caps Lock 키 코드는 20.
- 숫자·기호 키(48–57, 186–222)도 `shifted`(= (Shift + capsLock) mod 2)를 써서
  Caps Lock이 켜지면 숫자 대신 기호가 입력된다. Caps Lock은 글자(65–90)에만 적용돼야 한다.

수정:
- 토글 키 38 → 20 (🧪 엔트리가 키 20 이벤트를 주는지 런타임 확인 필요)
- 숫자·기호 스레드의 `shifted` 읽기를 `Shift`로 바꾼다. 글자 스레드는 그대로.
"""

ID = "ki005-keyboard-modifiers"
ISSUE = 9
TITLE = "Caps Lock 키 코드 수정, Caps Lock은 글자에만 적용"

CAPS_TRIGGER = "yd14r2pj"
LETTERS = {str(k) for k in range(65, 91)}
DIGITS = {str(k) for k in range(48, 58)}
SYMBOLS = {"186", "187", "188", "189", "190", "191", "192", "219", "220", "221", "222"}


def apply(ctx):
    from ent_patch import iter_blocks  # noqa: E402 (패치 도구가 로드한 상태)

    keyb = ctx.object("shell", "keyb")
    caps = ctx.variable("capsLock")["id"]
    shifted = ctx.variable("shifted")["id"]
    shift = ctx.variable("Shift")["id"]

    trig, _, _, s = ctx.find(CAPS_TRIGGER, "when_some_key_pressed")
    ctx.expect(s is keyb, "capsLock 토글 위치가 다름")
    body = [b for b, _, _ in iter_blocks(s.threads[[t[0]["id"] for t in s.threads].index(CAPS_TRIGGER)])]
    ctx.expect(sum(1 for b in body if b["type"] == "set_variable" and b["params"][0] == caps) == 2,
               "키 38 스레드가 capsLock 토글이 아님")
    ctx.expect(not any(t[0]["type"] == "when_some_key_pressed" and t[0]["params"][1] == "20" for t in keyb.threads),
               "키 20 스레드가 이미 있음")
    ctx.set_param(CAPS_TRIGGER, 1, "38", "20")

    changed, keys = 0, set()
    for th in keyb.threads:
        head = th[0]
        if head["type"] != "when_some_key_pressed":
            continue
        key = head["params"][1]
        uses = [b for b, _, _ in iter_blocks(th) if b["type"] == "get_variable" and b["params"][0] == shifted]
        if key in LETTERS:
            ctx.expect(len(uses) == 1, f"글자 키 {key} 구성이 예상과 다름")
            continue
        if key in DIGITS or key in SYMBOLS:
            ctx.expect(len(uses) == 1, f"키 {key}: shifted 읽기가 1개가 아님")
            ctx.set_param(uses[0]["id"], 0, shifted, shift, "get_variable")
            changed += 1
            keys.add(key)
        else:
            ctx.expect(not uses, f"예상 밖 키 {key}가 shifted를 읽음")
    ctx.expect(keys == DIGITS | SYMBOLS and changed == 21, f"숫자·기호 스레드 수가 예상과 다름 ({changed})")
