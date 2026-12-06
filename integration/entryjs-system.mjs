// Run native blocks in the pinned local EntryJS player; no official .ent import.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const [upstream, playwright, chromiumPath, root, previews] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-system.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
const local = (dir, file) => import(pathToFileURL(path.resolve(dir, file)));
const { serveProject } = await local(upstream, "packages/player/index.ts");
const { chromium } = await local(".", playwright);
const project = JSON.parse(readFileSync(path.join(root, "temp/project.json"), "utf8"));
// The test-only signal runs the actual shell function, independent of browser key mapping.
const shell = project.scenes.find(({ name }) => name === "shell").id;
const endpoint = project.objects.find(({ name, scene }) => name === "shell" && scene === shell);
const signal = "p3shelltest";
const done = "p3shelldone";
project.messages.push({ id: signal, name: "Synthetic shell runner" });
project.variables.push({ ...project.variables.find((v) => v.name === "셸 활성화"), id: done,
  name: "Synthetic shell done", value: 0, visible: false });
const script = JSON.parse(endpoint.script);
script.push([
  { id: "p3event", type: "when_message_cast", params: [null, signal], statements: [] },
  { id: "p3invoke", type: "func_5o8w", params: [], statements: [] },
  { id: "p3done", type: "set_variable", params: [done,
    { id: "p3one", type: "number", params: ["1"], statements: [] }, null], statements: [] },
]);
endpoint.script = JSON.stringify(script);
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
const browser = await chromium.launch({ executablePath: chromiumPath });
try {
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", () => pageErrors.push(true));
  page.on("console", (event) => {
    if (/Runtime Error/.test(event.text())) {
      pageErrors.push(true);
    }
  });
  const origin = new URL(server.url).origin;
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin && !url.pathname.startsWith("/api/")) return route.continue();
    if (route.request().method() === "GET" && vendor.has(url.href)) {
      return route.fulfill(vendor.get(url.href));
    }
    return route.abort();
  });
  await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"),
    null, { timeout: 30_000 });
  await page.locator("#start-gate").click();
  await page.locator("#start-gate").waitFor({ state: "detached" });

  const variable = (name) => project.variables.find((v) => v.name === name).id;
  async function scene(name) {
    await page.evaluate((id) => {
      Entry.scene.selectScene(Entry.scene.getSceneById(id));
      Entry.engine.fireEvent("when_scene_start");
    }, project.scenes.find((s) => s.name === name).id);
  }
  const read = (name) => page.evaluate((id) =>
    Entry.variableContainer.getVariable(id).getValue(), variable(name));
  const rows = (name) => page.evaluate((id) =>
    Entry.variableContainer.getList(id).getArray().map((row) => row.data), variable(name));
  const expect = async (name, value) => page.waitForFunction(({ id, value }) =>
    String(Entry.variableContainer.getVariable(id).getValue()) === String(value),
    { id: variable(name), value }, { timeout: 8000 });
  async function shellReady(timeout = 15000) {
    // Ready = 셸 활성화 is 1, the screen ends with the "$ " prompt and is unchanged for 150 ms.
    const ids = ["셸 활성화", "셸 화면 문자열"].map(variable);
    const end = Date.now() + timeout;
    let last = null, since = Date.now();
    while (Date.now() < end) {
      const [active, screen] = await page.evaluate((ids) => ids.map((id) =>
        String(Entry.variableContainer.getVariable(id).getValue())), ids);
      if (active + screen !== last) { last = active + screen; since = Date.now(); }
      else if (active === "1" && /\$ $/.test(screen) && Date.now() - since >= 150) return;
      await page.waitForTimeout(25);
    }
    throw new Error("timeout waiting for the shell prompt");
  }
  async function command(line, destination) {
    await page.evaluate(({ id, line, signal, done }) => {
      Entry.variableContainer.getVariable(done).setValue(0);
      Entry.variableContainer.getVariable(id).setValue(line);
      Entry.engine.raiseMessage(signal);
    }, { id: variable("셸 입력줄"), line, signal, done });
    if (destination) await page.waitForFunction((id) => Entry.scene.selectedScene.id === id,
      project.scenes.find((s) => s.name === destination).id, { timeout: 10000 });
    else await expect("Synthetic shell done", 1);
    await page.waitForTimeout(150);
  }
  const missing = process.env.HIGRA_EXPECT_BASELINE === "1";
  await scene("shell");
  await expect("셸 활성화", 1);
  // The shell scene's own start threads share the shell function's globals; a line
  // injected before the prompt is printed can resolve against stale state (observed flake).
  await shellReady();
  await command("cd /tmp");
  assert.equal(await read("셸 현재 경로"), "/tmp");
  await command("mkdir phase3");
  await command("cd ./phase3");
  assert.equal(await read("셸 현재 경로"), missing ? "/tmp" : "/tmp/phase3");
  await command("cd /tmp/phase3");
  await command("touch first");
  await command("touch second");
  if (missing) {
    // Seed an isolated valid fixture to decouple overwrite ordering from legacy creation.
    await page.evaluate((ids) => {
      const fixture = [["/tmp/phase3/first", "/tmp/phase3/second"], ["f", "f"], ["", ""]];
      const lists = ids.map((id) => Entry.variableContainer.getList(id).getArray());
      for (let j = lists[0].length - 1; j >= 0; j--) {
        if (fixture[0].includes(lists[0][j].data)) lists.forEach((list) => list.splice(j, 1));
      }
      lists.forEach((list, index) => list.push(...fixture[index].map((data) => ({ data }))));
    }, ["셸 FS 경로", "셸 FS 종류", "셸 FS 내용"].map(variable));
  }
  const paths = await rows("셸 FS 경로");
  await command("write first hello");
  await command("append first !");
  const after = await rows("셸 FS 경로");
  const beforeIndex = paths.indexOf("/tmp/phase3/first");
  const afterIndex = after.indexOf("/tmp/phase3/first");
  if (missing && beforeIndex < 0) {
    console.log("Baseline did not create the relative child; the dot-path failure is already reproduced");
  } else {
    assert.ok(beforeIndex >= 0 && afterIndex >= 0);
    assert.equal(afterIndex === beforeIndex, !missing);
  }
  const contents = await rows("셸 FS 내용");
  if (!missing) assert.equal(contents[afterIndex], "hello!");
  else console.log(`Baseline shifted file row: ${beforeIndex} -> ${afterIndex}; expected content retained: ${contents[afterIndex] === "hello!"}`);
  assert.equal(after.length, contents.length);
  assert.equal(after.length, (await rows("셸 FS 종류")).length);
  console.log("VFS dot, overwrite order and parallel lists verified");
  if (!missing) {
    await command("cd ../../../../");
    assert.equal(await read("셸 현재 경로"), "/");
    await command("cd //tmp///phase3/../phase3");
    assert.equal(await read("셸 현재 경로"), "/tmp/phase3");
    await command("cd /nonexistent/../tmp");
    assert.equal(await read("셸 현재 경로"), "/tmp/phase3");
    await command("touch /nonexistent/item");
    await command("write /nonexistent/item X");
    await command("append /nonexistent/item X");
    await command("cat ./first");
    await command("ls");
    assert.deepEqual(await rows("셸 FS 경로"), after);
    await command("rm /");
    assert.deepEqual(await rows("셸 FS 경로"), after);
    await command("rm second");
    assert.ok(!(await rows("셸 FS 경로")).includes("/tmp/phase3/second"));
    await command("cd");
    assert.equal(await read("셸 현재 경로"), "/home/guest");
    console.log("Absolute paths, root clamp, missing intermediates and home passed");
    await command("lock", "lock");
    await scene("shell");
    await expect("셸 활성화", 1);
    await shellReady();
    await command("open home", "home");
    await scene("HGAI3");
    const button = project.objects.find((o) =>
      o.scene === project.scenes.find((s) => s.name === "HGAI3").id && o.name === "ButtonStart");
    await page.evaluate(id => Entry.engine.fireEventOnEntity(
      "when_object_click_canceled", Entry.container.getObject(id).entity), button.id);
    await page.waitForFunction((id) => Entry.scene.selectedScene.id === id,
      project.scenes.find((s) => s.name === "HGAI4").id, { timeout: 10000 });
    console.log("Native shell -> lock, shell -> home and HGAI start navigation passed");
  }
  const scratchId = "0scv";
  const growth = () => page.evaluate(id => Entry.variableContainer.getList(id).getArray().length, scratchId);
  const metrics = await page.context().newCDPSession(page);
  await metrics.send("Performance.enable");
  const heap = async () => (await metrics.send("Performance.getMetrics")).metrics
    .find(({ name }) => name === "JSHeapUsedSize").value;
  const initial = await growth(), firstHeap = await heap();
  for (let trial = 0; trial < 2; trial++) {
    await page.evaluate((id) => {
      Entry.scene.selectScene(Entry.scene.getSceneById(id));
      Entry.engine.raiseMessage("xxmv");
    }, project.scenes.find((s) => s.name === "boot").id);
    if (missing) await page.waitForFunction(({ scratchId, count }) =>
        Entry.variableContainer.getList(scratchId).getArray().length >= count,
        { scratchId, count: initial + (trial + 1) * 100 }, { timeout: 20000 });
    else await page.waitForTimeout(4200);
  }
  const final = await growth();
  console.log(`Boot scratch rows: ${initial} -> ${final}; browser JS heap bytes: ${firstHeap} -> ${await heap()}`);
  if (!missing) {
    assert.equal(initial, final);
    assert.equal(pageErrors.length, 0, "unexpected Entry runtime errors");
  }
  // Legacy runs reproduce known defects; do not mark them regression passes.
  console.log(`Runtime error events: ${pageErrors.length}`);
} finally {
  await browser.close();
  await server.close();
}
