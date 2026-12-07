// Independent Phase 3 edge cases on native blocks in the pinned local EntryJS player.
// Events are injected (scene/click/signal); this is not pointer, audio or official-import evidence.
// Each case prints PASS or FAIL with measured values and the script exits non-zero on any FAIL.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [upstream, playwright, chromiumPath, root] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-edge.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
const local = (dir, file) => import(pathToFileURL(path.resolve(dir, file)));
const { serveProject } = await local(upstream, "packages/player/index.ts");
const { chromium } = await local(".", playwright);
const project = JSON.parse(readFileSync(path.join(root, "temp/project.json"), "utf8"));

// Test-only signal that runs the real shell function (same approach as entryjs-system.mjs).
const shellScene = project.scenes.find(({ name }) => name === "shell").id;
const endpoint = project.objects.find(({ name, scene }) => name === "shell" && scene === shellScene);
const signal = "edgeshell";
const done = "edgedone";
project.messages.push({ id: signal, name: "Synthetic edge shell runner" });
project.variables.push({ ...project.variables.find((v) => v.name === "셸 활성화"), id: done,
  name: "Synthetic edge done", value: 0, visible: false });
const script = JSON.parse(endpoint.script);
script.push([
  { id: "edgeevt", type: "when_message_cast", params: [null, signal], statements: [] },
  { id: "edgeinv", type: "func_5o8w", params: [], statements: [] },
  { id: "edgeset", type: "set_variable", params: [done,
    { id: "edgeone", type: "number", params: ["1"], statements: [] }, null], statements: [] },
]);
endpoint.script = JSON.stringify(script);

const urls = new Set(project.objects.flatMap(({ sprite }) =>
  [...(sprite?.pictures ?? []), ...(sprite?.sounds ?? [])].map((item) => item.fileurl)));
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

// kind: "normative" (required product behaviour), "invariant" (must never break, e.g.
// aligned columns or no growth) or "info" (an observation, never counted as a pass).
const results = [];
function record(name, ok, detail, kind = "normative") {
  results.push({ name, ok: kind === "info" ? null : ok, detail, kind });
  console.log(`${kind === "info" ? "INFO" : ok ? "PASS" : "FAIL"} [${kind}] ${name}: ${detail}`);
}

const server = await serveProject({ project, assets, assetDirs: [], name: "synthetic-edge",
  cwd: upstream, port: 0, reload: false });
