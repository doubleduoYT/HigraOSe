// 창 UI 시연: 고정한 Tess 플레이어(EntryJS 4.0.22)로 후보를 실행하고 화면을 녹화한다.
// usage: node integration/window-demo.mjs TESS_DIR VENDOR_DIR UNPACKED_TREE OUT_DIR
// PLAYWRIGHT 환경 변수로 playwright 모듈 경로를 바꿀 수 있다(기본: 미리 설치된 /opt/node-tools).
import { existsSync, readFileSync, mkdirSync, readdirSync, renameSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const [tess, vendorDir, root, out] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT ?? "/opt/node-tools/node_modules/playwright");
const { serveProject } = await import(pathToFileURL(path.resolve(tess, "packages/player/index.ts")));
const project = JSON.parse(readFileSync(path.join(root, "temp/project.json"), "utf8"));
const urls = new Set(project.objects.flatMap(({ sprite }) =>
  [...(sprite?.pictures ?? []), ...(sprite?.sounds ?? [])].map((i) => i.fileurl)));
const assets = [...urls].filter((u) => typeof u === "string" && /^temp\//.test(u) && existsSync(path.join(root, u)))
  .map((target) => ({ target, source: path.resolve(root, target) }));

// jsDelivr URL → npm 패키지에서 받은 같은 파일
const vendor = (url) => {
  const m = url.match(/^https:\/\/cdn\.jsdelivr\.net\/npm\/((?:@[^/]+\/)?[^@/]+@[^/]+)\/(.+)$/);
  if (!m) return null;
  const file = path.join(vendorDir, "pkgs", m[1], "package", m[2]);
  return existsSync(file) ? file : null;
};

const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
const server = await serveProject({ project, assets, assetDirs: [], name: "window-demo", cwd: tess, port: 0, reload: false });
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 960, height: 640 },
  recordVideo: { dir: out, size: { width: 960, height: 640 } } });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (e) => { if (/error/i.test(e.type()) || /Runtime Error/i.test(e.text())) errors.push(e.text().slice(0, 200)); });
const origin = new URL(server.url).origin;
await page.route("**/*", (route) => {
  const url = route.request().url();
  if (url.startsWith(origin) && !new URL(url).pathname.startsWith("/api/")) return route.continue();
  const file = vendor(url);
  if (file) return route.fulfill({ path: file, contentType: file.endsWith(".css") ? "text/css" : "application/javascript" });
  if (/fonts\.(googleapis|gstatic)\.com/.test(url)) return route.continue();
  return route.abort();
});

