// Run native blocks in the pinned local EntryJS player; no official .ent import.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const [upstream, playwright, chromiumPath, root, previews] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-smoke.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
const local = (dir, file) => import(pathToFileURL(path.resolve(dir, file)));
const { serveProject } = await local(upstream, "packages/player/index.ts");
const { chromium, devices } = await local(".", playwright);
const project = JSON.parse(readFileSync(path.join(root, "temp/project.json"), "utf8"));
const urls = new Set(project.objects.flatMap(({ sprite }) =>
  [...(sprite?.pictures ?? []), ...(sprite?.sounds ?? [])].map((item) => item.fileurl),
));
const assets = [...urls].filter((url) =>
  typeof url === "string" && /^temp\/(?:[\w.-]+\/)*[\w.-]+$/.test(url) &&
  !url.split("/").some((part) => part === "." || part === "..") && existsSync(path.join(root, url)),
).map((target) => ({ target, source: path.resolve(root, target) }));
const template = readFileSync(path.join(upstream, "packages/player/src/template.ts"), "utf8");
const vendor = new Map();
for (const url of new Set(template.match(/https:\/\/cdn\.jsdelivr\.net\/npm\/[^'"]+/g))) {
  const body = execFileSync("curl", ["-fsSL", "--max-time", "20", url], { maxBuffer: 16 * 1024 * 1024 });
  vendor.set(url, { body, contentType: url.endsWith(".css") ? "text/css" : "application/javascript" });
}

const server = await serveProject({ project, assets, assetDirs: [], name: "synthetic-smoke",
  cwd: upstream, port: 0, reload: false });
const windowTest = process.env.HIGRA_WINDOW_STAGE1 === "1";
const browser = await chromium.launch({ executablePath: chromiumPath,
  args: windowTest ? ["--disable-gpu", "--disable-accelerated-2d-canvas"] : [],
});
try {
  const mobile = process.env.HIGRA_TOUCH === "1";
  const uiPointer = windowTest || process.env.HIGRA_COMM_UI_POINTER === "1";
  const page = await browser.newPage(mobile && windowTest ? devices["iPhone 13"] : mobile ? {
    viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2,
  } : {});
  const pageErrors = [];
  page.on("pageerror", () => pageErrors.push(true));
  page.on("console", (event) => {
    if (uiPointer ? /Runtime Error:/i.test(event.text())
      : event.text().includes("Runtime Error: 문자") || event.text().includes("Runtime Error: 전화")) {
      pageErrors.push(true);
    }
  });
  const origin = new URL(server.url).origin;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin && !url.pathname.startsWith("/api/") &&
        (!uiPointer || route.request().method() === "GET")) return route.continue();
    if (route.request().method() === "GET" && vendor.has(url.href)) {
      return route.fulfill(vendor.get(url.href));
    }
    return route.abort();
  });
  await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"),
    null, { timeout: 30_000 });
  if (uiPointer) await page.locator("#start-gate").evaluate((gate) => gate.click());
  else await page.locator("#start-gate").click();
  await page.locator("#start-gate").waitFor({ state: "detached" });

  const variable = (name) => project.variables.find((v) => v.name === name).id;
  async function scene(name) {
    await page.evaluate((id) => {
      Entry.scene.selectScene(Entry.scene.getSceneById(id));
      Entry.engine.fireEvent("when_scene_start");
    }, project.scenes.find((s) => s.name === name).id);
  }
  async function trigger(sceneName, name) {
    if (sceneName === "mesg") await expect("문자 갱신 중", "");
    const id = project.scenes.find((scene) => scene.name === sceneName).id;
    await page.evaluate(([object, event]) => {
      Entry.engine.fireEventOnEntity(event, Entry.container.getObject(object).entity);
    }, [project.objects.find((object) => object.name === name && object.scene === id).id,
        name.startsWith("backButton") ? "when_object_click_canceled" : "when_object_click"]);
  }
  async function expect(name, expected, timeout = 8000) {
    await page.waitForFunction(({ id, expected }) =>
      String(Entry.variableContainer.getVariable(id)?.getValue()) === String(expected),
      { id: variable(name), expected }, { timeout }).catch((error) => {
        throw new Error(`Expected ${name} to be ${expected}`, { cause: error });
      });
  }

  const phoneColumns = ["전화 기록 상대", "전화 기록 방향", "전화 기록 결과", "전화 기록 시간"];
  const messageColumns = ["문자 ID", "문자 상대", "문자 보낸 쪽", "문자 본문", "문자 시각", "문자 읽음"];
  const lengths = (columns) => page.evaluate((ids) =>
    ids.map((id) => Entry.variableContainer.getList(id).getArray().length), columns.map(variable));
  const last = (column) => page.evaluate((id) =>
    Entry.variableContainer.getList(id).getArray().at(-1)?.data, variable(column));
  async function seed(columns, count, rows) {
    await page.evaluate(({ ids, count, rows }) => {
      ids.forEach((id, index) => {
        const values = Entry.variableContainer.getList(id).getArray();
        values.splice(0, values.length, ...Array.from({ length: count }, () => ({ data: rows[index] })));
      });
    }, { ids: columns.map(variable), count, rows });
  }
  async function submit(value) {
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await page.evaluate((input) => {
      if (!input) { Entry.container.setInputValue(input); return; }
      Entry.stage.inputField.value(input);
      Entry.dispatchEvent("canvasInputComplete");
    }, value);
    await expect("문자 입력 열림", "");
  }

  async function checkUiPointer() {
    const canvas = page.locator("#workspace canvas").first();
    async function press(sceneName, name) {
      if (sceneName === "mesg") await expect("문자 갱신 중", "");
      const scene = project.scenes.find((item) => item.name === sceneName);
      const target = project.objects.find((item) => item.scene === scene.id && item.name === name);
      assert.ok(target, "Requested UI object is missing");
      await page.waitForFunction((id) => Entry.container.getObject(id)?.entity?.getVisible(), target.id, { timeout: 8000 })
        .catch(() => { throw new Error("UI object did not become visible: " + name); });
      const box = await canvas.boundingBox();
      assert.ok(box, "Entry stage is unavailable");
      const [stageX, stageY] = await page.evaluate((id) => {
        const entity = Entry.container.getObject(id).entity;
        return [entity.getX(), entity.getY()];
      }, target.id);
      const x = box.x + (240 + stageX) * box.width / 480;
      const y = box.y + (135 - stageY) * box.height / 270;
      if (mobile) await page.touchscreen.tap(x, y);
      else await page.mouse.click(x, y);
    }

    await page.waitForTimeout(1800);
    await scene("call");
    await expect("전화 화면", "연락처");
    await press("call", "전화 탭 키패드");
    await expect("전화 화면", "키패드");
    for (const [key, value] of [["0", "0"], ["0", "00"], ["1", "001"]]) {
      await press("call", "전화 키 " + key);
      await expect("전화 키패드", value);
    }
    await press("call", "전화 발신 버튼");
    await expect("전화 화면", "connected");
    await press("call", "전화 종료 버튼");
    await expect("전화 상태", "idle");
    await press("call", "전화 탭 최근");
    await expect("전화 화면", "최근");
    assert.deepEqual(await lengths(phoneColumns), [1, 1, 1, 1]);
    console.log("PASS UI pointer: phone tabs, keypad, dial, end and recent");

    await scene("mesg");
    await expect("문자 화면", "목록");
    await press("mesg", "문자 상대 1");
    await expect("문자 화면", "대화");
    await press("mesg", "문자 입력창");
    await expect("문자 입력 열림", "1");
    await submit("synthetic pointer message");
    await expect("문자 다음 ID", 3);
    assert.equal(await last("문자 본문"), "synthetic pointer message");
    await press("mesg", "문자 이전 버튼");
    await expect("문자 표시 행", 1);
    await press("mesg", "문자 다음 버튼");
    await expect("문자 표시 행", 2);
    await press("mesg", "문자 보낸 말풍선 4");
    await expect("문자 화면", "선택");
    await press("mesg", "문자 선택 취소");
    await expect("문자 화면", "대화");
    await press("mesg", "문자 보낸 말풍선 4");
    await expect("문자 화면", "선택");
    await press("mesg", "문자 삭제 버튼");
    await expect("문자 화면", "대화");
    assert.deepEqual(await lengths(messageColumns), [1, 1, 1, 1, 1, 1]);
    await press("mesg", "문자 닫기 버튼");
    await expect("문자 화면", "목록");
    assert.equal(pageErrors.length, 0);
    console.log("PASS UI pointer: message open, compose, page, select, cancel, delete and close");
  }

  if (windowTest) {
    const { checkWindowStage1 } = await import("./entryjs-window-stage1.mjs");
    await checkWindowStage1({ page, project, mobile, selectScene: scene });
    assert.equal(pageErrors.length, 0, "Entry runtime errors during window checks");
  } else if (uiPointer) {
    await checkUiPointer();
  } else {
    // Let the stock boot script and the native seed-list reset finish before
    // the harness skips to an app. A forced jump can interrupt a pending reset.
    await page.waitForTimeout(1500);
    await expect("문자 갱신 중", "");
    assert.deepEqual(await lengths(messageColumns), [1, 1, 1, 1, 1, 1]);
    const ring = project.objects.find((o) => o.name === "전화 제목").sprite.sounds[0];
    await page.evaluate((id) => {
      const play = Entry.Utils.playSound;
      window.higraRingCalls = 0;
      Entry.Utils.playSound = function (...args) {
        if (args[0] === id) window.higraRingCalls++;
        return play.apply(this, args);
      };
    }, ring.id);
    await scene("call");
    await expect("전화 상태", "idle");
    if (process.env.HIGRA_PHASE3 === "1") {
      const music = project.messages.find((m) => m.name === "음악 재생").id;
      await page.evaluate((id) => Entry.engine.raiseMessage(id), music);
      await expect("음악 상태", "playing");
    }
    if (mobile) {
      const canvas = page.locator("#workspace canvas").first();
      const box = await canvas.boundingBox();
      assert.ok(box);
      await page.touchscreen.tap(box.x + box.width * (240 - 68) / 480,
                                 box.y + box.height * (135 + 72) / 270);
      await expect("전화 키패드", "001");
      console.log("Mobile contact hitbox tapped");
    }
    await trigger("call", "전화 수신 버튼");
    await expect("전화 상태", "incoming");
    await page.waitForFunction(() => window.higraRingCalls > 0, null, { timeout: 6000 });
    if (process.env.HIGRA_PHASE3 === "1") await expect("음악 상태", "paused");
    await trigger("call", "전화 받기 버튼");
    await expect("전화 상태", "connected");
    if (previews) {
      await page.waitForTimeout(350);
      await page.locator("#workspace canvas").first().screenshot({ path: path.join(previews, "phone.png") });
    }
    await Promise.all([trigger("call", "전화 종료 버튼"), trigger("call", "전화 종료 버튼")]);
    await expect("전화 상태", "idle");
    assert.deepEqual(await lengths(phoneColumns), [1, 1, 1, 1]);
    if (process.env.HIGRA_PHASE3 === "1") await expect("음악 상태", "playing");
    await trigger("call", "전화 상대 1");
    await expect("전화 키패드", "001");
    await trigger("call", "전화 발신 버튼");
    await expect("전화 상태", "outgoing");
    await expect("전화 상태", "connected");
    await trigger("call", "전화 종료 버튼");
    await expect("전화 상태", "idle");
    await seed(phoneColumns, 20, ["sim-info", "incoming", "통화 종료", 1]);
    await trigger("call", "전화 수신 버튼");
    await expect("전화 상태", "incoming");
    // Backdate the start time so the real timer branch runs without a 30 s sleep.
    if (process.env.HIGRA_REAL_TIMEOUT !== "1") {
      await page.evaluate((id) => Entry.variableContainer.getVariable(id).setValue(-100), variable("전화 시작 시각"));
    }
    await expect("전화 상태", "idle", 40000);
    assert.equal(await last("전화 기록 결과"), "부재중");
    assert.deepEqual(await lengths(phoneColumns), [20, 20, 20, 20]);
    await trigger("call", "전화 수신 버튼");
    await expect("전화 상태", "incoming");
    await trigger("call", "backButton1");
    await page.waitForFunction((id) => Entry.scene.selectedScene.id === id,
      project.scenes.find((s) => s.name === "home").id, { timeout: 6000 });
    await expect("전화 상태", "idle");
    console.log("EntryJS call: double-end, missed timeout, cap and native Back passed");

    await scene("mesg");
    await trigger("mesg", "문자 상대 1");
    await expect("문자 선택 상대", "sim-info");
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await submit("synthetic smoke message");
    await expect("문자 다음 ID", 3);
    assert.deepEqual(await lengths(messageColumns), [2, 2, 2, 2, 2, 2]);
    await expect("문자 표시 행", 2);
    if (previews) {
      await page.waitForTimeout(350);
      await page.locator("#workspace canvas").first().screenshot({ path: path.join(previews, "messages.png") });
    }
    await trigger("mesg", "문자 이전 버튼");
    await expect("문자 표시 행", 1);
    await trigger("mesg", "문자 다음 버튼");
    await expect("문자 표시 행", 2);
    await trigger("mesg", "문자 삭제 버튼");
    await expect("문자 표시 행", 1);
    await trigger("mesg", "문자 닫기 버튼");
    await expect("문자 선택 상대", "");
    await trigger("mesg", "문자 수신 버튼");
    await expect("문자 상대 1 미확인", 1);
    await trigger("mesg", "문자 상대 1");
    await expect("문자 상대 1 미확인", 0);
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await submit("");
    await expect("문자 다음 ID", 4);
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await submit("/취소");
    await expect("문자 다음 ID", 4);
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await trigger("mesg", "문자 닫기 버튼");
    await expect("문자 선택 상대", "");
    await trigger("mesg", "문자 상대 1");
    await submit("discarded after close");
    await expect("문자 다음 ID", 4);
    await trigger("mesg", "문자 상대 1");
    await expect("문자 선택 상대", "sim-info");
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await submit("한".repeat(101));
    await expect("문자 다음 ID", 4);
    await seed(messageColumns, 100, [1, "sim-info", "system", "synthetic cap", 0, 1]);
    await trigger("mesg", "문자 작성 버튼");
    await expect("문자 입력 열림", "1");
    await submit("한".repeat(100));
    await expect("문자 다음 ID", 5);
    assert.deepEqual(await lengths(messageColumns), [100, 100, 100, 100, 100, 100]);
    // Use a short dirtied session so the original boot transition can also execute.
    await seed(messageColumns, 2, [5, "sim-info", "self", "synthetic session", 0, 1]);
    await seed(phoneColumns, 2, ["sim-info", "incoming", "통화 종료", 1]);
    await scene("boot");
    await page.evaluate(() => Entry.engine.fireEvent("start"));
    await expect("문자 다음 ID", 2);
    await page.waitForFunction((ids) =>
      ids.every((id, i) => Entry.variableContainer.getList(id).getArray().length === (i < 4 ? 0 : 1)),
      [...phoneColumns, ...messageColumns].map(variable));
    assert.equal(pageErrors.length, 0);
    console.log("EntryJS messages: compose, send, page, delete, close, receive and read passed");
  }
} finally {
  await browser.close();
  await server.close();
}
