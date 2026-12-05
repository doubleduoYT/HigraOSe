// Run native HGAI blocks in the pinned local EntryJS player; no official .ent import.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const [upstream, playwright, chromiumPath, root] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-hgai.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
const local = (dir, file) => import(pathToFileURL(path.resolve(dir, file)));
const { serveProject } = await local(upstream, "packages/player/index.ts");
const { chromium } = await local(".", playwright);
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

const server = await serveProject({ project, assets, assetDirs: [], name: "hgai-runtime",
  cwd: upstream, port: 0, reload: false });
const browser = await chromium.launch({ executablePath: chromiumPath });
try {
  const page = await browser.newPage();
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Performance.enable");
  const heapBytes = async () => (await cdp.send("Performance.getMetrics")).metrics
    .find(({ name }) => name === "JSHeapUsedSize")?.value ?? null;
  let runtimeErrors = 0;
  page.on("pageerror", () => runtimeErrors++);
  page.on("console", (event) => {
    if (event.text().includes("Runtime Error: HGAI")) runtimeErrors++;
  });
  const origin = new URL(server.url).origin;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === "GET" &&
        !url.pathname.startsWith("/api/")) return route.continue();
    if (route.request().method() === "GET" && vendor.has(url.href)) {
      return route.fulfill(vendor.get(url.href));
    }
    return route.abort();
  });
  const variable = (name) => project.variables.find((item) => item.name === name).id;
  const dialog = variable("HGAI 대화");
  const mode = variable("V7_MODE");
  const found = variable("찾음");
  const midpoint = 2399;
  const originalKeys = (chunk) => [`원본 질문 ${chunk}`, `원본 답변 ${chunk}`].map(variable);
  const normalizedKeys = ["정규화 키 1", "정규화 인덱스 1"].map(variable);
  const lists = project.variables.filter((item) => item.variableType === "list" && item.id !== dialog)
    .map((item) => item.id);
  const scene = async (name) => page.evaluate((id) => {
    Entry.scene.selectScene(Entry.scene.getSceneById(id));
    Entry.engine.fireEvent("when_scene_start");
  }, project.scenes.find((item) => item.name === name).id);
  const timeout = Number(process.env.HGAI_TIMEOUT_MS ?? 120_000);
  assert.ok(Number.isFinite(timeout) && timeout > 0);
  const generationVars = ["V7_POS", "V7_PROMPTI", "V7_MODE", "찾음", "V7_SUBI", "V7_DELI"].map(variable);
  const ready = () => page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden,
    null, { timeout });
  const snapshot = () => page.evaluate((ids) => ids.map((id) =>
    Entry.variableContainer.getList(id)?.getArray().length ?? null), lists);
  async function ask(value) {
    await ready();
    const started = performance.now();
    await page.evaluate((input) => {
      Entry.stage.inputField.value(input);
      Entry.dispatchEvent("canvasInputComplete");
    }, value);
    return started;
  }
  async function result(start, expected, prefix) {
    try {
      await ready();
    } catch (error) {
      if (error.name === "TimeoutError") {
        const state = await page.evaluate((ids) => ids.map((id) =>
          Number(Entry.variableContainer.getVariable(id).getValue())), generationVars);
        console.log(JSON.stringify({ elapsedMs: Math.round(performance.now() - start),
          position: state[0], promptIndex: state[1], mode: state[2], found: state[3],
          ragIndex: state[4], typoIndex: state[5], heapBytes: await heapBytes() }));
      }
      throw error;
    }
    const observation = await page.evaluate(({ dialog, mode, found, expected, prefix }) => {
      const rows = Entry.variableContainer.getList(dialog).getArray();
      const answer = String(rows.at(-1)?.data ?? "");
      return {
        // Never copy a stored question or answer to the runner.
        match: expected === undefined || answer.endsWith(expected),
        hasPrefix: prefix === undefined || answer.includes(prefix),
        length: answer.length,
        rows: rows.length,
        mode: Number(Entry.variableContainer.getVariable(mode).getValue()),
        found: Number(Entry.variableContainer.getVariable(found).getValue()),
      };
    }, { dialog, mode, found, expected, prefix });
    console.log(JSON.stringify({ ...observation, elapsedMs: Math.round(performance.now() - start),
      heapBytes: await heapBytes() }));
    return observation;
  }

  async function fixture(chunk, question, answer) {
    await page.evaluate(({ keys, values, midpoint }) => {
      keys.forEach((id, i) => {
        Entry.variableContainer.getList(id).getArray()[midpoint].data = values[i];
      });
    }, { keys: [...originalKeys(chunk), ...normalizedKeys], midpoint,
      values: [question, answer, question, (chunk - 1) * 4800 + midpoint + 1] });
  }
  await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"),
    null, { timeout: 30_000 });
  await page.locator("#start-gate").evaluate((gate) => gate.click());
  await page.locator("#start-gate").waitFor({ state: "detached" });
  await page.waitForTimeout(1500);
  await scene("HGAI3");
  const introScene = project.scenes.find((item) => item.name === "HGAI3").id;
  const button = project.objects.find((item) => item.scene === introScene && item.name === "ButtonStart");
  await page.evaluate((id) => Entry.engine.fireEventOnEntity(
    "when_object_click_canceled", Entry.container.getObject(id).entity), button.id);
  await ready();
  // ask_and_wait displays its input before constructing the speech bubble.
  // A broken bubble leaves a visible field but cannot accept an answer.
  await page.waitForTimeout(200);
  if (runtimeErrors) {
    console.error("FAIL HGAI native input initialization");
    throw new Error("HGAI input failed to initialize");
  }
  const lengths = await snapshot();
  const cases = [];
  const only = process.env.HGAI_ONLY;
  async function check(name, run) {
    if (only && !name.includes(only)) return;
    console.log("RUN " + name);
    try {
      await run();
      cases.push(true);
      console.log("PASS " + name);
    } catch (error) {
      cases.push(false);
      // The private browser page may supply values in exception diagnostics.
      console.log("FAIL " + name + (error.name === "TimeoutError" ? " (timeout)" : ""));
      await scene("home");
      await scene("HGAI4");
      await ready();
    }
  }
  await check("existing exact lookup", async () => {
    const stored = (id) => project.variables.find((item) => item.id === id).array[midpoint].data;
    const keys = originalKeys(2);
    const actual = await result(await ask(stored(keys[0])), String(stored(keys[1])));
    assert.ok(actual.match && actual.found === 1 && actual.mode === 1);
  });
  await check("Korean exact and repeated lookup", async () => {
    const question = "가상점검전용질문";
    const answer = "합성테스트답변";
    await fixture(2, question, answer);
    const first = await result(await ask(question), answer);
    const second = await result(await ask(question), answer);
    assert.ok([first, second].every((row) => row.match && row.found === 1 && row.mode === 1));
    assert.equal(second.rows, first.rows + 2);
  });
  await check("English exact lookup", async () => {
    await fixture(2, "syntheticruntimekey", "Synthetic runtime response");
    const actual = await result(await ask("syntheticruntimekey"), "Synthetic runtime response");
    assert.ok(actual.match && actual.found === 1 && actual.mode === 1);
  });
  await check("normalized similar question", async () => {
    await fixture(2, "syntheticruntimekey", "Synthetic runtime response");
    const actual = await result(await ask("SYNTHETICRUNTIMEKEY!"), "Synthetic runtime response", "[HGAI]");
    assert.ok(actual.match && actual.hasPrefix && actual.mode === 3);
  });
  const rowCount = () => page.evaluate((id) => Entry.variableContainer.getList(id).getArray().length, dialog);
  await check("blank native input does not submit", async () => {
    const before = await rowCount();
    await ask("");
    await page.waitForTimeout(500);
    assert.equal(await rowCount(), before);
    await ready();
  });
  await check("unknown question generated locally", async () => {
    // A one-character miss still exercises the complete local model without
    // requiring the long-prompt timing of the interruption case.
    const unknown = "§";
    const actual = await result(await ask(unknown), undefined, "[HGAI/G]");
    assert.ok(actual.hasPrefix && actual.mode === 0 && actual.length > "[HGAI/G] ".length);
    await page.evaluate((id) => { window.firstGeneratedAnswer = Entry.variableContainer.getList(id)
      .getArray().at(-1).data; }, dialog);
    const repeated = await result(await ask(unknown), undefined, "[HGAI/G]");
    assert.ok(repeated.hasPrefix && repeated.mode === 0);
    assert.ok(await page.evaluate((id) => window.firstGeneratedAnswer ===
      Entry.variableContainer.getList(id).getArray().at(-1).data, dialog));
  });
  await check("leave while generating and re-enter", async () => {
    const rows = await rowCount();
    await ask("zqxvjjqzx");
    await page.waitForFunction(({ dialog, rows }) => {
      const values = Entry.variableContainer.getList(dialog).getArray();
      return values.length > rows && String(values.at(-1)?.data).includes("[HGAI/G]");
    }, { dialog, rows }, { timeout });
    const back = project.objects.find((item) => item.name === "backButton6" &&
      item.scene === project.scenes.find((entry) => entry.name === "HGAI4").id);
    await page.evaluate((id) => Entry.engine.fireEventOnEntity(
      "when_object_click_canceled", Entry.container.getObject(id).entity), back.id);
    await page.waitForFunction((id) => Entry.scene.selectedScene.id === id,
      project.scenes.find((item) => item.name === "more").id, { timeout });
    await page.evaluate((id) => {
      window.interruptedDialog = JSON.stringify(Entry.variableContainer.getList(id).getArray());
    }, dialog);
    await page.waitForTimeout(500);
    assert.ok(await page.evaluate((id) => window.interruptedDialog ===
      JSON.stringify(Entry.variableContainer.getList(id).getArray()), dialog));
    await scene("HGAI4");
    await ready();
  });
  await check("conversation cap across repeated questions", async () => {
    await fixture(2, "syntheticruntimekey", "Synthetic runtime response");
    for (let index = 0; index < 10; index++) {
      const answer = await result(await ask("syntheticruntimekey"), "Synthetic runtime response");
      assert.ok(answer.match && answer.rows <= 18);
    }
    assert.equal(await rowCount(), 18);
  });
  await check("non-dialog list lengths and runtime errors", async () => {
    assert.deepEqual(await snapshot(), lengths);
    const ids = ["V7_PROMPTLEN", "V7_POS"].map(variable);
    const [promptLength, position] = await page.evaluate((ids) => ids.map((id) =>
      Number(Entry.variableContainer.getVariable(id).getValue())), ids);
    assert.ok(promptLength >= 0 && promptLength <= 12);
    assert.ok(position >= 0 && position <= 30);
    assert.equal(runtimeErrors, 0);
  });
  assert.ok(cases.length > 0, "No HGAI checks matched");
  console.log(`HGAI ${cases.filter(Boolean).length}/${cases.length}`);
  if (cases.includes(false)) process.exitCode = 1;
} catch {
  console.error("FAIL HGAI setup or runtime interruption");
  process.exitCode = 1;
} finally {
  await browser.close();
  await server.close();
}