const browser = await chromium.launch({ executablePath: chromiumPath });
try {
  const page = await browser.newPage();
  const runtimeErrors = [];
  page.on("pageerror", (error) => runtimeErrors.push(String(error).slice(0, 120)));
  page.on("console", (event) => {
    if (process.env.EDGE_DEBUG && event.type() === "error") console.error(`[page] ${event.text().slice(0, 400)}`);
    if (/Runtime Error/.test(event.text())) runtimeErrors.push(event.text().slice(0, 120));
  });
  const origin = new URL(server.url).origin;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin && !url.pathname.startsWith("/api/")) return route.continue();
    if (route.request().method() === "GET" && vendor.has(url.href)) return route.fulfill(vendor.get(url.href));
    return route.abort();
  });
  await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"),
    null, { timeout: 30_000 });
  await page.locator("#start-gate").click();
  await page.locator("#start-gate").waitFor({ state: "detached" });
  if (process.env.EDGE_DEBUG) await page.evaluate(() => {
    const report = window.tessReportError;
    window.tessReportError = (kind, error) => { console.error(`[report] ${kind} ${error?.message} ${String(error?.stack).slice(0, 900)}`); return report(kind, error); };
  });

  const sceneId = (name) => project.scenes.find((s) => s.name === name).id;
  const variable = (name) => {
    const found = project.variables.find((v) => v.name === name);
    if (!found) throw new Error(`missing variable ${name}`);
    return found.id;
  };
  const message = (name) => project.messages.find((m) => m.name === name).id;
  const read = (name) => page.evaluate((id) => Entry.variableContainer.getVariable(id).getValue(), variable(name));
  const write = (name, value) => page.evaluate(([id, value]) =>
    Entry.variableContainer.getVariable(id).setValue(value), [variable(name), value]);
  const rows = (name) => page.evaluate((id) =>
    Entry.variableContainer.getList(id).getArray().map((row) => row.data), variable(name));
  const lengths = (columns) => page.evaluate((ids) =>
    ids.map((id) => Entry.variableContainer.getList(id).getArray().length), columns.map(variable));
  const currentScene = () => page.evaluate(() => Entry.scene.selectedScene.id);
  async function scene(name) {
    await page.evaluate((id) => {
      Entry.scene.selectScene(Entry.scene.getSceneById(id));
      Entry.engine.fireEvent("when_scene_start");
    }, sceneId(name));
  }
  async function waitScene(name, timeout = 10000) {
    await page.waitForFunction((id) => Entry.scene.selectedScene.id === id, sceneId(name), { timeout });
  }
  // Required wait: a timeout throws and fails the enclosing case.
  async function waitValue(name, expected, timeout = 8000) {
    await page.waitForFunction(({ id, expected }) =>
      String(Entry.variableContainer.getVariable(id).getValue()) === String(expected),
      { id: variable(name), expected }, { timeout }).catch(async () => {
        throw new Error(`timeout waiting for ${name} = ${JSON.stringify(expected)} (is ${JSON.stringify(String(await read(name)).slice(0, 40))})`);
      });
  }
  // Shell readiness: the start thread prints the banner and the prompt one character per
  // frame (~1.8 s) through the same globals the command function uses. Ready means the
  // screen ends with the prompt and has not changed for 150 ms.
  async function shellReady(timeout = 10000) {
    const ids = ["셸 활성화", "셸 화면 문자열"].map(variable);
    const end = Date.now() + timeout;
    let last = null, since = Date.now();
    while (Date.now() < end) {
      const [active, screen] = await page.evaluate((ids) => ids.map((id) =>
        String(Entry.variableContainer.getVariable(id).getValue())), ids);
      const key = active + screen;
      if (key !== last) { last = key; since = Date.now(); }
      else if (active === "1" && /\$ $/.test(screen) && Date.now() - since >= 150) return;
      await page.waitForTimeout(25);
    }
    throw new Error("timeout waiting for the shell prompt");
  }
  // Bounded observation: true only if the value stays as given for the whole window.
  async function holds(name, expected, ms) {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (String(await read(name)) !== String(expected)) return false;
      await page.waitForTimeout(50);
    }
    return true;
  }
  // Fire several native events in the same JavaScript task (same Entry tick).
  async function burst(events) {
    await page.evaluate((events) => {
      for (const [kind, target] of events) {
        if (kind === "signal") Entry.engine.raiseMessage(target);
        else Entry.engine.fireEventOnEntity(kind, Entry.container.getObject(target).entity);
      }
    }, events);
  }
  const object = (sceneName, name) =>
    project.objects.find((o) => o.name === name && o.scene === sceneId(sceneName)).id;
  // Original HigraOS buttons react on release (click_canceled); the new app buttons on press.
  const RELEASE = /^(backButton|startStop$|nextButton$|prevButton$)/;
  const click = (sceneName, name) => [RELEASE.test(name) ? "when_object_click_canceled"
    : "when_object_click", object(sceneName, name)];
  const settle = (ms = 400) => page.waitForTimeout(ms);
  // Barrier: a raised signal only creates executors; its handlers run on a later engine tick.
  // Wait for real ticks (not wall time) before reading state the handlers change.
  async function ticks(n = 2) {
    const t0 = await page.evaluate(() => createjs.Ticker.getTicks());
    await page.waitForFunction(([t0, n]) => createjs.Ticker.getTicks() >= t0 + n, [t0, n], { timeout: 5000 });
  }
  const aligned = (values) => values.every((v) => v === values[0]);

  const phoneColumns = ["전화 기록 상대", "전화 기록 방향", "전화 기록 결과", "전화 기록 시간"];
  const messageColumns = ["문자 ID", "문자 상대", "문자 보낸 쪽", "문자 본문", "문자 시각", "문자 읽음"];

  await page.waitForTimeout(1500);
  await waitValue("문자 갱신 중", "");
  const play = message("음악 재생");
  const pause = message("음악 일시정지");

  const only = process.env.EDGE_ONLY ?? "PMVBAKG";
  // ---------- Phone ----------
  async function phoneCase(name, body) {
    if (!only.includes("P")) return;
    await scene("call");
    await waitValue("전화 상태", "idle");
    try { await body(); } catch (error) { record(name, false, `exception ${String(error).slice(0, 160)}`); }
  }

  await phoneCase("P1 Back during connected call restores music and records once", async () => {
    await burst([["signal", play]]);
    await waitValue("음악 상태", "playing");
    const before = (await lengths(phoneColumns))[0];
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("음악 상태", "paused");
    await burst([click("call", "전화 받기 버튼")]);
    await waitValue("전화 상태", "connected");
    await burst([click("call", "backButton1")]);
    await waitScene("home");
    await settle();
    const lens = await lengths(phoneColumns);
    const music = await read("음악 상태");
    const state = await read("전화 상태");
    const ringAt = await read("전화 다음 벨소리 시각");
    const outcome = (await rows("전화 기록 결과")).at(-1);
    record("P1 Back during connected call restores music and records once",
      state === "idle" && music === "playing" && lens[0] === before + 1 && aligned(lens) && Number(ringAt) === 0,
      `state=${state} music=${music} rows ${before}->${lens.join("/")} outcome=${outcome} ringAt=${ringAt}`);
  });

  await phoneCase("P2 User-paused music stays paused after a call", async () => {
    await burst([["signal", pause]]);
    await waitValue("음악 상태", "paused");
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("전화 상태", "incoming");
    await burst([click("call", "전화 종료 버튼")]);
    await waitValue("전화 상태", "idle");
    await settle();
    const music = await read("음악 상태");
    const flag = await read("전화 음악 재개");
    record("P2 User-paused music stays paused after a call", music === "paused" && Number(flag) === 0,
      `music=${music} resumeFlag=${flag}`);
  });

  await phoneCase("P3 Ownership: user pauses again during a call", async () => {
    await burst([["signal", play]]);
    await waitValue("음악 상태", "playing");
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("음악 상태", "paused");
    // The user resumes and then pauses music manually while ringing.
    await burst([["signal", play]]);
    await waitValue("음악 상태", "playing");
    await burst([["signal", pause]]);
    await waitValue("음악 상태", "paused");
    await burst([click("call", "전화 종료 버튼")]);
    await waitValue("전화 상태", "idle");
    await settle();
    const music = await read("음악 상태");
    // Informational: the patch resumes because its flag is still set; whether that is desired is a design call.
    record("P3 Ownership: user pauses again during a call", true,
      `music after call=${music} (220 alone resumes whenever its flag is set; 240 keeps the user's last action)`, "info");
  });

  await phoneCase("P4 End click and timeout in the same tick record one row", async () => {
    const before = (await lengths(phoneColumns))[0];
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("전화 상태", "incoming");
    await write("전화 시작 시각", -100);
    await burst([click("call", "전화 종료 버튼"), click("call", "전화 종료 버튼")]);
    await waitValue("전화 상태", "idle");
    await settle(600);
    const lens = await lengths(phoneColumns);
    const outcome = (await rows("전화 기록 결과")).at(-1);
    record("P4 End click and timeout in the same tick record one row",
      lens[0] === Math.min(before + 1, 20) && aligned(lens),
      `rows ${before}->${lens.join("/")} outcome=${outcome}`, "invariant");
  });

  await phoneCase("P5 End and Back in the same tick", async () => {
    const before = (await lengths(phoneColumns))[0];
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("전화 상태", "incoming");
    await burst([click("call", "전화 받기 버튼")]);
    await waitValue("전화 상태", "connected");
    await burst([click("call", "전화 종료 버튼"), click("call", "backButton1")]);
    await waitScene("home");
    await settle(600);
    const lens = await lengths(phoneColumns);
    const state = await read("전화 상태");
    record("P5 End and Back in the same tick", state === "idle" && lens[0] === Math.min(before + 1, 20) && aligned(lens),
      `state=${state} rows ${before}->${lens.join("/")}`);
  });

  await phoneCase("P5b End and Back in the same tick while music was paused by the call", async () => {
    await burst([["signal", play]]);
    await waitValue("음악 상태", "playing");
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("음악 상태", "paused");
    await burst([click("call", "전화 받기 버튼")]);
    await waitValue("전화 상태", "connected");
    await burst([click("call", "전화 종료 버튼"), click("call", "backButton1")]);
    await waitScene("home");
    await settle(800);
    const music = await read("음악 상태");
    const state = await read("전화 상태");
    const flag = await read("전화 음악 재개");
    record("P5b End and Back in the same tick while music was paused by the call",
      music === "playing" && state === "idle",
      `music=${music} state=${state} resumeFlag=${flag}`);
  });

  await phoneCase("P6 Repeated incoming signal while busy starts one call", async () => {
    const before = (await lengths(phoneColumns))[0];
    const sig = message("전화 수신");
    await burst([["signal", sig], ["signal", sig], ["signal", sig]]);
    await waitValue("전화 상태", "incoming");
    await settle();
    await burst([click("call", "전화 키 1"), click("call", "전화 발신 버튼")]);
    await settle();
    const state = await read("전화 상태");
    await burst([click("call", "전화 종료 버튼")]);
    await waitValue("전화 상태", "idle");
    await settle();
    const lens = await lengths(phoneColumns);
    record("P6 Repeated incoming signal while busy starts one call",
      state === "incoming" && lens[0] === Math.min(before + 1, 20) && aligned(lens),
      `state during=${state} rows ${before}->${lens.join("/")}`, "invariant");
  });

  for (const gap of [17, 50, 120]) {
    await phoneCase(`P5c End then Back ${gap} ms later`, async () => {
      await burst([["signal", play]]);
      await waitValue("음악 상태", "playing");
      await burst([click("call", "전화 수신 버튼")]);
      await waitValue("음악 상태", "paused");
      await burst([click("call", "전화 받기 버튼")]);
      await waitValue("전화 상태", "connected");
      await burst([click("call", "전화 종료 버튼")]);
      await page.waitForTimeout(gap);
      await burst([click("call", "backButton1")]);
      await waitScene("home");
      await settle(800);
      const music = await read("음악 상태");
      const state = await read("전화 상태");
      record(`P5c End then Back ${gap} ms later`, music === "playing" && state === "idle", `music=${music} state=${state}`);
    });
  }

  await phoneCase("P7 Repeated Back with 종료 in the same frame", async () => {
    const before = (await lengths(phoneColumns))[0];
    await burst([click("call", "전화 수신 버튼")]);
    await waitValue("전화 상태", "incoming");
    await burst([click("call", "전화 받기 버튼")]);
    await waitValue("전화 상태", "connected");
    await burst([click("call", "전화 종료 버튼"), click("call", "backButton1"), click("call", "backButton1")]);
    await waitScene("home");
    await settle(800);
    const lens = await lengths(phoneColumns);
    const state = await read("전화 상태");
    record("P7 Repeated Back with 종료 in the same frame",
      state === "idle" && lens[0] === Math.min(before + 1, 20) && aligned(lens),
      `state=${state} rows ${before}->${lens.join("/")}`);
  });

  await phoneCase("P8 Forced stale finishing: Back blocks, scene start recovers", async () => {
    await settle(600);
    await write("전화 상태", "finishing");
    await burst([click("call", "backButton1")]);
    await page.waitForTimeout(1500);
    const stayed = (await currentScene()) === sceneId("call");
    await scene("home");
    await scene("call");
    await waitValue("전화 상태", "idle");
    record("P8 Forced stale finishing: Back blocks, scene start recovers", true,
      `Back navigated=${!stayed} (230 waits on finishing); state after call re-entry=idle. A stale finishing cannot arise inside the scene without killing the finish thread.`, "info");
  });

  // Follow-up 240: the user's last manual music action during a call wins.
  const has = (name) => project.variables.some((v) => v.name === name);
  for (const [id, manual, expected] of [
    ["P9a", [play, pause], "paused"],
    ["P9b", [play], "playing"],
    ["P9c", [pause], "paused"],
    ["P9d", [], "playing"],
  ]) {
    const name = `${id} Music after a call with manual actions [${manual.map((m) => m === play ? "재생" : "일시정지").join(", ") || "none"}]`;
    if (!has("전화 음악 자체 조작")) {
      if (id === "P9a" && only.includes("P")) record("P9 Manual music control during a call", true, "240 not in this candidate", "info");
      continue;
    }
    await phoneCase(name, async () => {
      await burst([["signal", play]]);
      await waitValue("음악 상태", "playing");
      await burst([click("call", "전화 수신 버튼")]);
      await waitValue("음악 상태", "paused");
      await burst([click("call", "전화 받기 버튼")]);
      await waitValue("전화 상태", "connected");
      for (const signal of manual) {
        await burst([["signal", signal]]);
        await waitValue("음악 상태", signal === play ? "playing" : "paused");
      }
      await burst([click("call", "전화 종료 버튼")]);
      await waitValue("전화 상태", "idle");
      await settle(600);
      const music = await read("음악 상태");
      const flag = await read("전화 음악 재개");
      const mark = await read("전화 음악 자체 조작");
      record(name, music === expected && Number(flag) === 0 && Number(mark) === 0,
        `music=${music} (expected ${expected}) resumeFlag=${flag} marker=${mark}`);
    });
  }
  if (has("전화 음악 자체 조작")) {
    // Documented limit: a manual action in the same frame as the call's own bracketed cast.
    await phoneCase("P9e Manual pause in the same frame as the incoming call's own pause", async () => {
      await burst([["signal", play]]);
      await waitValue("음악 상태", "playing");
      await burst([click("call", "전화 수신 버튼"), ["signal", pause]]);
      await waitValue("음악 상태", "paused");
      const flagDuring = await read("전화 음악 재개");
      await burst([click("call", "전화 받기 버튼")]);
      await waitValue("전화 상태", "connected");
      await burst([click("call", "전화 종료 버튼")]);
      await waitValue("전화 상태", "idle");
      await settle(600);
      record("P9e Manual pause in the same frame as the incoming call's own pause", true,
        `music after call=${await read("음악 상태")} resumeFlag during call=${flagDuring} marker=${await read("전화 음악 자체 조작")} (observed order in this player only: the manual signal was handled outside the marker window when resumeFlag=0)`, "info");
    });
  }

  // ---------- Messages ----------
  async function messageCase(name, body) {
    if (!only.includes("M")) return;
    await scene("mesg");
    await waitValue("문자 갱신 중", "");
    try { await body(); } catch (error) { record(name, false, `exception ${String(error).slice(0, 160)}`); }
  }
  async function idsOk() {
    const ids = (await rows("문자 ID")).map(Number);
    return ids.every((id, i) => i === 0 || id > ids[i - 1]);
  }
  const arrival = message("문자 도착");

  async function waitNext(target, timeout = 30000) {
    return page.waitForFunction(({ id, target }) =>
      Number(Entry.variableContainer.getVariable(id).getValue()) >= target,
      { id: variable("문자 다음 ID"), target }, { timeout }).catch(() => {
        throw new Error(`timeout waiting for 문자 다음 ID >= ${target}`);
      });
  }
  // The receiver runs in the frame after a signal; the display loop drains one arrival per 0.2 s.
  await messageCase("M1 Five arrivals in separate frames are all stored, aligned", async () => {
    const before = (await lengths(messageColumns))[0];
    const next = Number(await read("문자 다음 ID"));
    for (let i = 0; i < 5; i++) { await burst([["signal", arrival]]); await page.waitForTimeout(40); }
    await waitNext(next + 5);
    await waitValue("문자 도착 대기", 0);
    await waitValue("문자 갱신 중", "");
    const lens = await lengths(messageColumns);
    const nextAfter = Number(await read("문자 다음 ID"));
    record("M1 Five arrivals in separate frames are all stored, aligned",
      lens[0] === before + 5 && aligned(lens) && nextAfter === next + 5 && await idsOk(),
      `rows ${before}->${lens.join("/")} nextId ${next}->${nextAfter}`, "invariant");
  });

  await messageCase("M1b Same-frame duplicate arrival signals (informational)", async () => {
    const next = Number(await read("문자 다음 ID"));
    await burst(Array.from({ length: 5 }, () => ["signal", arrival]));
    await waitNext(next + 1, 3000).catch(() => {});
    await page.waitForTimeout(2000);
    await waitValue("문자 도착 대기", 0);
    const processed = Number(await read("문자 다음 ID")) - next;
    record("M1b Same-frame duplicate arrival signals", true,
      `${processed}/5 stored from five same-frame signals`, "info");
  });

  await messageCase("M2 Arrivals beyond the 100 pending bound while the lock is held", async () => {
    const next = Number(await read("문자 다음 ID"));
    await write("문자 갱신 중", "1");
    for (let i = 0; i < 105; i++) {
      await page.evaluate(([lock, sig]) => {
        Entry.variableContainer.getVariable(lock).setValue("1"); Entry.engine.raiseMessage(sig);
      }, [variable("문자 갱신 중"), arrival]);
      await page.waitForTimeout(20);
    }
    await page.waitForTimeout(300);
    const pendingPeak = Number(await read("문자 도착 대기"));
    await write("문자 갱신 중", "");
    await waitValue("문자 도착 대기", 0, 60000);
    await waitValue("문자 갱신 중", "");
    const lens = await lengths(messageColumns);
    const processed = Number(await read("문자 다음 ID")) - next;
    record("M2 Arrivals beyond the 100 pending bound while the lock is held",
      pendingPeak === 100 && processed === 100 && aligned(lens) && lens[0] <= 100 && await idsOk(),
      `pending peak=${pendingPeak} stored=${processed}/105 (5 over the bound not stored) rows=${lens.join("/")}`, "invariant");
  });

  await messageCase("M3 Arrivals while the compose modal is open", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    const next = Number(await read("문자 다음 ID"));
    await burst([click("mesg", "문자 작성 버튼")]);
    await waitValue("문자 입력 열림", "1");
    await burst([["signal", arrival]]); await page.waitForTimeout(40); await burst([["signal", arrival]]);
    await waitNext(next + 2);
    await waitValue("문자 갱신 중", "");
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await page.evaluate(() => { Entry.stage.inputField.value("edge compose"); Entry.dispatchEvent("canvasInputComplete"); });
    await waitValue("문자 입력 열림", "");
    await waitValue("문자 갱신 중", "");
    const lens = await lengths(messageColumns);
    const nextAfter = Number(await read("문자 다음 ID"));
    const bodies = await rows("문자 본문");
    record("M3 Arrivals while the compose modal is open",
      nextAfter === next + 3 && aligned(lens) && bodies.includes("edge compose") && await idsOk(),
      `nextId ${next}->${nextAfter} rows=${lens.join("/")} composedStored=${bodies.includes("edge compose")}`);
  });

  await messageCase("M3b Submit while another mutation holds the lock", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    const next = Number(await read("문자 다음 ID"));
    await burst([click("mesg", "문자 작성 버튼")]);
    await waitValue("문자 입력 열림", "1");
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    // Model a scan (open/prev/next/delete) that is still running when the user submits.
    await write("문자 갱신 중", "1");
    let waitingHeld, idHeld;
    try {
      await page.evaluate(() => { Entry.stage.inputField.value("submitted during scan"); Entry.dispatchEvent("canvasInputComplete"); });
      // While the lock is held the compose thread must keep its ownership and not write.
      waitingHeld = await holds("문자 입력 열림", "1", 800);
      idHeld = Number(await read("문자 다음 ID")) === next;
    } finally {
      await write("문자 갱신 중", "");
    }
    await waitValue("문자 입력 열림", "");
    await waitValue("문자 갱신 중", "");
    const bodies = await rows("문자 본문");
    const stored = bodies.filter((b) => b === "submitted during scan").length;
    const nextAfter = Number(await read("문자 다음 ID"));
    record("M3b Submit while another mutation holds the lock",
      waitingHeld && idHeld && stored === 1 && nextAfter === next + 1,
      `held while locked=${waitingHeld} idUnchangedWhileLocked=${idHeld} stored=${stored} nextId ${next}->${nextAfter}`);
  });

  await messageCase("M3d Tap 이전 while composing, then submit", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    const next = Number(await read("문자 다음 ID"));
    await burst([click("mesg", "문자 작성 버튼")]);
    await waitValue("문자 입력 열림", "1");
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await burst([click("mesg", "문자 이전 버튼")]);
    await waitValue("문자 갱신 중", "1", 2000);
    // Submit in the same task as the lock check so the scan is provably still running.
    const locked = await page.evaluate((id) => {
      const held = String(Entry.variableContainer.getVariable(id).getValue()) === "1";
      Entry.stage.inputField.value("submitted after prev"); Entry.dispatchEvent("canvasInputComplete");
      return held;
    }, variable("문자 갱신 중"));
    await waitValue("문자 입력 열림", "", 20000);
    await waitValue("문자 갱신 중", "", 20000);
    const stored = (await rows("문자 본문")).filter((b) => b === "submitted after prev").length;
    const nextAfter = Number(await read("문자 다음 ID"));
    record("M3d Tap 이전 while composing, then submit",
      locked && stored === 1 && nextAfter === next + 1,
      `lockHeldAtSubmit=${locked} stored=${stored} nextId ${next}->${nextAfter}`);
  });

  await messageCase("M6 Compose waiting on a stuck lock is discarded by scene exit, then recovers", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    const next = Number(await read("문자 다음 ID"));
    await burst([click("mesg", "문자 작성 버튼")]);
    await waitValue("문자 입력 열림", "1");
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await write("문자 갱신 중", "1");
    await page.evaluate(() => { Entry.stage.inputField.value("never released"); Entry.dispatchEvent("canvasInputComplete"); });
    const waiting = await holds("문자 입력 열림", "1", 1000);
    await burst([click("mesg", "backButton2")]);
    await waitScene("home");
    await scene("mesg");
    await waitValue("문자 갱신 중", "");
    await waitValue("문자 입력 열림", "");
    const discarded = !(await rows("문자 본문")).includes("never released") && Number(await read("문자 다음 ID")) === next;
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    await burst([click("mesg", "문자 작성 버튼")]);
    await waitValue("문자 입력 열림", "1");
    await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
    await page.evaluate(() => { Entry.stage.inputField.value("after recovery"); Entry.dispatchEvent("canvasInputComplete"); });
    await waitValue("문자 입력 열림", "");
    await waitValue("문자 갱신 중", "");
    const recovered = (await rows("문자 본문")).filter((b) => b === "after recovery").length === 1;
    record("M6 Compose waiting on a stuck lock is discarded by scene exit, then recovers",
      waiting && discarded && recovered,
      `waitedWhileStuck=${waiting} discardedOnExit=${discarded} composeAfterReentry=${recovered}`);
  });

  await messageCase("M3c How long a scan holds the lock", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    const size = (await lengths(messageColumns))[0];
    const t0 = Date.now();
    await burst([click("mesg", "문자 이전 버튼")]);
    await page.waitForFunction((id) => String(Entry.variableContainer.getVariable(id).getValue()) === "1",
      variable("문자 갱신 중"), { timeout: 2000, polling: 5 }).catch(() => {});
    await waitValue("문자 갱신 중", "", 20000);
    record("M3c How long a scan holds the lock", true,
      `${Date.now() - t0} ms for one 이전 scan over ${size} rows`, "info");
  });

  await messageCase("M4 Pending arrivals survive leaving and re-entering mesg", async () => {
    const next = Number(await read("문자 다음 ID"));
    await write("문자 갱신 중", "1");
    await burst([["signal", arrival]]); await page.waitForTimeout(40); await burst([["signal", arrival]]);
    await page.waitForTimeout(200);
    const pendingHeld = Number(await read("문자 도착 대기"));
    await scene("home");
    await settle();
    const pendingAway = Number(await read("문자 도착 대기"));
    await burst([["signal", arrival]]);
    await settle();
    const pendingAfterAwaySignal = Number(await read("문자 도착 대기"));
    await scene("mesg");
    await waitValue("문자 도착 대기", 0);
    await waitNext(next + pendingAfterAwaySignal, 5000);
    const processed = Number(await read("문자 다음 ID")) - next;
    const lens = await lengths(messageColumns);
    record("M4 Pending arrivals survive leaving and re-entering mesg",
      processed === 2 && aligned(lens),
      `queued in mesg=2 (sampled pending ${pendingHeld}); pending while away=${pendingAway}; a signal raised outside mesg added ${pendingAfterAwaySignal - pendingAway} (Entry delivers only to the current scene); stored on return=${processed}`);
  });

  await messageCase("M5 Delete during an arrival burst keeps columns aligned", async () => {
    await burst([click("mesg", "문자 상대 1")]);
    await waitValue("문자 갱신 중", "");
    await burst([click("mesg", "문자 삭제 버튼"), ["signal", arrival], ["signal", arrival], click("mesg", "문자 이전 버튼")]);
    await ticks();                                   // let the arrival handlers count first
    await waitValue("문자 도착 대기", 0, 60000);
    await waitValue("문자 갱신 중", "");
    await settle();
    const lens = await lengths(messageColumns);
    const row = Number(await read("문자 표시 행"));
    const peer = await read("문자 선택 상대");
    const owner = row > 0 ? (await rows("문자 상대"))[row - 1] : "";
    record("M5 Delete during an arrival burst keeps columns aligned",
      aligned(lens) && await idsOk() && (row === 0 || owner === peer),
      `rows=${lens.join("/")} shownRow=${row} rowOwnedBySelected=${row === 0 || owner === peer}`, "invariant");
    await burst([click("mesg", "문자 닫기 버튼")]);
  });

  // M7 root cause (deterministic): a signal raised in one JavaScript task is not counted until
  // the next engine tick, so "pending = 0" read right after raising is a false barrier. M5
  // used it and could leave up to two arrivals queued; M7 then had fewer free slots.
  if (only.includes("M") && has("문자 누락 수")) await messageCase("M7r Pending reads 0 until the arrival handlers' tick", async () => {
    await waitValue("문자 도착 대기", 0, 60000);
    const same = await page.evaluate(([lock, sig, pend]) => {
      Entry.variableContainer.getVariable(lock).setValue("1");
      Entry.engine.raiseMessage(sig); Entry.engine.raiseMessage(sig);
      return String(Entry.variableContainer.getVariable(pend).getValue());
    }, [variable("문자 갱신 중"), arrival, variable("문자 도착 대기")]);
    await ticks();
    const later = await read("문자 도착 대기");
    await write("문자 갱신 중", "");
    await waitValue("문자 도착 대기", 0, 60000);
    record("M7r Pending reads 0 until the arrival handlers' tick", same === "0" && String(later) === "2",
      `pending in the raising task=${same}, after two ticks=${later} (harness barriers must wait for ticks)`, "invariant");
  });

  // Follow-up 340: arrivals beyond the pending bound are counted and shown.
  if (only.includes("M")) {
    if (!has("문자 누락 수")) record("M7 Overflow notice", true, "340 not in this candidate", "info");
    else await messageCase("M7 Arrivals beyond the bound are counted and shown in the title", async () => {
      const title = object("mesg", "문자 제목");
      const text = () => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), title);
      // Precondition: earlier cases may leave queued arrivals; they would shift the bound.
      const pending0 = Number(await read("문자 도착 대기"));
      await waitValue("문자 도착 대기", 0, 60000);
      const dropped0 = Number(await read("문자 누락 수"));
      const next = Number(await read("문자 다음 ID"));
      // Trace per arrival: lock value seen before raising (anything but "1" after the first
      // means a consumer released the harness lock), pending and dropped after raising.
      const trace = [];
      try {
        for (let i = 0; i < 105; i++) {
          trace.push(await page.evaluate(([lock, sig, pend, drop]) => {
            const v = (id) => String(Entry.variableContainer.getVariable(id).getValue());
            const before = v(lock);
            Entry.variableContainer.getVariable(lock).setValue("1"); Entry.engine.raiseMessage(sig);
            return [before, v(pend), v(drop)];
          }, [variable("문자 갱신 중"), arrival, variable("문자 도착 대기"), variable("문자 누락 수")]));
          await page.waitForTimeout(20);
        }
        await page.waitForTimeout(300);
      } finally {
        await write("문자 갱신 중", "");
      }
      const released = trace.slice(1).filter(([before]) => before !== "1").length;
      const firstDrop = trace.findIndex(([, , d]) => Number(d) > dropped0);
      const m7trace = `lockReleasedBetweenArrivals=${released} firstDropSeenAtArrival=${firstDrop} pendingSeenAt0=${trace[0][1]}`;
      if (process.env.EDGE_DEBUG) console.log("M7 trace", JSON.stringify(trace));
      await waitValue("문자 도착 대기", 0, 60000);
      await waitValue("문자 누락 수", dropped0 + 5).catch((error) => { throw new Error(`${error.message} ${m7trace}`); });
      await page.waitForTimeout(400);
      const shown = await text();
      if (process.env.EDGE_PREVIEWS) await page.locator("#workspace canvas").first()
        .screenshot({ path: path.join(process.env.EDGE_PREVIEWS, "messages-overflow.png") });
      const stored = Number(await read("문자 다음 ID")) - next;
      const lens = await lengths(messageColumns);
      await burst([click("mesg", "문자 제목")]);
      await waitValue("문자 누락 수", 0);
      await page.waitForTimeout(400);
      const cleared = await text();
      record("M7 Arrivals beyond the bound are counted and shown in the title",
        shown === `문자 · 놓친 메시지 ${dropped0 + 5}건` && stored === 100 && aligned(lens) && cleared === "문자",
        `stored=${stored}/105 title=${JSON.stringify(shown)} afterTap=${JSON.stringify(cleared)} rows=${lens.join("/")} pendingAtStart=${pending0} ${m7trace}`);
    });
  }

  // Follow-up 340 stress: exact bound, same-frame dismiss + over-bound arrival, scene exit.
  if (only.includes("M") && has("문자 누락 수")) {
    const title = object("mesg", "문자 제목");
    const text = () => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), title);
    const titleFor = (n) => (n > 0 ? `문자 · 놓친 메시지 ${n}건` : "문자");
    const arrive = async (count) => {
      for (let i = 0; i < count; i++) {
        await page.evaluate(([lock, sig]) => {
          Entry.variableContainer.getVariable(lock).setValue("1"); Entry.engine.raiseMessage(sig);
        }, [variable("문자 갱신 중"), arrival]);
        await page.waitForTimeout(20);
      }
      await page.waitForTimeout(200);
    };
    await messageCase("M8a Pending bound: 99 and 100 are queued, the 101st is counted", async () => {
      await waitValue("문자 도착 대기", 0, 60000);
      await burst([click("mesg", "문자 제목")]);
      await waitValue("문자 누락 수", 0);
      const seen = [];
      try {
        await arrive(99);
        seen.push([Number(await read("문자 도착 대기")), Number(await read("문자 누락 수"))]);
        await arrive(1);
        seen.push([Number(await read("문자 도착 대기")), Number(await read("문자 누락 수"))]);
        await arrive(1);
        seen.push([Number(await read("문자 도착 대기")), Number(await read("문자 누락 수"))]);
      } finally {
        await write("문자 갱신 중", "");
      }
      await waitValue("문자 도착 대기", 0, 60000);
      const lens = await lengths(messageColumns);
      record("M8a Pending bound: 99 and 100 are queued, the 101st is counted",
        JSON.stringify(seen) === "[[99,0],[100,0],[100,1]]" && aligned(lens) && await idsOk(),
        `pending/dropped after 99,100,101 = ${JSON.stringify(seen)} rows=${lens.join("/")}`);
    });
    await messageCase("M8b Dismiss and an over-bound arrival in one frame keep the title consistent", async () => {
      let detail = "";
      await waitValue("문자 도착 대기", 0, 60000);
      try {
        await arrive(100);
        const before = Number(await read("문자 누락 수"));
        await burst([click("mesg", "문자 제목"), ["signal", arrival]]);
        await page.waitForTimeout(600);
        const after = Number(await read("문자 누락 수"));
        const shown = await text();
        detail = `dropped before=${before} after=${after} title=${JSON.stringify(shown)}`;
        record("M8b Dismiss and an over-bound arrival in one frame keep the title consistent",
          (after === 0 || after === 1) && shown === titleFor(after), detail, "invariant");
      } finally {
        await write("문자 갱신 중", "");
      }
      await waitValue("문자 도착 대기", 0, 60000);
    });
    await messageCase("M8c Counter and title after leaving and re-entering mesg", async () => {
      try { await arrive(101); } finally { await write("문자 갱신 중", ""); }
      const before = Number(await read("문자 누락 수"));
      await scene("home");
      await settle(500);
      await scene("mesg");
      await waitValue("문자 도착 대기", 0, 60000);
      await page.waitForTimeout(500);
      const after = Number(await read("문자 누락 수"));
      const shown = await text();
      record("M8c Counter and title after leaving and re-entering mesg", true,
        `dropped before exit=${before} after re-entry=${after} title=${JSON.stringify(shown)} consistent=${shown === titleFor(after)}`, "info");
      await burst([click("mesg", "문자 제목")]);
      await waitValue("문자 누락 수", 0);
    });
  }

  // U1 (#23 review, UI stage): bubble slots after paging. Seed 60 synthetic rows in one
  // conversation, sample the four slots on every engine tick, page up and tap a bubble at once.
  if (only.includes("M") && has("문자 칸 1")) {
    await messageCase("U1 Bubble slots stay filled and follow paging within a few ticks", async () => {
      const N = 60;
      const tick = async (n) => { const t0 = await page.evaluate(() => createjs.Ticker.getTicks());
        await page.waitForFunction(([t0, n]) => createjs.Ticker.getTicks() >= t0 + n, [t0, n], { timeout: 5000 }); };
      const peer = (await rows("통신 연락처 ID"))[0];
      await page.evaluate(({ ids, N, peer }) => {
        const cols = ids.map((id) => Entry.variableContainer.getList(id).getArray());
        const make = [(i) => String(i + 1), () => peer, (i) => (i % 2 ? "self" : "peer"), (i) => `u${i + 1}`, () => "0", () => "1"];
        cols.forEach((arr, c) => arr.splice(0, arr.length, ...Array.from({ length: N }, (_, i) => ({ data: make[c](i) }))));
      }, { ids: messageColumns.map(variable), N, peer });
      await write("문자 다음 ID", N + 1);
      await burst([click("mesg", "문자 상대 1")]);
      await waitValue("문자 화면", "대화", 8000);
      await page.waitForTimeout(3000);
      const slotIds = [1, 2, 3, 4].map((k) => variable(`문자 칸 ${k}`));
      const sample = (n) => page.evaluate(({ slotIds, row, n }) => new Promise((resolve) => {
        const out = [];
        const v = (id) => Number(Entry.variableContainer.getVariable(id).getValue());
        const on = createjs.Ticker.on("tick", () => {
          out.push([v(row), ...slotIds.map(v)]);
          if (out.length >= n) { createjs.Ticker.off("tick", on); resolve(out); }
        });
      }), { slotIds, row: variable("문자 표시 행"), n });
      const settled = (r) => r[4] === r[0] && r[3] === r[0] - 1 && r[2] === r[0] - 2 && r[1] === r[0] - 3;
      const idle = await sample(90);
      const gaps = idle.filter((r) => !settled(r)).length;
      // Page up (▲ = 이전), then sample; then page up again and tap a bubble on the next tick.
      await burst([click("mesg", "문자 이전 버튼")]);
      const after = await sample(150);
      const firstSettled = after.findIndex((r) => r[0] !== idle.at(-1)[0] && settled(r));
      await page.waitForTimeout(1500);
      // Tap in the first tick the update lock is free again (a tap while it is held is ignored
      // by design): the bubble's text at that moment is what the person sees and taps.
      const bubbleIds = [1, 2, 3, 4].flatMap((k) => ["받은", "보낸"].map((side) => [k, side, object("mesg", `문자 ${side} 말풍선 ${k}`)]));
      const tapped = await page.evaluate(({ bubbleIds, prev, busy, diag, row }) => new Promise((resolve) => {
        const v = (id) => Entry.variableContainer.getVariable(id).getValue();
        const before = Number(v(row));
        let n = 0;
        const on = createjs.Ticker.on("tick", () => {
          if (n++ === 0) { Entry.engine.fireEventOnEntity("when_object_click", Entry.container.getObject(prev).entity); return; }
          if (n > 600) { createjs.Ticker.off("tick", on);
            resolve([undefined, null, `no tap: row ${before}->${v(row)} busy=${v(busy)} ${diag.map((id) => v(id)).join("/")}`]); return; }
          if (Number(v(row)) === before || v(busy) !== "") return;   // paging has moved the row and released the lock
          const hit = bubbleIds.find(([, , id]) => Entry.container.getObject(id).entity.getVisible());
          if (!hit) return;
          createjs.Ticker.off("tick", on);
          const e = Entry.container.getObject(hit[2]).entity;
          const text = e.getText().trim();
          const state = diag.map((id) => v(id));
          Entry.engine.fireEventOnEntity("when_object_click", e);
          resolve([hit[0], text, `${hit[1]} tick ${n} row ${before}->${v(row)} ${state.join("/")}`]);
        });
      }), { bubbleIds, prev: object("mesg", "문자 이전 버튼"), busy: variable("문자 갱신 중"), row: variable("문자 표시 행"),
            diag: ["문자 입력 열림", ...[1, 2, 3, 4].flatMap((k) => [`문자 받은 말풍선 ${k} 행`, `문자 보낸 말풍선 ${k} 행`])]
              .filter((name) => has(name)).map(variable) });
      const visibleK = tapped[0], shownText = tapped[1];
      await tick(3);
      const rowAtTap = Number(await read("문자 표시 행"));
      const slotsAtTap = await Promise.all([1, 2, 3, 4].map((k) => read(`문자 칸 ${k}`)));
      const picked = rowAtTap;
      const selected = String(await read("문자 선택 모드"));
      const bodyPicked = picked ? (await rows("문자 본문"))[picked - 1] : null;
      // Leave the conversation as found: cancel selection, back to the list.
      await write("문자 선택 모드", 0);
      await burst([click("mesg", "문자 닫기 버튼")]);
      await waitValue("문자 화면", "목록", 8000).catch(() => {});
      const ok = gaps === 0 && firstSettled >= 0 && firstSettled <= 6 && visibleK && selected === "1" && bodyPicked === String(shownText).trim();
      record("U1 Bubble slots stay filled and follow paging within a few ticks", ok,
        `unsettledTicksWhileIdle=${gaps}/90 ticksToFollowPaging=${firstSettled} rowAtTap=${rowAtTap} slotsAtTap=${slotsAtTap.join(",")} tappedSlot=${visibleK} selected=${selected} selectionMatchesShownText=${bodyPicked === String(shownText).trim()} atTap=${tapped[2] ?? "-"}`);
    });
  }

  // U2 (#23 review, Codex): at the 100-row cap an arrival deletes row 1 and shifts every row.
  // (a) a selected older message stays selected and is the one 삭제 removes; (b) a bubble tapped
  // in the first tick after an arrival selects the message whose text it showed.
  if (only.includes("M") && has("문자 받은 말풍선 1 행")) {
    await messageCase("U2 An arrival at the cap keeps the tapped and the selected message", async () => {
      const N = 100;
      const peer = (await rows("통신 연락처 ID"))[0];
      await page.evaluate(({ ids, N, peer }) => {
        const cols = ids.map((id) => Entry.variableContainer.getList(id).getArray());
        const make = [(i) => String(i + 1), () => peer, (i) => (i % 2 ? "self" : "peer"), (i) => `v${i + 1}`, () => "1", () => "1"];
        cols.forEach((arr, c) => arr.splice(0, arr.length, ...Array.from({ length: N }, (_, i) => ({ data: make[c](i) }))));
      }, { ids: messageColumns.map(variable), N, peer });
      await write("문자 다음 ID", N + 1);
      await burst([click("mesg", "문자 상대 1")]);
      await waitValue("문자 화면", "대화", 8000);
      await waitValue("문자 갱신 중", "");
      const bubbles = [1, 2, 3, 4].flatMap((k) => ["받은", "보낸"].map((side) => [k, side, object("mesg", `문자 ${side} 말풍선 ${k}`)]));
      const visible = () => page.evaluate((list) => list.filter(([, , id]) => Entry.container.getObject(id).entity.getVisible())
        .map(([k, side, id]) => [k, side, id, Entry.container.getObject(id).entity.getText().trim()]), bubbles);
      const arrive = async () => {
        const next = Number(await read("문자 다음 ID"));
        await burst([["signal", arrival]]);
        await waitNext(next + 1); await waitValue("문자 도착 대기", 0); await waitValue("문자 갱신 중", "");
      };
      // (a) select an older message, a message arrives, then 삭제.
      await burst([click("mesg", "문자 이전 버튼")]);
      await waitValue("문자 갱신 중", ""); await page.waitForTimeout(800);
      const [ka, sideA, , textA] = (await visible())[0];
      await burst([click("mesg", `문자 ${sideA} 말풍선 ${ka}`)]); await ticks(3);
      const selectedBefore = String(await read("문자 선택 모드"));
      await arrive();
      const rowAfter = Number(await read("문자 표시 행"));
      const bodies1 = await rows("문자 본문");
      const kept = String(await read("문자 선택 모드")) === "1" && bodies1[rowAfter - 1] === textA;
      await burst([click("mesg", "문자 삭제 버튼")]);
      await waitValue("문자 갱신 중", ""); await ticks(3);
      const bodies2 = await rows("문자 본문");
      const deletedSelected = !bodies2.includes(textA) && bodies2.length === N - 1 && bodies2.at(-1) === bodies1.at(-1);
      // (b) not selecting: tap a bubble in the first tick after the arrival is stored.
      await write("문자 선택 모드", 0);
      await burst([click("mesg", "문자 이전 버튼")]);
      await waitValue("문자 갱신 중", ""); await page.waitForTimeout(800);
      const [kb, sideB, idB] = (await visible())[0];
      const next = Number(await read("문자 다음 ID"));
      const tapText = await page.evaluate(({ idB, sig, nextId, busy, next }) => new Promise((resolve) => {
        const v = (id) => Entry.variableContainer.getVariable(id).getValue();
        const on = createjs.Ticker.on("tick", () => {
          if (Number(v(nextId)) < next + 1 || v(busy) !== "") return;
          createjs.Ticker.off("tick", on);
          const e = Entry.container.getObject(idB).entity;
          const text = e.getVisible() ? e.getText().trim() : null;
          Entry.engine.fireEventOnEntity("when_object_click", e);
          resolve(text);
        });
        Entry.engine.raiseMessage(sig);
      }), { idB, sig: arrival, nextId: variable("문자 다음 ID"), busy: variable("문자 갱신 중"), next });
      await ticks(3);
      const rowB = Number(await read("문자 표시 행"));
      const tapOk = tapText !== null && String(await read("문자 선택 모드")) === "1" && (await rows("문자 본문"))[rowB - 1] === tapText;
      await write("문자 선택 모드", 0);
      await burst([click("mesg", "문자 닫기 버튼")]);
      await waitValue("문자 화면", "목록", 8000).catch(() => {});
      record("U2 An arrival at the cap keeps the tapped and the selected message",
        selectedBefore === "1" && kept && deletedSelected && tapOk,
        `selected=${selectedBefore} keptAfterArrival=${kept} deleteRemovedSelected=${deletedSelected} tapAfterArrivalMatchesShown=${tapOk} (slot ${kb} ${sideB} text=${tapText} row=${rowB})`);
    });
  }

  const fs = async () => {
    const [p, k, c] = await Promise.all(["셸 FS 경로", "셸 FS 종류", "셸 FS 내용"].map(rows));
    return { p, k, c, aligned: p.length === k.length && p.length === c.length };
  };
  // ---------- VFS extras ----------
  // ---------- G: public room (500, Issue #5) ----------
  // The room list is an Entry real-time list. Its server is not reachable here, so the cases
  // replace the list's cloudVariable get/append/delete with an in-memory store: this checks the
  // project's blocks (consent, nickname, filters, cap, paging, cooldown), NOT Entry's server.
  if (only.includes("G") && has("광장 글")) {
    const roomId = variable("광장 글");
    const noStub = Boolean(process.env.EDGE_ROOM_NOSTUB);
    if (noStub) await page.evaluate(() => { window.__room = { rows: [], ops: [] }; });
    else await page.evaluate((roomId) => {
      const cv = Entry.variableContainer.getList(roomId).cloudVariable;
      const mine = (info) => info && info.id === roomId;
      const store = window.__room = { rows: [], ops: [] };
      const orig = { get: cv.get.bind(cv), append: cv.append && cv.append.bind(cv), del: cv.delete && cv.delete.bind(cv) };
      cv.get = (info) => (mine(info) ? { array: store.rows } : orig.get(info));
      cv.append = async (info, value) => {
        if (!mine(info)) return orig.append(info, value);
        store.ops.push("append"); store.rows.push({ data: value });
      };
      cv.delete = async (info, index) => {
        if (!mine(info)) return orig.del(info, index);
        store.ops.push("delete"); store.rows.splice(index, 1);
      };
    }, roomId);
    const room = () => page.evaluate(() => window.__room.rows.map((r) => String(r.data)));
    const ops = () => page.evaluate(() => window.__room.ops.length);
    const seed = (list) => page.evaluate((list) => { window.__room.rows.splice(0, window.__room.rows.length, ...list.map((data) => ({ data }))); }, list);
    const asked = () => page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden, null, { timeout: 8000 });
    const answer = async (text) => { await asked();
      await page.evaluate((text) => { Entry.stage.inputField.value(text); Entry.dispatchEvent("canvasInputComplete"); }, text); };
    const lines = () => page.evaluate((ids) => ids.map((id) => Entry.container.getObject(id).entity.getText().trim()),
      [1, 2, 3, 4, 5].map((k) => object("mesg", `광장 줄 ${k}`)));
    async function roomCase(name, body, kind = "normative") {
      await scene("mesg");
      await waitValue("문자 갱신 중", "");
      try { await body((ok, detail) => record(name, ok, detail, kind)); }
      catch (error) { record(name, false, `exception ${String(error).slice(0, 160)}`, kind); }
    }
    // Each case re-enters mesg (scene start closes the room); agreement lasts the run.
    const enter = async () => {
      await burst([click("mesg", "광장 행")]);
      await waitValue("문자 화면", "광장");
      await page.waitForTimeout(300);
    };
    const post = async (text) => {
      await waitValue("광장 입력 열림", "", 8000);
      await burst([click("mesg", "광장 입력창")]);
      await waitValue("광장 입력 열림", "1");
      await answer(text);
      await page.waitForTimeout(300);
    };

    if (noStub) {
      // G0 (info): no server and no stub, as a local player sees it. What does a post do?
      await roomCase("G0 Posting without a real-time server (no stub)", async (done) => {
        await burst([click("mesg", "광장 행")]); await waitValue("문자 화면", "광장 안내");
        await burst([click("mesg", "광장 동의 버튼")]); await waitValue("광장 입력 열림", "1");
        await answer("테스트닉"); await waitValue("광장 입력 열림", "");
        const errors0 = runtimeErrors.length;
        await burst([click("mesg", "광장 입력창")]); await waitValue("광장 입력 열림", "1");
        await answer("오프라인 글");
        await page.waitForTimeout(5000);
        const local = await page.evaluate((id) => { const l = Entry.variableContainer.getList(id);
          return [l.array_ ? l.array_.length : -1, l.getArray().length]; }, roomId);
        done(true, `asking=${await read("광장 입력 열림")} localRows=${local[0]} getArray=${local[1]} runtimeErrors=${runtimeErrors.length - errors0} engine=${await page.evaluate(() => Entry.engine.state)}`);
      }, "info");
    }
    if (!noStub) await roomCase("G1 The room asks for consent first and writes nothing before it", async (done) => {
      await burst([click("mesg", "광장 행")]);
      await waitValue("문자 화면", "광장 안내");
      await page.waitForTimeout(300);
      const visible = await page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), object("mesg", "광장 안내문"));
      await burst([click("mesg", "광장 취소 버튼")]);
      await waitValue("문자 화면", "목록");
      done(visible && (await ops()) === 0 && String(await read("광장 동의")) === "0",
        `warningShown=${visible} writes=${await ops()} agreed=${await read("광장 동의")}`);
    });

    if (!noStub) await roomCase("G2 Nickname: 2-10 characters, cancel keeps the room closed", async (done) => {
      const tries = [];
      for (const nick of ["a", "/취소", "열한글자닉네임입니다요", "테스트닉"]) {
        await burst([click("mesg", "광장 행")]);
        await waitValue("문자 화면", "광장 안내");
        await burst([click("mesg", "광장 동의 버튼")]);
        await waitValue("광장 입력 열림", "1");
        await answer(nick); await waitValue("광장 입력 열림", ""); await page.waitForTimeout(300);
        tries.push(`${String(await read("광장 동의"))}:${await read("문자 화면")}`);
        if (String(await read("광장 동의")) !== "1") { await burst([click("mesg", "광장 취소 버튼")]); await waitValue("문자 화면", "목록"); }
      }
      done(tries.join(",") === "0:광장 안내,0:광장 안내,0:광장 안내,1:광장" && String(await read("광장 닉네임")) === "테스트닉"
        && (await ops()) === 0, `agreed:screen per try=${tries.join(",")} writes=${await ops()}`);
    });

    if (!noStub) await roomCase("G3 A post stores one row 'HH:MM nickname: text', no account name", async (done) => {
      await enter();
      await post("안녕 광장");
      const rows = await room();
      const ok = rows.length === 1 && /^\d{1,2}:\d{2} 테스트닉: 안녕 광장$/.test(rows[0]);
      const accountBlocks = project.objects.filter((o) => o.scene === sceneId("mesg"))
        .reduce((n, o) => n + String(o.script).split('"get_nickname"').length - 1, 0);
      done(ok && accountBlocks === 0, `rows=${rows.length} shape=${ok} get_nickname blocks in mesg=${accountBlocks}`);
    });

    if (!noStub) await roomCase("G4 Refused: phone numbers, e-mail, links, over 40 characters; 0 and /취소 cancel", async (done) => {
      await enter();
      const results = [];
      for (const text of ["010 1234 5678", "a@b.c", "http 링크", "www 링크", "가".repeat(41), "0", "/취소"]) {
        const before = (await room()).length;
        await post(text);
        await waitValue("광장 입력 열림", "", 8000);
        results.push(`${(await room()).length - before}/${String(await read("광장 상태")).slice(0, 6) || "-"}`);
      }
      done(results.every((r) => r.startsWith("0/")) && results.slice(0, 4).every((r) => r.includes("연락처"))
        && results[4].includes("40자") && results.slice(5).every((r) => r === "0/-"), `added/status=${results.join(",")}`);
    });

    if (!noStub) await roomCase("G5 One post per 3 seconds", async (done) => {
      await enter();
      const before = (await room()).length;
      await post("첫 글");
      await burst([click("mesg", "광장 입력창")]);           // during the cooldown
      await page.waitForTimeout(500);
      const cooling = String(await read("광장 입력 열림"));
      const opened = await page.evaluate(() => Boolean(Entry.stage.inputField && !Entry.stage.inputField._isHidden));
      const during = (await room()).length - before;
      await waitValue("광장 입력 열림", "", 8000);
      done(during === 1 && cooling === "1" && !opened, `addedDuringCooldown=${during} lockedDuringCooldown=${cooling === "1"} inputOpened=${opened}`);
    });

    if (!noStub) await roomCase("G6 The list keeps the newest 50 rows", async (done) => {
      await enter();
      await seed(Array.from({ length: 50 }, (_, i) => `x${i + 1}`));
      await post("오십한번째");
      await waitValue("광장 입력 열림", "", 8000);
      const rows = await room();
      done(rows.length === 50 && rows[0] === "x2" && rows.at(-1).endsWith("테스트닉: 오십한번째"),
        `rows=${rows.length} first=${rows[0]} lastIsNew=${rows.at(-1).endsWith("오십한번째")}`);
    });

    if (!noStub) await roomCase("G7 Lines follow the newest row; paging shows full pages", async (done) => {
      await enter();
      await seed(Array.from({ length: 12 }, (_, i) => `r${i + 1}`));
      await page.waitForTimeout(500);
      const follow = (await lines()).join(",");
      await page.evaluate(() => window.__room.rows.push({ data: "r13" }));
      await page.waitForTimeout(500);
      const arrived = (await lines()).join(",");
      await burst([click("mesg", "광장 위 버튼")]); await page.waitForTimeout(500);
      const up1 = (await lines()).join(",");
      await burst([click("mesg", "광장 위 버튼")]); await page.waitForTimeout(500);
      const up2 = (await lines()).join(",");
      await burst([click("mesg", "광장 아래 버튼")]); await page.waitForTimeout(300);
      await burst([click("mesg", "광장 아래 버튼")]); await page.waitForTimeout(500);
      const back = (await lines()).join(",");
      done(follow === "r8,r9,r10,r11,r12" && arrived === "r9,r10,r11,r12,r13" && up1 === "r4,r5,r6,r7,r8"
        && up2 === "r1,r2,r3,r4,r5" && back === "r9,r10,r11,r12,r13",
        `follow=${follow} arrived=${arrived} up1=${up1} up2=${up2} back=${back}`);
    });

    if (!noStub) await roomCase("G8 Leaving: list preview, scene re-entry starts on the list, agreement lasts the run", async (done) => {
      await burst([click("mesg", "광장 닫기 버튼")]);
      await waitValue("문자 화면", "목록");
      await page.waitForTimeout(400);
      const preview = await page.evaluate((id) => Entry.container.getObject(id).entity.getText().trim(), object("mesg", "광장 미리보기"));
      await scene("lock"); await page.waitForTimeout(300); await scene("mesg");
      await waitValue("문자 화면", "목록");
      const reopened = [await read("광장 열림"), await read("광장 동의"), await read("광장 닉네임")].map(String).join("/");
      await burst([click("mesg", "광장 행")]);
      await waitValue("문자 화면", "광장");
      await burst([click("mesg", "광장 닫기 버튼")]);
      await waitValue("문자 화면", "목록");
      done(preview === "r13" && reopened === "0/1/테스트닉", `preview=${preview} open/agreed/nick after re-entry=${reopened}`);
    });
  }

  if (only.includes("V")) {
  async function command(line) {
    await page.evaluate(({ id, line, signal, done }) => {
      Entry.variableContainer.getVariable(done).setValue(0);
      Entry.variableContainer.getVariable(id).setValue(line);
      Entry.engine.raiseMessage(signal);
    }, { id: variable("셸 입력줄"), line, signal, done });
    await waitValue("Synthetic edge done", 1, 10000);
    await page.waitForTimeout(120);
  }
  await scene("shell");
  await waitValue("셸 활성화", 1);
  // Let the shell scene's own start threads finish (prompt printed and stable) first.
  await shellReady(15000);
  const probe = (process.env.EDGE_PROBE ?? "").split(";").filter(Boolean);
  for (const line of probe) {
    await command(line);
    console.log(`  probe ${line} -> cwd=${await read("셸 현재 경로")} tail=${JSON.stringify((await rows("셸 FS 경로")).slice(-2))} res=${JSON.stringify(String(await read("셸 결과")).slice(-40))}`);
  }
  for (const line of ["cd /tmp", "mkdir edge", "cd edge", "touch note", "write note abc"]) {
    await command(line);
    if (process.env.EDGE_DEBUG) console.log(`  ${line} -> cwd=${await read("셸 현재 경로")} tail=${JSON.stringify((await rows("셸 FS 경로")).slice(-3))} out=${JSON.stringify(String(await read("셸 결과") ?? "").slice(-60))}`);
  }
  {
    const base = await fs();
    await command("cd note");
    const afterFile = await read("셸 현재 경로");
    await command("cd note/");
    const afterSlash = await read("셸 현재 경로");
    await command("cd note/.");
    const afterDot = await read("셸 현재 경로");
    await command("cd note/..");
    const afterParent = await read("셸 현재 경로");
    record("V1 A file is never entered as a directory", [afterFile, afterSlash, afterDot, afterParent].every((p) => p === "/tmp/edge"),
      `cd note=${afterFile}; note/=${afterSlash}; note/.=${afterDot}; note/..=${afterParent}`);
    await command("cd /tmp/edge");
    await command("touch note/child");
    await command("mkdir note/sub");
    const after = await fs();
    record("V2 No child is created under a file", after.aligned && after.p.length === base.p.length &&
      !after.p.some((p) => p.startsWith("/tmp/edge/note/")), `entries ${base.p.length}->${after.p.length} aligned=${after.aligned}`, "invariant");
  }
  {
    const base = await fs();
    await command("mkdir edge2");
    await command("mkdir edge2");
    await command("mkdir ./edge2/");
    const after = await fs();
    const count = after.p.filter((p) => p === "/tmp/edge/edge2").length;
    record("V3 Repeated mkdir does not duplicate entries", count === 1 && after.aligned,
      `entries ${base.p.length}->${after.p.length}; edge2 rows=${count}`, "invariant");
  }
  {
    await command("touch a b");
    const spaced = await fs();
    const names = spaced.p.filter((p) => p.startsWith("/tmp/edge/a"));
    record("V4 Name with a space", spaced.aligned,
      `created ${JSON.stringify(names.map((p) => p.slice("/tmp/edge/".length)))} aligned=${spaced.aligned}`, "info");
  }
  {
    const base = await fs();
    for (const line of ["rm missing", "cat missing", "write missing/x y", "append /tmp/edge/missing/x y",
      "rm .", "rm ..", "cd ''", "cd ////", "touch .", "mkdir .."]) await command(line);
    const after = await fs();
    const cwd = await read("셸 현재 경로");
    record("V5 Invalid operands leave the tree unchanged", after.aligned &&
      JSON.stringify(after.p) === JSON.stringify(base.p), `entries ${base.p.length}->${after.p.length} cwd=${cwd}`, "invariant");
  }
  {
    await command("cd /tmp/edge");
    const before = await fs();
    const index = before.p.indexOf("/tmp/edge/note");
    await command("append ./note def");
    await command("write /tmp/edge/./note xyz");
    await command("append ../edge/note !");
    const after = await fs();
    record("V6 write/append through ./, absolute and ../ keep the row in place",
      after.p.indexOf("/tmp/edge/note") === index && after.c[index] === "xyz!" && after.aligned,
      `row ${index}->${after.p.indexOf("/tmp/edge/note")} contentOk=${after.c[index] === "xyz!"}`);
  }

  }
  // ---------- Boot ----------
  if (only.includes("B")) {
    const listIds = project.variables.filter((v) => v.variableType === "list").map((v) => v.id);
    const total = () => page.evaluate((ids) =>
      ids.reduce((sum, id) => sum + (Entry.variableContainer.getList(id)?.getArray().length ?? 0), 0), listIds);
    // Dirty the follow-up scalars so B2 proves that boot resets them.
    for (const name of ["문자 누락 수", "전화 음악 자체 조작"]) if (has(name)) await write(name, 3);
    const counts = [];
    const destinations = [];
    for (let trial = 0; trial < 3; trial++) {
      await page.evaluate((id) => {
        Entry.scene.selectScene(Entry.scene.getSceneById(id));
        Entry.engine.fireEvent("start");
      }, sceneId("boot"));
      await page.waitForFunction((boot) => Entry.scene.selectedScene.id !== boot, sceneId("boot"), { timeout: 60000 });
      destinations.push(await page.evaluate(() => Entry.scene.selectedScene.name));
      await settle(1500);
      counts.push(await total());
    }
    const comm = await lengths([...phoneColumns, ...messageColumns]);
    record("B1 Completed boots do not grow any list", counts.every((c) => c === counts[0]),
      `total list rows per completed boot=${counts.join(",")} reached=${destinations.join(",")}`, "invariant");
    const extra = [];
    for (const name of ["문자 누락 수", "전화 음악 자체 조작"]) if (has(name)) extra.push(`${name}=${await read(name)}`);
    record("B2 Fresh boot resets communication histories",
      comm.slice(0, 4).every((n) => n === 0) && comm.slice(4).every((n) => n === 1) && extra.every((e) => e.endsWith("=0")),
      `phone=${comm.slice(0, 4).join("/")} messages=${comm.slice(4).join("/")}${extra.length ? " " + extra.join(" ") : ""}`);
  }

  // ---------- Music app and scene sweep (regression) ----------
  if (only.includes("A")) {
    try {
      await scene("music");
      await settle(800);
      await burst([["signal", play]]);
      await waitValue("음악 상태", "playing");
      await burst([click("music", "startStop")]);
      await waitValue("음악 상태", "paused");
      await burst([click("music", "startStop")]);
      await waitValue("음악 상태", "playing");
      await burst([click("music", "nextButton")]);
      await settle(600);
      const afterNext = await read("음악 상태");
      await burst([click("music", "prevButton")]);
      await settle(600);
      record("A1 Music app play/pause toggle and next/prev", afterNext === "playing" && (await read("음악 상태")) === "playing",
        `toggle paused->playing ok; state after next=${afterNext}, after prev=${await read("음악 상태")}`);
    } catch (error) { record("A1 Music app play/pause toggle and next/prev", false, `exception ${String(error).slice(0, 160)}`); }
    const sweep = [];
    for (const { name } of project.scenes) {
      const before = runtimeErrors.length;
      await scene(name);
      await settle(1200);
      sweep.push(`${name}:${runtimeErrors.length - before}`);
    }
    record("S1 Every scene starts without Entry runtime errors",
      sweep.every((item) => item.endsWith(":0")), sweep.join(" "), "invariant");
  }

  // ---------- Shell keyboard (real Playwright key events; runs last) ----------
  async function engineStopped(label) {
    const engine = await page.evaluate(() => Entry.engine.state);
    if (engine === "run") return false;
    if (runtimeErrors.length === 0) {
      // Stopped by the project itself (e.g. a scene in the S1 sweep ends the project): restart.
      await page.evaluate(() => Entry.engine.toggleRun());
      await page.waitForFunction(() => Entry.engine.state === "run", null, { timeout: 10000 });
      await settle(2000);
      return false;
    }
    record(label, false, `not run: Entry engine is "${engine}" after an earlier runtime error`);
    return true;
  }
  // A runtime error stops the whole Entry engine, so these cases run after every other group.
  // While the engine is stopped no later case can pass; each records that instead.
  if (only.includes("K") && !(await engineStopped("K0 Shell start timeline"))) {
    // Timeline of the shell scene start: when does the banner/prompt printing finish?
    await scene("home");
    await settle(500);
    await scene("shell");
    const t0 = Date.now();
    const samples = [];
    let last = null, stableSince = Date.now();
    while (Date.now() - t0 < 6000) {
      const [active, screen, i] = await page.evaluate((ids) => ids.map((id) =>
        Entry.variableContainer.getVariable(id).getValue()), ["셸 활성화", "셸 화면 문자열", "셸 출력 i"].map(variable));
      const key = `${active}|${String(screen).length}|${i}`;
      if (key !== last) { samples.push(`${Date.now() - t0}ms a=${active} len=${String(screen).length} i=${i} tail=${JSON.stringify(String(screen).slice(-16))}`); last = key; stableSince = Date.now(); }
      else if (Date.now() - stableSince > 600) break;
      await page.waitForTimeout(25);
    }
    const activeAt = samples.find((x) => / a=1 /.test(x))?.split("ms")[0];
    record("K0 Shell start timeline", true,
      `셸 활성화=1 at ${activeAt} ms; screen last changed at ${samples.at(-1).split("ms")[0]} ms (banner and prompt print one character per frame)`, "info");
  }
  if (only.includes("K")) {
    // Real keyboard events (Playwright -> page DOM), not injected Entry events. Not a physical device.
    for (const early of (process.env.EDGE_K_LATE_ONLY ? [false] : [true, false])) {
      const label = early ? "K1 Enter typed while the shell banner is printing" : "K2 Command typed after the prompt";
      if (await engineStopped(label)) continue;
      try {
        await scene("home");
        await settle(500);
        await scene("shell");
        // 셸 활성화 can still be 1 from the previous visit until the scene start thread resets
        // it; typing then is dropped by the handler guard by design. Wait for this visit's 0 -> 1.
        await waitValue("셸 활성화", 0, 2000).catch(() => {});
        await waitValue("셸 활성화", 1);
        if (!early) await shellReady();
        const name = early ? "kearly" : "klate";
        const errors0 = runtimeErrors.length;
        const before = await rows("셸 FS 경로");
        await page.locator("#workspace canvas").first().focus().catch(() => {});
        await page.keyboard.type(`mkdir ${name}`, { delay: 15 });
        await page.keyboard.press("Enter");
        // The keyboard handler clears 셸 입력줄 after running the command; then wait for the prompt.
        let ready = true;
        await waitValue("셸 입력줄", "", 10000).catch(() => { ready = false; });
        if (ready) await shellReady(10000).catch(() => { ready = false; });
        await settle(300);
        const after = await rows("셸 FS 경로");
        const cwd = await read("셸 현재 경로");
        const extra = after.length - before.length;
        const made = after.filter((p) => p.endsWith(`/${name}`));
        const errors = runtimeErrors.length - errors0;
        const aligned3 = (await fs()).aligned;
        const engine = await page.evaluate(() => Entry.engine.state);
        const ok = early
          ? errors === 0 && ready && aligned3 && (extra === 0 || (extra === 1 && made.length === 1))
          : errors === 0 && ready && aligned3 && extra === 1 && made.length === 1;
        record(label, ok && engine === "run", `engine=${engine} runtimeErrors=${errors} promptBack=${ready} rows +${extra} created=${JSON.stringify(made)} cwd=${cwd} aligned=${aligned3}`);
      } catch (error) { record(label, false, `exception ${String(error).slice(0, 160)}`); }
    }
  }

  if (only.includes("K")) {
    // K3: a second command typed and entered while the previous command's output is printing.
    const label = "K3 Enter while a previous command's output is printing";
    if (!(await engineStopped(label))) try {
      await scene("home");
      await settle(500);
      await scene("shell");
      await waitValue("셸 활성화", 1);
      await shellReady(15000);
      const errors0 = runtimeErrors.length;
      await page.keyboard.type("help", { delay: 15 });
      await page.keyboard.press("Enter");
      await page.waitForTimeout(150);
      await page.keyboard.type("mkdir kthird", { delay: 15 });
      await page.keyboard.press("Enter");
      await page.waitForTimeout(6000);
      let ready = true;
      await shellReady(20000).catch(() => { ready = false; });
      const engine = await page.evaluate(() => Entry.engine.state);
      const errors = runtimeErrors.length - errors0;
      record(label, errors === 0 && ready && engine === "run" && (await fs()).aligned,
        `engine=${engine} runtimeErrors=${errors} promptBack=${ready} created=${(await rows("셸 FS 경로")).some((p) => p.endsWith("/kthird"))}`);
    } catch (error) { record(label, false, `exception ${String(error).slice(0, 160)}`); }
  }

  if (only.includes("K")) {
    // K4 (#42 root cause): keys that reach Entry before the same engine tick. Each key thread
    // used to overwrite the shared 키보드 입력 before any handler read it ("abcdefgh" ->
    // "adddhhhh"). Deterministic with no delay. Normative once the key queue (430) is built in.
    const label = "K4 Keys typed with no delay arrive complete and in order";
    const queued = project.variables.some((v) => v.name === "셸 키 대기열");
    if (!(await engineStopped(label))) try {
      await scene("home");
      await settle(500);
      await scene("shell");
      await waitValue("셸 활성화", 0, 2000).catch(() => {});
      await waitValue("셸 활성화", 1);
      await shellReady(15000);
      const text = "abcdefghij0123";
      await page.keyboard.type(text, { delay: 0 });
      await page.waitForTimeout(2500);
      const line = String(await read("셸 입력줄"));
      await page.keyboard.press("Enter");
      await shellReady(15000).catch(() => {});
      record(label, line === text, `typed ${text.length} keys, line ${line === text ? "matches" : "differs"} (length ${line.length})`,
        queued ? "normative" : "info");
    } catch (error) { record(label, false, `exception ${String(error).slice(0, 160)}`, queued ? "normative" : "info"); }
  }

  if (only.includes("K")) {
    // K5/K6 (#43 lock): count double acquires (lock set to 1 while already 1) and peak waiters.
    const lockId = project.variables.find((v) => v.name === "셸 출력 잠금")?.id;
    if (lockId) {
      await page.evaluate((id) => {
        const lock = Entry.variableContainer.getVariable(id);
        if (!lock.__probe) {
          const set = lock.setValue.bind(lock);
          window.__lockProbe = { acquires: 0, double: 0 };
          lock.setValue = (value) => {
            if (String(value) === "1") {
              window.__lockProbe.acquires += 1;
              if (String(lock.getValue()) === "1") window.__lockProbe.double += 1;
            }
            return set(value);
          };
          lock.__probe = true;
        }
      }, lockId);
      const probe = () => page.evaluate(() => ({ ...window.__lockProbe }));
      const reset = () => page.evaluate(() => { window.__lockProbe.acquires = 0; window.__lockProbe.double = 0; });

      const label5 = "K5 Three or more printers at once share the lock without a double acquire";
      if (!(await engineStopped(label5))) try {
        await scene("home");
        await settle(500);
        await scene("shell");
        await waitValue("셸 활성화", 0, 2000).catch(() => {});
        await waitValue("셸 활성화", 1);
        await reset();
        const errors0 = runtimeErrors.length;
        // Banner printing (caller 1) + no-delay keys (echo callers) + Enter (newline, command, prompt).
        await page.keyboard.type("mkdir kfive", { delay: 0 });
        await page.keyboard.press("Enter");
        let ready = true;
        await shellReady(20000).catch(() => { ready = false; });
        const stats = await probe();
        const lock = await read("셸 출력 잠금");
        const errors = runtimeErrors.length - errors0;
        const engine = await page.evaluate(() => Entry.engine.state);
        record(label5, errors === 0 && engine === "run" && ready && stats.double === 0 && String(lock) === "0",
          `engine=${engine} runtimeErrors=${errors} promptBack=${ready} acquires=${stats.acquires} doubleAcquires=${stats.double} lockAfter=${lock} created=${(await rows("셸 FS 경로")).some((p) => p.endsWith("/kfive"))}`, "invariant");
      } catch (error) { record(label5, false, `exception ${String(error).slice(0, 160)}`, "invariant"); }

      const label6 = "K6 Leaving the shell while printing, five times, leaves no stuck lock";
      if (!(await engineStopped(label6))) try {
        const errors0 = runtimeErrors.length;
        const left = [];
        await reset();
        for (let i = 0; i < 5; i += 1) {
          await scene("shell");
          await waitValue("셸 활성화", 0, 2000).catch(() => {});
          await waitValue("셸 활성화", 1);
          await page.keyboard.type("help", { delay: 0 });
          await page.keyboard.press("Enter");
          await page.waitForTimeout(150 + 90 * i);          // leave at a different point each time
          left.push(String(await read("셸 출력 잠금")));
          await scene("home");
          await settle(200);
        }
        await scene("shell");
        await waitValue("셸 활성화", 0, 2000).catch(() => {});
        await waitValue("셸 활성화", 1);
        let ready = true;
        await shellReady(15000).catch(() => { ready = false; });
        await page.keyboard.type("mkdir ksix", { delay: 15 });
        await page.keyboard.press("Enter");
        await shellReady(15000).catch(() => { ready = false; });
        const stats = await probe();
        const errors = runtimeErrors.length - errors0;
        const engine = await page.evaluate(() => Entry.engine.state);
        const created = (await rows("셸 FS 경로")).some((p) => p.endsWith("/ksix"));
        record(label6, errors === 0 && engine === "run" && ready && stats.double === 0 && created,
          `engine=${engine} runtimeErrors=${errors} promptBack=${ready} lockWhenLeaving=${left.join("")} doubleAcquires=${stats.double} commandAfter=${created}`, "invariant");
      } catch (error) { record(label6, false, `exception ${String(error).slice(0, 160)}`, "invariant"); }

      // K7 (#43 third caller): the mobile input handlers (shell › screen / bg1 click, gated by
      // device type) print through the same lock. Entry reads the device from the UA parser via
      // Entry.Utils.getDeviceType; the harness swaps that function for "mobile" and restores it.
      const label7 = "K7 Mobile input while printing: one box, empty answer reshown, keyboard and mobile commands both run";
      const commandLock = project.variables.some((v) => v.name === "셸 명령 잠금");
      const kind7 = commandLock ? "normative" : "info";     // normative once 440 (#44) is built in
      if (!(await engineStopped(label7))) {
        await page.evaluate(() => { window.__device = Entry.Utils.getDeviceType; Entry.Utils.getDeviceType = () => "mobile"; });
        const askOpen = () => page.evaluate(() => Boolean(Entry.stage.inputField && !Entry.stage.inputField._isHidden));
        const answer = (text) => page.evaluate((text) => { Entry.stage.inputField.value(text); Entry.dispatchEvent("canvasInputComplete"); }, text);
        const visit = async () => {
          await scene("home");
          await settle(300);
          await scene("shell");
          await waitValue("셸 활성화", 0, 2000).catch(() => {});
          await waitValue("셸 활성화", 1);
        };
        try {
          const errors0 = runtimeErrors.length;
          await reset();
          // (a) Double tap on screen and bg1 in one tick while the banner prints: one input box only.
          await visit();
          await burst([["when_object_click", object("shell", "screen")], ["when_object_click", object("shell", "bg1")]]);
          await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden, null, { timeout: 5000 });
          const gate = String(await read("셸 모바일 입력 열림"));
          await answer("mkdir kseven");
          await ticks(2);
          const reopened = await askOpen();
          let readyA = true;
          await shellReady(20000).catch(() => { readyA = false; });
          const createdA = (await rows("셸 FS 경로")).some((x) => x.endsWith("/kseven"));
          // (b) Empty answer: Entry hides the box but sets complete only for a value, so
          // ask_and_wait shows the box again. Nothing runs and the gate stays taken until a value.
          await burst([["when_object_click", object("shell", "screen")]]);
          await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden, null, { timeout: 5000 });
          const rowsB = (await rows("셸 FS 경로")).length;
          await answer("");
          await ticks(3);
          const reshown = await askOpen();
          const gateB = String(await read("셸 모바일 입력 열림"));
          await answer("pwd");
          let readyB = true;
          await shellReady(10000).catch(() => { readyB = false; });
          const gateAfter = String(await read("셸 모바일 입력 열림"));
          const cancelOk = reshown && gateB === "1" && readyB && gateAfter === "" && (await rows("셸 FS 경로")).length === rowsB;
          // (c) Keyboard command printing (help) while a mobile command arrives: both complete.
          await page.locator("#workspace canvas").first().focus().catch(() => {});
          await page.keyboard.type("help", { delay: 0 });   // tablet with a keyboard: keyb still runs
          // Tap and answer in the same JavaScript task as soon as the keyboard command has been
          // parsed (셸 명령 = help) while its output still holds the print lock: deterministic overlap.
          const ids = { command: variable("셸 명령"), lock: variable("셸 출력 잠금"), screen: object("shell", "screen") };
          await page.keyboard.press("Enter");
          const helpPrinting = await page.evaluate((ids) => new Promise((resolve) => {
            const get = (id) => String(Entry.variableContainer.getVariable(id).getValue());
            const started = Date.now();
            const poll = () => {
              if (get(ids.command) === "help" && get(ids.lock) === "1") {
                Entry.engine.fireEventOnEntity("when_object_click", Entry.container.getObject(ids.screen).entity);
                resolve(true);
              } else if (Date.now() - started > 5000) resolve(false);
              else setTimeout(poll, 1);
            };
            poll();
          }), ids);
          await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden, null, { timeout: 5000 });
          await answer("mkdir keight");
          const stillPrinting = String(await read("셸 출력 잠금")) === "1";
          let readyC = true;
          await page.waitForTimeout(3000);
          await shellReady(25000).catch(() => { readyC = false; });
          const createdC = (await rows("셸 FS 경로")).some((x) => x.endsWith("/keight"));
          const stats = await probe();
          const lock = String(await read("셸 출력 잠금"));
          const line = String(await read("셸 입력줄"));
          const commandFree = commandLock ? String(await read("셸 명령 잠금")) === "0" : true;
          const errors = runtimeErrors.length - errors0;
          const engine = await page.evaluate(() => Entry.engine.state);
          record(label7, errors === 0 && engine === "run" && gate === "1" && !reopened && readyA && createdA && cancelOk
            && readyC && createdC && stats.double === 0 && lock === "0" && commandFree,
            `engine=${engine} runtimeErrors=${errors} oneBox=${gate === "1" && !reopened} mobileDuringBanner=${readyA && createdA} emptyAnswerReshown=${cancelOk} keyboardPlusMobile=${readyC && createdC} (help printing at tap=${helpPrinting}, at answer=${stillPrinting}) lineAfter=${JSON.stringify(line)} acquires=${stats.acquires} doubleAcquires=${stats.double} lockAfter=${lock} commandLockFree=${commandFree}`, kind7);
        } catch (error) { record(label7, false, `exception ${String(error).slice(0, 160)}`, kind7); }
        finally { await page.evaluate(() => { Entry.Utils.getDeviceType = window.__device; }); }
      }

      // K8–K11 (#44 review): 420 print lock, 430 key queue and 440 command lock together.
      // Lock order is always command lock → print lock (nothing that holds the print lock waits
      // for the command lock), so a cycle should be impossible; these cases check liveness,
      // order and recovery at runtime. Normative only with 440 built in.
      const cmdId = project.variables.find((v) => v.name === "셸 명령 잠금")?.id;
      if (cmdId) {
        await page.evaluate((id) => {
          const lock = Entry.variableContainer.getVariable(id);
          if (!lock.__probe) {
            const set = lock.setValue.bind(lock);
            window.__cmdProbe = { acquires: 0, double: 0 };
            lock.setValue = (value) => {
              if (String(value) === "1") {
                window.__cmdProbe.acquires += 1;
                if (String(lock.getValue()) === "1") window.__cmdProbe.double += 1;
              }
              return set(value);
            };
            lock.__probe = true;
          }
        }, cmdId);
        const cmdProbe = () => page.evaluate(() => ({ ...window.__cmdProbe }));
        const resetAll = () => page.evaluate(() => {
          window.__cmdProbe.acquires = 0; window.__cmdProbe.double = 0;
          window.__lockProbe.acquires = 0; window.__lockProbe.double = 0;
        });
        const askOpen = () => page.evaluate(() => Boolean(Entry.stage.inputField && !Entry.stage.inputField._isHidden));
        const waitBox = () => page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden, null, { timeout: 8000 });
        const answer = (text) => page.evaluate((text) => { Entry.stage.inputField.value(text); Entry.dispatchEvent("canvasInputComplete"); }, text);
        const tap = () => burst([["when_object_click", object("shell", "screen")]]);
        // Native key events straight into Entry (letters, digits, space, Enter), in one JS task.
        const keysJs = (text) => { for (const ch of text) {
          const code = ch === "\n" ? 13 : ch === " " ? 32 : ch.toUpperCase().charCodeAt(0);
          Entry.container.mapEntityIncludeCloneOnScene(Entry.engine.raiseKeyEvent, ["keyPress", code]); } };
        const keys = (text) => page.evaluate(`(${keysJs.toString()})(${JSON.stringify(text)})`);
        const history = async (n) => (await rows("셸 명령 기록")).slice(-n);
        const dirs = async () => (await rows("셸 FS 경로"));
        const has = (list, name) => list.some((x) => x.endsWith(`/${name}`));
        const state = async () => ({ cmd: String(await read("셸 명령 잠금")), out: String(await read("셸 출력 잠금")),
          gate: String(await read("셸 모바일 입력 열림")), queue: (await rows("셸 키 대기열")).length,
          dropped: String(await read("셸 키 누락 수")), line: String(await read("셸 입력줄")) });
        const free = (st) => st.cmd === "0" && st.out === "0" && st.gate === "" && st.queue === 0 && st.dropped === "0" && st.line === "";
        const visitShell = async () => {
          await scene("home"); await settle(300); await scene("shell");
          await waitValue("셸 활성화", 0, 2000).catch(() => {}); await waitValue("셸 활성화", 1);
        };
        const idle = async (ms = 25000) => {
          // Prompt back and every lock free; a deadlock shows up as a timeout here.
          const end = Date.now() + ms;
          let ready = false;
          while (Date.now() < end) {
            await shellReady(Math.max(1000, end - Date.now())).catch(() => {});
            const st = await state();
            if (st.cmd === "0" && st.out === "0" && st.queue === 0) { ready = true; break; }
            await page.waitForTimeout(100);
          }
          return ready;
        };
        await page.evaluate(() => { window.__device = Entry.Utils.getDeviceType; Entry.Utils.getDeviceType = () => "mobile"; });
        try {
          const label8 = "K8 Keys typed while a mobile command runs wait in the queue and run after it, in order";
          if (!(await engineStopped(label8))) try {
            const errors0 = runtimeErrors.length;
            await visitShell(); await idle(); await resetAll();
            await tap(); await waitBox(); await answer("help");
            await page.waitForFunction((id) => String(Entry.variableContainer.getVariable(id).getValue()) === "1", cmdId, { timeout: 5000 });
            await keys("mkdir keightk\n");
            await ticks(3);
            const heldWhileTyping = String(await read("셸 명령 잠금")) === "1" && (await rows("셸 키 대기열")).length > 0;
            const live = await idle();
            const hist = await history(2), st = await state(), cp = await cmdProbe(), op = await probe();
            const ok = live && heldWhileTyping && hist[0] === "help" && hist[1] === "mkdir keightk" && has(await dirs(), "keightk")
              && free(st) && cp.double === 0 && op.double === 0 && runtimeErrors.length === errors0;
            record(label8, ok, `live=${live} queuedWhileHeld=${heldWhileTyping} history=${JSON.stringify(hist)} state=${JSON.stringify(st)} cmdDouble=${cp.double} printDouble=${op.double}`);
          } catch (error) { record(label8, false, `exception ${String(error).slice(0, 160)}`); }

          const label9 = "K9 Leaving the shell while a mobile command holds the command lock, three times, then both inputs work";
          if (!(await engineStopped(label9))) try {
            const errors0 = runtimeErrors.length;
            const atExit = [], afterEntry = [];
            for (let i = 0; i < 3; i += 1) {
              await visitShell(); await idle(); await resetAll();
              await tap(); await waitBox(); await answer("help");
              await page.waitForTimeout(60 + 200 * i);           // leave at a different point each time
              atExit.push(`${await read("셸 명령 잠금")}${await read("셸 출력 잠금")}`);
              await scene("home"); await settle(300);
              await scene("shell");
              await waitValue("셸 활성화", 0, 2000).catch(() => {});
              await waitValue("셸 활성화", 1);
              const st = await state();
              afterEntry.push(`${st.cmd}${st.gate === "" ? "g" : "G"}${st.queue}`);
            }
            const live1 = await idle();
            await keys("mkdir kninek\n");
            const live2 = await idle();
            await tap(); await waitBox(); await answer("mkdir kninem");
            const live3 = await idle();
            const d = await dirs(), st = await state(), cp = await cmdProbe(), op = await probe();
            const ok = live1 && live2 && live3 && has(d, "kninek") && has(d, "kninem") && free(st)
              && afterEntry.every((x) => x.startsWith("0g0")) && cp.double === 0 && op.double === 0 && runtimeErrors.length === errors0;
            record(label9, ok, `locksAtExit(cmd,print)=${atExit.join(",")} afterReentry(cmd,gate,queue)=${afterEntry.join(",")} keyboardAfter=${has(d, "kninek")} mobileAfter=${has(d, "kninem")} state=${JSON.stringify(st)} cmdDouble=${cp.double}`);
          } catch (error) { record(label9, false, `exception ${String(error).slice(0, 160)}`); }

          const label10 = "K10 Consecutive mobile inputs: one box at a time, every command runs in order";
          if (!(await engineStopped(label10))) try {
            const errors0 = runtimeErrors.length;
            await visitShell(); await idle(); await resetAll();
            const extraBox = [];
            for (let i = 1; i <= 4; i += 1) {
              await page.waitForFunction((id) => String(Entry.variableContainer.getVariable(id).getValue()) === "", variable("셸 모바일 입력 열림"), { timeout: 25000 });
              await tap(); await waitBox(); await answer(`mkdir ktenm${i}`);
              await ticks(2);
              await tap(); await tap();                          // taps while the command runs
              await ticks(3);
              extraBox.push(await askOpen());
            }
            const live = await idle();
            const hist = await history(4), st = await state(), cp = await cmdProbe(), op = await probe();
            const want = [1, 2, 3, 4].map((i) => `mkdir ktenm${i}`);
            const ok = live && JSON.stringify(hist) === JSON.stringify(want) && extraBox.every((x) => !x)
              && free(st) && cp.double === 0 && op.double === 0 && runtimeErrors.length === errors0;
            record(label10, ok, `live=${live} history=${JSON.stringify(hist)} boxOpenedByTapsDuringCommand=${extraBox.filter(Boolean).length} state=${JSON.stringify(st)} cmdDouble=${cp.double}`);
          } catch (error) { record(label10, false, `exception ${String(error).slice(0, 160)}`); }

          // A keyboard line typed before the tap is replaced by the mobile answer (known limitation,
          // reported as partialKept); the mobile command and keys typed after Enter must still run.
          const label11 = "K11 Keyboard Enter and mobile submit in the same tick, five offsets: no deadlock, mobile and later keyboard commands run";
          if (!(await engineStopped(label11))) try {
            const errors0 = runtimeErrors.length;
            await visitShell(); await idle(); await resetAll();
            const runs = [];
            for (let i = 0; i < 5; i += 1) {
              await idle();
              await keys(`mkdir kelk${i}`);                     // partial keyboard line, not yet entered
              await ticks(4);
              await tap(); await waitBox();
              // Same JavaScript task: mobile answer completes and Enter (+ more keys) arrive together.
              await page.evaluate(`(() => { Entry.stage.inputField.value("mkdir kelm${i}"); Entry.dispatchEvent("canvasInputComplete");
                (${keysJs.toString()})(${JSON.stringify(i % 2 ? "\n" : "\nmkdir kelx" + i + "\n")}); })()`);
              const live = await idle();
              const d = await dirs();
              runs.push({ live, m: has(d, `kelm${i}`), x: i % 2 ? null : has(d, `kelx${i}`), partial: has(d, `kelk${i}`) });
            }
            const st = await state(), cp = await cmdProbe(), op = await probe();
            const ok = runs.every((r) => r.live && r.m && r.x !== false) && free(st) && cp.double === 0 && op.double === 0
              && runtimeErrors.length === errors0;
            record(label11, ok, `partialKept=${runs.filter((r) => r.partial).length}/5 runs=${JSON.stringify(runs)} state=${JSON.stringify(st)} cmdAcquires=${cp.acquires} cmdDouble=${cp.double} printDouble=${op.double}`);
          } catch (error) { record(label11, false, `exception ${String(error).slice(0, 160)}`); }
        } finally { await page.evaluate(() => { Entry.Utils.getDeviceType = window.__device; }); }
      }
    }
  }


  record("R1 No Entry runtime errors", runtimeErrors.length === 0,
    `${runtimeErrors.length} event(s)${runtimeErrors.length ? ": " + runtimeErrors.slice(0, 3).join(" | ") : ""}`, "invariant");
} finally {
  await browser.close();
  await server.close();
}
const failed = results.filter((r) => r.ok === false);
const count = (kind, ok) => results.filter((r) => r.kind === kind && (ok === undefined || r.ok === ok)).length;
console.log(`normative ${count("normative", true)}/${count("normative")}, invariant ${count("invariant", true)}/${count("invariant")}, info ${count("info")}; ${failed.length} failed`);
if (failed.length) process.exitCode = 1;
