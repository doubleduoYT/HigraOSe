// Native runtime checks for the stage 1 desktop and its shell window.
import assert from "node:assert/strict";

const SHELL = 1;
const diagnostic = process.env.HIGRA_WINDOW_STAGE1_DIAGNOSTIC === "1";

export async function checkWindowStage1({ page, project, mobile, selectScene }) {
  const sceneName = diagnostic ? "home" : "desktop";
  const desktop = project.scenes.find(({ name }) => name === sceneName)?.id;
  const lock = project.scenes.find(({ name }) => name === "lock")?.id;
  assert.ok(desktop && lock, "Stage 1 needs " + sceneName + " and lock scenes");
  const dock = process.env.HIGRA_WINDOW_SHELL_ICON;
  const unlock = process.env.HIGRA_WINDOW_UNLOCK;
  const companion = process.env.HIGRA_WINDOW_PROBE_ICON;
  const probe = Number(process.env.HIGRA_WINDOW_PROBE_APP);
  const hasProbe = !mobile && Boolean(companion) && Number.isInteger(probe) && probe >= 2 && probe <= 7;
  assert.ok(dock && unlock && (diagnostic || mobile || hasProbe),
    "Set shell/unlock targets and, on desktop, the second window probe");

  const variable = (name) => {
    const id = project.variables.find((item) => item.name === name)?.id;
    assert.ok(id, "Missing WINDOW_SPEC variable: " + name);
    return id;
  };
  const object = (scene, name) => {
    const id = project.objects.find((item) => item.scene === scene && item.name === name)?.id;
    assert.ok(id, "Missing stage 1 object: " + name);
    return id;
  };
  async function expectScalar(name, expected) {
    await page.waitForFunction(({ id, expected }) =>
      String(Entry.variableContainer.getVariable(id).getValue()) === String(expected),
    { id: variable(name), expected }, { timeout: 12_000 });
  }
  async function expectSlot(name, app, expected) {
    await page.waitForFunction(({ id, app, expected }) =>
      Number(Entry.variableContainer.getList(id).getArray()[app - 1]?.data) === expected,
    { id: variable(name), app, expected }, { timeout: 12_000 });
  }
  const slot = (name, app) => page.evaluate(({ id, app }) =>
    Number(Entry.variableContainer.getList(id).getArray()[app - 1]?.data),
  { id: variable(name), app });
  async function center(id) {
    await page.waitForFunction((id) => Entry.container.getObject(id)?.entity?.getVisible(),
      id, { timeout: 8_000 });
    const box = await page.locator("#workspace canvas").first().boundingBox();
    assert.ok(box, "Stage canvas is unavailable");
    const [x, y] = await page.evaluate((id) => {
      const entity = Entry.container.getObject(id).entity;
      return [entity.getX(), entity.getY()];
    }, id);
    return [box.x + (x + 240) * box.width / 480, box.y + (135 - y) * box.height / 270];
  }
  async function press(id) {
    const args = await center(id);
    if (mobile) await page.touchscreen.tap(...args);
    else await page.mouse.click(...args);
  }
  async function drag(id, dx, dy) {
    const [x, y] = await center(id);
    await page.mouse.move(x, y);
    await page.mouse.down();
    try {
      await page.mouse.move(x + dx, y + dy, { steps: 8 });
    } finally {
      await page.mouse.up();
    }
  }
  const values = (names) => page.evaluate((ids) => ids.map((id) =>
    Entry.variableContainer.getVariable(id).getValue()), names.map(variable));
  async function expectCommand(command) {
    await page.waitForFunction(({ id, command }) =>
      String(Entry.variableContainer.getList(id).getArray().at(-1)?.data) === command,
    { id: variable("셸 명령 기록"), command }, { timeout: 12_000 });
    await shellIdle();
  }
  async function shellIdle() {
    await expectScalar("셸 명령 잠금", 0);
    await page.waitForFunction((id) => String(Entry.variableContainer.getVariable(id).getValue()).endsWith("$ "),
      variable("셸 화면 문자열"), { timeout: 15_000 });
  }

  await selectScene("lock");
  await press(object(lock, unlock));
  await page.waitForFunction((id) => Entry.scene.selectedScene.id === id, desktop, { timeout: 12_000 });
  await expectScalar("창 모드", mobile ? 1 : 0);
  await expectSlot("창 열림", SHELL, 0);
  const shellDock = object(desktop, dock);
  const title = object(desktop, `창 제목 ${SHELL}`);
  const body = object(desktop, `창 본문 ${SHELL}`);
  const close = object(desktop, `창 닫기 ${SHELL}`);
  const minimize = object(desktop, `창 최소화 ${SHELL}`);
  const shellScreen = object(desktop, "셸 screen");
  const isVisible = (id) => page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), id);
  const shellHidden = () => page.waitForFunction((id) => {
    const entity = Entry.container.getObject(id).entity;
    return !entity.getVisible() || Math.abs(entity.getX()) > 480 || Math.abs(entity.getY()) > 270;
  }, shellScreen, { timeout: 8_000 });
  await press(shellDock);
  await expectSlot("창 열림", SHELL, 1);
  await expectScalar("활성 창", SHELL);
  await shellIdle();

  if (mobile) {
    await expectSlot("창 x", SHELL, 0);
    await expectSlot("창 y", SHELL, 0);
    await expectSlot("창 배율", SHELL, 1);
    if (!diagnostic || await isVisible(title)) {
      const [x, y] = await center(title);
      const session = await page.context().newCDPSession(page);
      try {
        await session.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
        await session.send("Input.dispatchTouchEvent", {
          type: "touchMove", touchPoints: [{ x: x - 28, y: y + 24 }],
        });
        await session.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      } finally {
        await session.detach();
      }
    }
    await page.waitForTimeout(150);
    await expectSlot("창 x", SHELL, 0);
    await expectSlot("창 y", SHELL, 0);
    await press(shellScreen);
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await page.evaluate(() => {
      Entry.stage.inputField.value("pwd");
      Entry.dispatchEvent("canvasInputComplete");
    });
    await expectCommand("pwd");
  } else {
    const followers = [title, body, close, minimize, shellScreen];
    const layout = () => page.evaluate((ids) => ids.map((id) => {
      const entity = Entry.container.getObject(id).entity;
      return [entity.getX(), entity.getY()];
    }), followers);
    const initial = await layout();
    await drag(title, -30, 30);
    await page.waitForFunction(({ id, initial }) => {
      const entity = Entry.container.getObject(id).entity;
      return Math.hypot(entity.getX() - initial[0], entity.getY() - initial[1]) > 4;
    }, { id: title, initial: initial[0] }, { timeout: 8000 });
    const after = await layout();
    const delta = after[0].map((position, axis) => position - initial[0][axis]);
    for (const [i, position] of after.entries()) {
      assert.ok(position.every((axis, j) => Math.abs(axis - initial[i][j] - delta[j]) <= 1),
        "A visible child did not follow its window");
    }

    if (hasProbe) {
      const probeFrame = object(desktop, `창 본문 ${probe}`);
      const probeTitle = object(desktop, `창 제목 ${probe}`);
      const ahead = (front, back) => page.waitForFunction(({ front, back }) => {
        const layer = Entry.stage.selectedObjectContainer;
        const index = (id) => layer.getChildIndex(Entry.container.getObject(id).entity.object);
        return index(back) >= 0 && index(front) > index(back);
      }, { front, back }, { timeout: 8000 });
      await press(object(desktop, companion));
      await expectSlot("창 열림", probe, 1);
      await expectScalar("활성 창", probe);
      await ahead(probeFrame, title);
      await ahead(probeTitle, probeFrame);
      await page.keyboard.press("p");
      // Wait for the native key queue to settle and confirm the inactive shell received no text.
      await page.waitForTimeout(250);
      assert.equal(String((await values(["셸 입력줄"]))[0]), "");
      const generation = await slot("창 세대", SHELL);
      await press(shellDock);
      await expectScalar("활성 창", SHELL);
      await ahead(body, probeTitle);
      assert.equal(await slot("창 세대", SHELL), generation, "Focusing the open shell restarted it");
      await ahead(title, body);
    }
    await page.keyboard.type("pwd");
    await expectScalar("셸 입력줄", "pwd");
    await page.keyboard.press("Enter");
    await expectCommand("pwd");
  }

  if (!diagnostic) {
    if (mobile) {
      await press(shellScreen);
      await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    }
    const generation = await slot("창 세대", SHELL);
    const parts = project.objects.filter(item => item.scene === desktop && item.name.startsWith("셸 "))
      .map(({ id }) => id);
    const signal = (name) => {
      const id = project.messages.find(item => item.name === name)?.id;
      assert.ok(id, "Missing shell window signal: " + name);
      return id;
    };
    await page.evaluate(({ parts, close, open }) => {
      window.higraClosingExecutors = parts.flatMap(id =>
        Entry.container.getObject(id).script.executors.filter(executor => !executor.isEnd()));
      if (!window.higraClosingExecutors.length) {
        throw new Error("Rapid reopen probe needs at least one live shell executor");
      }
      Entry.engine.raiseMessage(close);
      Entry.engine.raiseMessage(open);
    }, { parts, close: signal("창 닫기 1"), open: signal("창 열기 1") });
    try {
      await expectSlot("창 세대", SHELL, generation + 1);
      await expectSlot("창 열림", SHELL, 1);
      await expectScalar("활성 창", SHELL);
      await page.waitForFunction((ids) => ids.every(id =>
        Entry.container.getObject(id).script.executors.every(executor =>
          !window.higraClosingExecutors.includes(executor) || executor.isEnd())),
      parts, { timeout: 8_000 });
      if (mobile) {
        await page.waitForFunction(() => !Entry.stage.inputField || Entry.stage.inputField._isHidden,
          null, { timeout: 8_000 });
      }
      await shellIdle();
      if (mobile) {
        await press(shellScreen);
        await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
        await page.evaluate(() => {
          Entry.stage.inputField.value("help");
          Entry.dispatchEvent("canvasInputComplete");
        });
        await expectCommand("help");
      }
    } catch (error) {
      const state = await page.evaluate(({ parts, generation, open, active }) => {
        const entry = window.Entry;
        const list = (id) => Number(entry.variableContainer.getList(id).getArray()[0]?.data);
        const pending = parts.reduce((count, id) => count +
          entry.container.getObject(id).script.executors.filter(executor =>
            window.higraClosingExecutors.includes(executor) && !executor.isEnd()).length, 0);
        return {
          generation: list(generation), open: list(open),
          shellFocused: Number(entry.variableContainer.getVariable(active).getValue()) === 1,
          oldExecutors: pending,
          promptVisible: Boolean(entry.stage.inputField && !entry.stage.inputField._isHidden),
        };
      }, { parts, generation: variable("창 세대"), open: variable("창 열림"),
        active: variable("활성 창") }).catch(() => null);
      throw new Error("Rapid shell reopen failed: " + JSON.stringify(state), { cause: error });
    } finally {
      await page.evaluate(() => { delete window.higraClosingExecutors; });
    }
  }
  if (!diagnostic || await isVisible(minimize)) {
    await press(minimize);
    await expectSlot("창 열림", SHELL, 2);
    await shellHidden();
    await press(shellDock);
    await expectSlot("창 열림", SHELL, 1);
    await expectScalar("활성 창", SHELL);
  }
  await press(close);
  await expectSlot("창 열림", SHELL, 0);
  await expectScalar("활성 창", hasProbe ? probe : 0);
  await shellHidden();
  const coverage = mobile ? "touch fullscreen" : hasProbe ? "drag, z-order and shell input" : "drag and shell input";
  console.log(`PASS ${diagnostic ? "diagnostic only" : "stage 1"} window lifecycle and ${coverage}`);
}
