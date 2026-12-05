// Run native blocks in the pinned local EntryJS player; no official .ent import.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const [upstream, playwright, chromiumPath, root] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-smoke.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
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

const server = await serveProject({ project, assets, assetDirs: [], name: "synthetic-smoke",
  cwd: upstream, port: 0, reload: false });
const browser = await chromium.launch({ executablePath: chromiumPath });
try {
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", () => pageErrors.push(true));
  page.on("console", (event) => {
    if (event.text().includes("Runtime Error: 문자") || event.text().includes("Runtime Error: 전화")) {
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
  async function trigger(sceneName, name) {
    const id = project.scenes.find((scene) => scene.name === sceneName).id;
    await page.evaluate((object) => {
      Entry.engine.fireEventOnEntity("when_object_click", Entry.container.getObject(object).entity);
    }, project.objects.find((object) => object.name === name && object.scene === id).id);
  }
  async function expect(name, expected) {
    await page.waitForFunction(({ id, expected }) =>
      String(Entry.variableContainer.getVariable(id)?.getValue()) === String(expected),
      { id: variable(name), expected }, { timeout: 6_000 });
  }

  await scene("call");
  await expect("전화 상태", "idle");
  await trigger("call", "전화 수신 버튼");
  await expect("전화 상태", "incoming");
  await trigger("call", "전화 받기 버튼");
  await expect("전화 상태", "connected");
  await trigger("call", "전화 종료 버튼");
  await expect("전화 상태", "idle");
  await trigger("call", "전화 상대 1");
  await expect("전화 키패드", "001");
  await trigger("call", "전화 발신 버튼");
  await expect("전화 상태", "outgoing");
  await expect("전화 상태", "connected");
  console.log("EntryJS call: incoming, answer, end and synthetic outgoing acceptance passed");

  await scene("mesg");
  await trigger("mesg", "문자 상대 1");
  await expect("문자 선택 상대", "sim-info");
  await trigger("mesg", "문자 작성 버튼");
  await expect("문자 입력 열림", "1");
  await page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden);
  await page.evaluate(() => {
    Entry.stage.inputField.value("synthetic smoke message");
    Entry.dispatchEvent("canvasInputComplete");
  });
  await expect("문자 다음 ID", 3);
  await expect("문자 표시 행", 2);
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
  assert.equal(pageErrors.length, 0);
  console.log("EntryJS messages: compose, send, page, delete, close, receive and read passed");
} finally {
  await browser.close();
  await server.close();
}