let shot = 0;
const snap = async (name) => page.screenshot({ path: path.join(out, `${String(++shot).padStart(2, "0")}-${name}.png`) });
try {
  await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 60_000 });
  await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"), null, { timeout: 60_000 });
  await page.locator("#start-gate").click();
  await page.locator("#start-gate").waitFor({ state: "detached" });
  log("started");

  const sceneId = (n) => project.scenes.find((s) => s.name === n).id;
  const obj = (n) => project.objects.find((o) => o.scene === sceneId("home") && o.name === n)?.id;
  const listId = (n) => project.variables.find((v) => v.name === n).id;
  const item = (list, i) => page.evaluate(([id, i]) => Entry.variableContainer.getList(id).getArray()[i - 1]?.data, [listId(list), i]);
  const canvas = page.locator("canvas").first();
  async function toPage(x, y) {
    const box = await canvas.boundingBox();
    return [box.x + (240 + x) * box.width / 480, box.y + (135 - y) * box.height / 270];
  }
  async function where(name) {
    const id = obj(name);
    if (!id) throw new Error("no object " + name);
    await page.waitForFunction((id) => Entry.container.getObject(id)?.entity?.getVisible(), id, { timeout: 10_000 })
      .catch(() => { throw new Error("not visible: " + name); });
    return page.evaluate((id) => { const e = Entry.container.getObject(id).entity; return [e.getX(), e.getY()]; }, id);
  }
  async function press(name, dx = 0, dy = 0) {
    const [x, y] = await where(name);
    const [px, py] = await toPage(x + dx, y + dy);
    await page.mouse.move(px, py, { steps: 8 });
    await page.mouse.down(); await page.waitForTimeout(80); await page.mouse.up();
    log("press", name);
  }
  async function waitOpen(a, v = 1, t = 10_000) {
    const start = Date.now();
    while (Date.now() - start < t) { if (String(await item("창 열림", a)) === String(v)) return true; await page.waitForTimeout(100); }
    log(`창 ${a} 상태가 ${v}이 안 됨 (지금 ${await item("창 열림", a)})`);
    return false;
  }

  // 부팅 → welcome → home (부팅·환영은 실제로 보여 준다, 오래 걸리면 장면을 바로 고른다)
  await page.waitForTimeout(6000); await snap("boot");
  const atScene = () => page.evaluate(() => Entry.scene.selectedScene.name);
  for (let i = 0; i < 40 && (await atScene()) !== "welcome" && (await atScene()) !== "home"; i++) await page.waitForTimeout(500);
  log("scene", await atScene());
  if ((await atScene()) === "welcome") {
    await page.waitForTimeout(2500); await snap("welcome");
    const sb = project.objects.find((o) => o.scene === sceneId("welcome") && o.name === "startButton");
    if (sb) {
      const [x, y] = await page.evaluate((id) => { const e = Entry.container.getObject(id).entity; return [e.getX(), e.getY()]; }, sb.id);
      const [px, py] = await toPage(x, y); await page.mouse.click(px, py);
    }
    for (let i = 0; i < 30 && (await atScene()) !== "home"; i++) await page.waitForTimeout(300);
  }
  if ((await atScene()) !== "home") {
    log("home으로 직접 이동");
    await page.evaluate((id) => { Entry.scene.selectScene(Entry.scene.getSceneById(id)); Entry.engine.fireEvent("when_scene_start"); }, sceneId("home"));
  }
  await page.waitForTimeout(2500); await snap("home");

  // 셸 창
  await press("shellIcon"); await page.waitForTimeout(120); await snap("shell-opening"); await waitOpen(1); await page.waitForTimeout(1500); await snap("shell-open");
  for (const [cmd, t] of [["help", 9000], ["neofetch", 7000]]) { await page.keyboard.type(cmd, { delay: 70 }); await page.keyboard.press("Enter"); await page.waitForTimeout(t); }
  await snap("shell-typed");
  // 제목 표시줄 끌기
  { const [x, y] = await where("창 제목 1"); const [px, py] = await toPage(x, y); const [qx, qy] = await toPage(x - 40, y - 10);
    await page.mouse.move(px, py); await page.mouse.down(); await page.mouse.move(qx, qy, { steps: 25 }); await page.waitForTimeout(300); await page.mouse.up();
    await page.waitForTimeout(800); await snap("shell-dragged"); log("drag shell"); }

  // 전화 창 (셸 위로)
  await press("callIcon"); await waitOpen(3); await page.waitForTimeout(1500); await snap("phone-open");
  await press("전화 탭 키패드").catch((e) => log(e.message)); await page.waitForTimeout(800); await snap("phone-keypad");
  // 셸 창 본문을 눌러 앞으로
  await press("창 본문 1", -150, 60).catch((e) => log(e.message)); await page.waitForTimeout(1500); await snap("shell-front");
  // 문자 창
  await press("mesgIcon"); await waitOpen(4); await page.waitForTimeout(1500); await snap("messages-open");
  // 최소화·닫기
  await press("창 최소화 4"); await waitOpen(4, 2); await page.waitForTimeout(800); await snap("messages-minimized");
  await press("창 닫기 3"); await waitOpen(3, 0); await page.waitForTimeout(1200); await snap("phone-closed");
  // 설정 → 음악
  await press("moreIcon"); await waitOpen(6); await page.waitForTimeout(2200); await snap("settings-open");
  await press("설정 musicIcon").catch((e) => log(e.message)); await waitOpen(2); await page.waitForTimeout(2500); await snap("music-open");
  // 음악 창 닫고(닫기 애니메이션), 설정 → HGAI
  await press("창 닫기 2"); await waitOpen(2, 0); await page.waitForTimeout(150); await snap("music-closing"); await page.waitForTimeout(1000);
  await press("설정 HGAIIcon").catch((e) => log(e.message)); await waitOpen(5); await page.waitForTimeout(2000); await snap("hgai-warning");
  { const [x, y] = await where("HGAI Warning"); const [px, py] = await toPage(x, y); await page.mouse.move(px, py, { steps: 6 }); await page.mouse.down(); await page.waitForTimeout(250); await page.mouse.up(); }
  await page.waitForTimeout(4000); await snap("hgai-intro");
  await page.waitForTimeout(6000); await snap("hgai-menu");
  // 전원
  await press("powerIcon"); await waitOpen(7); await page.waitForTimeout(1500); await snap("power-open");
  // 모두 닫기 (닫기 애니메이션)
  for (const a of [7, 5, 6, 1]) { await press(`창 닫기 ${a}`).catch((e) => log(e.message)); await page.waitForTimeout(900); }
  await page.waitForTimeout(1200); await snap("all-closed");
  // 왼쪽 아래 런처 (614): 열기 → 바깥 눌러 닫기 → 런처로 음악·HGAI 열기
  if (obj("런처 버튼")) {
    const launcher = async () => { await press("런처 버튼"); await page.waitForTimeout(700); };
    await launcher(); await snap("launcher-open");
    { const [px, py] = await toPage(120, 60); await page.mouse.click(px, py); }
    await page.waitForTimeout(700); await snap("launcher-closed");
    await launcher(); await press("런처 음악"); await waitOpen(2); await page.waitForTimeout(1500); await snap("launcher-music");
    await launcher(); await snap("launcher-over-window"); await press("런처 전화"); await waitOpen(3); await page.waitForTimeout(1500); await snap("launcher-phone");
    log("런처 상태", JSON.stringify(await page.evaluate((ids) => ids.map((id) => Entry.variableContainer.getVariable(id).getValue()),
      ["런처 열림", "런처 움직임"].map((n) => project.variables.find((v) => v.name === n).id))));
  }
  log("창 상태", JSON.stringify(await page.evaluate((id) => Entry.variableContainer.getList(id).getArray().map((x) => x.data), listId("창 열림"))));
} catch (e) {
  log("FAILED", e.message); await snap("failed");
} finally {
  log("errors", errors.length, JSON.stringify(errors.slice(0, 8)));
  await context.close(); await browser.close(); await server.close?.();
  const vids = readdirSync(out).filter((f) => f.endsWith(".webm"));
  if (vids.length) renameSync(path.join(out, vids[0]), path.join(out, "demo.webm"));
  log("video", vids.length ? "demo.webm" : "none");
  process.exit(0);
}
