// 창 UI 시연: 고정한 Tess 플레이어(EntryJS 4.0.22)로 후보를 실행하고 화면을 녹화한다.
// usage: node integration/window-demo.mjs TESS_DIR VENDOR_DIR UNPACKED_TREE OUT_DIR
// PLAYWRIGHT 환경 변수로 playwright 모듈 경로를 바꿀 수 있다(기본: 미리 설치된 /opt/node-tools).
import { existsSync, readFileSync, mkdirSync, readdirSync, renameSync, writeFileSync } from "node:fs";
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
// 소리 (사용자 요청 2026-12-28 "다음 실행 녹화는 소리까지"): Playwright 영상에는 소리가 없다. 페이지의 Web Audio
// 출력(엔트리 소리는 createjs Web Audio)을 destination에 이을 때 같은 소리를 MediaStreamDestination에도 이어
// MediaRecorder로 녹음하고, 끝나면 ffmpeg로 영상과 합친다(demo-sound.mp4). HIGRA_SOUND=0이면 안 함.
const recordSound = process.env.HIGRA_SOUND !== "0";
const browser = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
const context = await browser.newContext({ viewport: { width: 960, height: 640 },
  recordVideo: { dir: out, size: { width: 960, height: 640 } } });
const page = await context.newPage();
const videoStart = Date.now();
if (recordSound) await page.addInitScript(() => {
  const rec = window.__higraSound = { chunks: [], start: 0, recorder: null };
  const connect = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dest, ...rest) {
    const r = connect.call(this, dest, ...rest);
    try {
      if (dest instanceof AudioDestinationNode) {
        const ctx = dest.context;
        if (!ctx.__higraTap) {
          ctx.__higraTap = ctx.createMediaStreamDestination();
          if (!rec.recorder) {
            rec.recorder = new MediaRecorder(ctx.__higraTap.stream, { mimeType: "audio/webm;codecs=opus" });
            rec.recorder.ondataavailable = (e) => { if (e.data.size) rec.chunks.push(e.data); };
            rec.recorder.start(1000); rec.start = Date.now();
          }
        }
        connect.call(this, ctx.__higraTap);
      }
    } catch { /* 소리 녹음은 시연을 막지 않는다 */ }
    return r;
  };
});
async function saveSound() {  // 녹음 끝내고 audio.webm으로
  const got = await page.evaluate(async () => {
    const rec = window.__higraSound; if (!rec?.recorder) return null;
    await new Promise((ok) => { rec.recorder.onstop = ok; rec.recorder.stop(); });
    const buf = new Uint8Array(await new Blob(rec.chunks, { type: "audio/webm" }).arrayBuffer());
    let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    return { start: rec.start, data: btoa(bin) };
  }).catch(() => null);
  if (!got) return null;
  writeFileSync(path.join(out, "audio.webm"), Buffer.from(got.data, "base64"));
  return (got.start - videoStart) / 1000;
}
const errors = [];      // 작품 오류 (실패로 셈)
let blocked = 0;        // 막은 외부 요청 때문의 "Failed to load resource" (실패 아님)
const failures = [];    // 기대와 다른 단계
const steps = [];       // 화면마다 상태 (report.json)
const overflow = [];    // 창 틀 밖으로 나간 앱 부품: 실패로 센다 (HIGRA_STRICT_BOUNDS=0이면 기록만)
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (e) => {
  const text = e.text();
  if (/Failed to load resource/.test(text)) blocked++;
  else if (/error/i.test(e.type()) || /Runtime Error/i.test(text)) errors.push(text.slice(0, 200));
});
const fail = (msg) => { failures.push(msg); log("FAIL", msg); };
const origin = new URL(server.url).origin;
await page.route("**/*", (route) => {
  const url = route.request().url();
  // 엔트리 기본 소리(예: HGAI2의 bark.mp3)는 작품에 없고 엔트리 사이트가 bower_components/entry-js/ 아래로 준다.
  // Tess는 이 경로를 안 주므로 설치된 @entrylabs/entry 패키지의 같은 파일로 돌려준다.
  const builtin = new URL(url).pathname.match(/\/bower_components\/entry-js\/(images\/media\/[\w.-]+)$/);
  if (url.startsWith(origin) && builtin) {
    const file = path.join(tess, "node_modules/@entrylabs/entry", builtin[1]);
    if (existsSync(file)) return route.fulfill({ path: file });
  }
  if (url.startsWith(origin) && !new URL(url).pathname.startsWith("/api/")) return route.continue();
  const file = vendor(url);
  if (file) return route.fulfill({ path: file, contentType: file.endsWith(".css") ? "text/css" : "application/javascript" });
  if (/fonts\.(googleapis|gstatic)\.com/.test(url)) return route.continue();
  // 막은 외부 글꼴 CSS(예: entry-cdn의 d2coding)는 빈 CSS로 답한다. 실패로 두면 플레이어가 가끔 "로딩 실패"로
  // 디버그 창을 열어 무대가 작아지고 화면 비교가 전부 틀어진다(2026-12-28).
  if (route.request().resourceType() === "stylesheet") return route.fulfill({ body: "", contentType: "text/css" });
  return route.abort();
});

let shot = 0;
let stateOf = async () => ({});
const snap = async (name) => {
  const file = `${String(++shot).padStart(2, "0")}-${name}.png`;
  await page.screenshot({ path: path.join(out, file) });
  steps.push({ file, ...(await stateOf().catch(() => ({}))) });
};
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
  const varId = (n) => project.variables.find((v) => v.name === n && v.variableType !== "list")?.id;
  const value = (n) => varId(n) ? page.evaluate((id) => String(Entry.variableContainer.getVariable(id).getValue()), varId(n)) : null;
  stateOf = async () => ({
    scene: await page.evaluate(() => Entry.scene.selectedScene.name),
    windows: await page.evaluate((id) => Entry.variableContainer.getList(id).getArray().map((x) => String(x.data)), listId("창 열림")),
    active: await value("활성 창"),
    launcher: await value("런처 열림"),
  });
  // 기대 상태 확인: 창 열림 리스트(문자 7개, "*"는 아무 값)와 변수
  // 창 경계 검사: 앱 a의 보이는 부품(복제본 포함)이 창 틀(본문 + 제목 표시줄) 밖으로 margin보다 더 나갔는지.
  // 엔트리는 창 밖을 잘라 그릴 수 없으므로 넘침은 그대로 보인다(WINDOW_SPEC §22). 좌표는 무대 단위, 회전은 무시.
  // 스프라이트는 그림의 불투명한 부분(알파 > 8)만 센다(투명 여백이 큰 그림이 많음).
  // 둥근 창(theme window.rounded)은 모서리 검사도 한다: 부품이나 제목 단추가 둥근 모서리 바깥 점을 덮으면 "corner".
  const PREFIX = { 1: "셸 ", 2: "음악 ", 3: "전화 ", 4: "문자 ", 5: "HGAI ", 6: "설정 ", 7: "전원 " };
  const themeWindow = JSON.parse(readFileSync(new URL("../patches/v0.4.7e/theme.json", import.meta.url), "utf8")).window;
  const roundedApps = new Set((themeWindow.rounded?.apps) ?? []);
  async function checkBounds(a, label, margin = 2) {
    const ids = project.objects.filter((o) => o.scene === sceneId("home") && o.name.startsWith(PREFIX[a])).map((o) => [o.id, o.name, false]);
    const frame = [obj(`창 본문 ${a}`), obj(`창 제목 ${a}`)];
    if (roundedApps.has(a)) ids.push([obj(`창 최소화 ${a}`), `창 최소화 ${a}`, true], [obj(`창 닫기 ${a}`), `창 닫기 ${a}`, true]);
    const found = await page.evaluate(({ ids, frame, margin, rounded }) => {
      window.__opaque ??= new Map();
      const opaque = (img) => {  // 그림 픽셀 좌표의 불투명 사각형 [x0, y0, x1, y1]
        if (!img || !img.naturalWidth) return null;
        if (window.__opaque.has(img.src)) return window.__opaque.get(img.src);
        let box = null;
        try {
          const c = document.createElement("canvas"); c.width = img.naturalWidth; c.height = img.naturalHeight;
          const g = c.getContext("2d"); g.drawImage(img, 0, 0);
          const d = g.getImageData(0, 0, c.width, c.height).data;
          let x0 = c.width, y0 = c.height, x1 = -1, y1 = -1;
          for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (d[(y * c.width + x) * 4 + 3] > 8) {
            if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
          }
          box = x1 < 0 ? [0, 0, 0, 0] : [x0, y0, x1 + 1, y1 + 1];
        } catch { box = null; }
        window.__opaque.set(img.src, box);
        return box;
      };
      const rect = (e) => {
        const sx = Math.abs(e.scaleX), sy = Math.abs(e.scaleY);
        if (e.type === "textBox") {  // 글상자는 가운데가 기준점(엔티티 regX는 0으로 나옴)
          const left = e.x - e.width / 2 * sx, top = e.y + e.height / 2 * sy;
          return { left, right: left + e.width * sx, top, bottom: top - e.height * sy };
        }
        const img = e.object?.image;
        let [x0, y0, x1, y1] = [0, 0, e.width, e.height];
        const ob = opaque(img);
        if (ob) { const kx = e.width / img.naturalWidth, ky = e.height / img.naturalHeight; [x0, y0, x1, y1] = [ob[0] * kx, ob[1] * ky, ob[2] * kx, ob[3] * ky]; }
        return { left: e.x + (x0 - e.regX) * sx, right: e.x + (x1 - e.regX) * sx, top: e.y + (e.regY - y0) * sy, bottom: e.y + (e.regY - y1) * sy };
      };
      const fr = frame.map((id) => rect(Entry.container.getObject(id).entity));
      const box = { left: Math.min(...fr.map((r) => r.left)), right: Math.max(...fr.map((r) => r.right)),
        top: Math.max(...fr.map((r) => r.top)), bottom: Math.min(...fr.map((r) => r.bottom)) };
      const c = 1.5;  // 모서리 바깥 점: 틀 꼭짓점에서 안쪽으로 1.5 (반지름 4 이상이면 둥근 선 밖)
      const corners = [[box.left + c, box.top - c], [box.right - c, box.top - c], [box.left + c, box.bottom + c], [box.right - c, box.bottom + c]];
      const out = [];
      for (const [id, name, cornerOnly] of ids) {
        const object = Entry.container.getObject(id);
        for (const e of [object.entity, ...(object.clonedEntities ?? [])]) {
          if (!e.getVisible() || e.width === 0 || (e.effect && e.effect.alpha <= 0.01)) continue;  // 숨김·완전 투명은 뺌
          const r = rect(e);
          const by = cornerOnly ? {} : { left: box.left - r.left, right: r.right - box.right, top: r.top - box.top, bottom: box.bottom - r.bottom };
          for (const k of Object.keys(by)) if (by[k] <= margin) delete by[k];
          const transparentText = e.type === "textBox" && (!e.bgColor || e.bgColor === "transparent");
          if (rounded && !transparentText && corners.some(([x, y]) => r.left <= x && x <= r.right && r.bottom <= y && y <= r.top)) by.corner = 1;
          if (Object.keys(by).length) out.push({ name, by: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, Math.round(v)])) });
        }
      }
      return out;
    }, { ids, frame, margin, rounded: roundedApps.has(a) });
    const seen = new Set();
    for (const f of found) {
      const key = f.name + JSON.stringify(f.by);
      if (seen.has(key)) continue;
      seen.add(key);
      overflow.push({ step: label, app: a, ...f });
      if (process.env.HIGRA_STRICT_BOUNDS !== "0") fail(`${label}: ${f.name} 창 밖 ${JSON.stringify(f.by)}`);
    }
    if (found.length) log(`창 경계: ${label} 창 ${a} 밖으로 나간 부품 ${seen.size}개`);
  }
  async function expectState(label, windows, vars = {}) {
    const st = await stateOf();
    windows.forEach((w, i) => { if (w !== "*" && st.windows[i] !== w) fail(`${label}: 창 ${i + 1} = ${st.windows[i]} (기대 ${w})`); });
    for (const [n, v] of Object.entries(vars)) { const got = await value(n); if (got !== String(v)) fail(`${label}: ${n} = ${got} (기대 ${v})`); }
  }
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
  // 런처(사분원 메뉴)로 앱 열기. 예전 런처 화면(설정 창의 음악·HGAI 아이콘)은 619가 지웠다
  async function viaLauncher(label) {
    await press("런처 버튼"); await page.waitForTimeout(1300); await press(`런처 ${label}`);
  }
  async function waitOpen(a, v = 1, t = 10_000) {
    const start = Date.now();
    while (Date.now() - start < t) { if (String(await item("창 열림", a)) === String(v)) return true; await page.waitForTimeout(100); }
    fail(`창 ${a} 상태가 ${v}이 안 됨 (지금 ${await item("창 열림", a)})`);
    return false;
  }

  // 부팅 → welcome → home (부팅·환영은 실제로 보여 준다, 오래 걸리면 장면을 바로 고른다)
  // 로딩 막대(506): 처음 보일 때 비어 있고(1~몇 번 모양) 차례로 차며, 끝에는 사라진다. 다시 켤 때(reboot)도 같은지 본다
  async function sampleBar(label, minMs = 6000) {
    const bar = project.objects.find((o) => o.scene === sceneId("boot") && o.name === "ldBar1")?.id;
    const seen = []; const t0 = Date.now();
    const inBoot = () => page.evaluate(() => globalThis.Entry?.scene?.selectedScene?.name ?? "boot").catch(() => "boot");
    while (bar && Date.now() - t0 < 25_000 && (Date.now() - t0 < minMs || await inBoot() === "boot")) {
      const s = await page.evaluate((id) => { const o = globalThis.Entry?.container?.getObject(id); if (!o) return null;
        const e = o.entity; return [e.getVisible(), parseInt(e.picture?.name ?? "0"), Math.round((e.effect?.alpha ?? 1) * 100) / 100]; }, bar).catch(() => null);
      if (s && s[0]) seen.push(s); await page.waitForTimeout(80); }
    log(label, seen.length, "번 보임, 처음", JSON.stringify(seen[0]), "끝", JSON.stringify(seen[seen.length - 1]));
    if (seen.length && seen[0][1] > 30) fail(`${label}: ${seen[0][1]}번 모양부터 보임`);
    if (seen.some((x, i) => i > 0 && x[1] + 2 < seen[i - 1][1])) fail(`${label}: 줄어듦`);
    return seen;
  }
  await sampleBar("로딩 막대");
  await snap("boot");
  if (process.env.HIGRA_QUICK === "boot") throw new Error("HIGRA_QUICK=boot: 여기서 멈춤 (조사용)");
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
  // 홈 위젯 (619): 시계·날짜·날씨. Tess는 외부 요청을 막아 날씨는 "날씨 정보 없음"이어야 한다(가짜 값을 보이지 않음)
  if (obj("위젯 시각")) {
    const wt = (n) => page.evaluate((id) => { const e = Entry.container.getObject(id).entity; return [e.getVisible(), e.getText()]; }, obj(n));
    await page.waitForTimeout(1500);
    const [v1, t1] = await wt("위젯 시각"), [, t2] = await wt("위젯 날짜"), [, t3] = await wt("위젯 날씨"), [, t4] = await wt("위젯 기온");
    log("위젯", t1, "|", t2, "|", t3, "|", t4);
    if (!v1 || !/^오[전후] \d{1,2}:\d{2}$/.test(t1)) fail(`위젯 시각 ${v1} "${t1}"`);
    if (!/^\d{1,2}월 \d{1,2}일 [일월화수목금토]요일$/.test(t2)) fail(`위젯 날짜 "${t2}"`);
    if (t3 !== "날씨 정보 없음" && !/^서울 · /.test(t3)) fail(`위젯 날씨 "${t3}"`);
    await snap("home-widgets");
  }
  { const box = await canvas.boundingBox(); if (!box || Math.round(box.width) !== 960) fail(`무대 너비 ${box?.width} (기대 960: 디버그 창 등으로 줄어듦)`); }

  // 날짜 이벤트 (625): 오늘 날짜를 이벤트 리스트에 잠시 넣고 확인 신호 → 616 알림에 그 제목이 나오는지, 하루 한 번인지
  async function dateEvent() { if (!project.messages.some((m) => m.name === "날짜 이벤트 확인")) return;
    const key = await page.evaluate(() => { const d = new Date(); return `${d.getMonth() + 1}-${d.getDate()}`; });
    const addRow = (vals) => page.evaluate(([ids, vals]) => ids.forEach((id, k) => Entry.variableContainer.getList(id).appendValue(vals[k])),
      [[listId("날짜 이벤트 날"), listId("날짜 이벤트 제목"), listId("날짜 이벤트 본문")], vals]);
    const toastText = () => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj("알림 제목"));
    log("날짜 이벤트 키", key); await addRow([key, "시험 이벤트", "오늘 날짜로 넣은 시험 줄"]); log("날짜 이벤트 줄 넣음");
    await page.evaluate((id) => Entry.variableContainer.getVariable(id).setValue(""), varId("날짜 이벤트 본 날"));
    log("날짜 이벤트 본 날 비움");
    const before = Number(await page.evaluate((id) => Entry.variableContainer.getVariable(id).getValue(), varId("트레이 알림 수"))); log("알림 수", before);
    await page.evaluate(() => { Entry.engine.raiseMessage(Entry.variableContainer.messages_.find((m) => m.name === "날짜 이벤트 확인").id); });
    await page.waitForTimeout(1200); const shown = await toastText(); await snap("date-event");
    await page.evaluate(() => { Entry.engine.raiseMessage(Entry.variableContainer.messages_.find((m) => m.name === "날짜 이벤트 확인").id); });
    await page.waitForTimeout(800);
    const after = Number(await page.evaluate((id) => Entry.variableContainer.getVariable(id).getValue(), varId("트레이 알림 수")));
    log("날짜 이벤트", key, JSON.stringify(shown), "알림 수", before, "→", after);
    if (shown !== "시험 이벤트") fail(`날짜 이벤트 알림 "${shown}"`);
    if (after !== before + 1) fail(`날짜 이벤트가 하루 한 번이 아님 (${before} → ${after})`);
  }
  if (process.env.HIGRA_QUICK === "date") { await dateEvent(); throw new Error("HIGRA_QUICK=date: 여기서 멈춤 (조사용)"); }
  // 셸 창
  await press("shellIcon"); await page.waitForTimeout(120); await snap("shell-opening"); await waitOpen(1); await page.waitForTimeout(1500); await snap("shell-open"); await checkBounds(1, "shell-open");
  for (const [cmd, t] of [["help", 9000], ["neofetch", 7000]]) { await page.keyboard.type(cmd, { delay: 70 }); await page.keyboard.press("Enter"); await page.waitForTimeout(t); }
  await snap("shell-typed"); await checkBounds(1, "shell-typed");
  { // 긴 출력: 다 나오는지 (사용자 보고: 첫 몇 글자만 나오고 뭘 입력해야 나머지가 나옴)
    const long = "abcdefghij".repeat(12);
    const scr = () => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj("셸 screen"));
    for (const d of [30, 10]) {  // 빠르게 칠 때 (키 반복·빠른 타자): 622 전에는 늦게 나오고 10ms면 글자가 사라졌다
      const want = long.slice(0, 40); await page.keyboard.type(want, { delay: d });
      const t0 = Date.now(); let line = "";
      while (Date.now() - t0 < 5000) { line = (await scr()).split("\n").slice(-1)[0]; if (line.endsWith(want + "█")) break; await page.waitForTimeout(100); }
      log(`빠른 입력 ${d}ms`, ((Date.now() - t0) / 1000).toFixed(1), "초", JSON.stringify(line.slice(15)));
      if (!line.endsWith(want + "█") || Date.now() - t0 > 2000) fail(`빠른 입력 ${d}ms: "${line.slice(15)}"`);
      for (let k = 0; k < 40; k++) await page.keyboard.press("Backspace", { delay: 15 });
      { const t1 = Date.now(); while (Date.now() - t1 < 8000 && !(await scr()).endsWith("$ █")) await page.waitForTimeout(100);
        log("  지우기 40번", ((Date.now() - t1) / 1000).toFixed(1), "초"); } }
    await page.keyboard.type(`echo ${long}`, { delay: 90 });
    log("입력줄", JSON.stringify((await scr()).split("\n").slice(-1)[0]));
    await page.keyboard.press("Enter");
    const t0 = Date.now(); const seen = [];
    while (Date.now() - t0 < 10_000) { const t = await scr(); const tail = t.split("\n").slice(-2).map((x) => x.length).join("/");
      if (seen[seen.length - 1]?.[1] !== tail) seen.push([((Date.now() - t0) / 1000).toFixed(1), tail]);
      if (t.replace(/\n/g, "").includes(long + "guest")) break; await page.waitForTimeout(100); }
    log("긴 출력", ((Date.now() - t0) / 1000).toFixed(1), "초", JSON.stringify(seen));
    { const t = await scr(); const lines = t.split("\n"); const widest = Math.max(...lines.map((x) => x.replace("█", "").length));
      log("긴 출력 가장 긴 줄", widest);
      if (!t.replace(/\n/g, "").includes(long)) fail("긴 출력이 다 나오지 않음");
      if (widest > 96) fail(`셸 줄이 접히지 않음 (${widest}글자)`); }
    for (const cmd of ["help", "ls /"]) {  // 출력 속도 (622: 줄 나눔이 있는 출력도 줄마다 한 번에)
      const before = (await scr()).length; await page.keyboard.type(cmd, { delay: 60 }); await page.keyboard.press("Enter");
      const t0 = Date.now(); await page.waitForTimeout(100);
      while (Date.now() - t0 < 15_000 && !(await scr()).endsWith("$ █")) await page.waitForTimeout(50);
      const sec = (Date.now() - t0) / 1000; log(`출력 ${cmd}`, sec.toFixed(2), "초");
      if (sec > 3) fail(`${cmd} 출력이 느림 (${sec.toFixed(1)}초)`); }
    // 버전 (626): uname -a·os-release가 작품 버전과 같은지
    if (project.name?.includes("v0.5.0e")) {
      for (const cmd of ["uname -a", "cat /etc/os-release"]) { await page.keyboard.type(cmd, { delay: 40 }); await page.keyboard.press("Enter"); await page.waitForTimeout(1500); }
      const t = await scr(); log("버전 출력", JSON.stringify(t.slice(-200)));
      if ((t.match(/0\.5\.0e/g) || []).length < 3 || /0\.3\.5e|0\.4\.3e/.test(t.slice(-300))) fail("셸 버전 출력이 0.5.0e가 아님"); }
    await snap("shell-long"); }
  if (process.env.HIGRA_QUICK === "reopen") {  // 조사용: 셸 닫고 다시 열어 명령
    const scr = () => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj("셸 screen"));
    const dump = async (t) => log(t, JSON.stringify(await page.evaluate((ids) => Object.fromEntries(ids.map(([n, id]) => [n, Entry.variableContainer.getVariable(id)?.getValue?.() ?? Entry.variableContainer.getList(id)?.getArray().map((x) => x.data).join(",")])), [["활성", varId("셸 활성화")], ["잠금", varId("셸 출력 잠금")], ["대기열", listId("셸 키 대기열")], ["입력줄", varId("셸 입력줄")], ["장면전환", varId("셸 장면 전환")], ["명령잠금", varId("셸 명령 잠금")], ["CR", varId("셸 CR 무시")], ["타자기", varId("타자기 모드")]])));
    await press("창 닫기 1"); await page.waitForTimeout(2500); await dump("닫은 뒤");
    await press("shellIcon"); await waitOpen(1); await page.waitForTimeout(2500); await dump("다시 연 뒤");
    await page.keyboard.type("pwd", { delay: 70 }); await page.waitForTimeout(500); await dump("pwd 친 뒤");
    await page.keyboard.press("Enter"); await page.waitForTimeout(2000); await dump("Enter 뒤");
    log("화면 끝", JSON.stringify((await scr()).slice(-80)));
    throw new Error("HIGRA_QUICK=reopen: 여기서 멈춤 (조사용)"); }
  if (process.env.HIGRA_QUICK === "shell") throw new Error("HIGRA_QUICK=shell: 여기서 멈춤 (조사용)");
  // 제목 표시줄 끌기
  { const [x, y] = await where("창 제목 1"); const [px, py] = await toPage(x, y); const [qx, qy] = await toPage(x - 40, y - 10);
    await page.mouse.move(px, py); await page.mouse.down(); await page.mouse.move(qx, qy, { steps: 25 }); await page.waitForTimeout(300); await page.mouse.up();
    await page.waitForTimeout(800); await snap("shell-dragged"); log("drag shell"); }
  // 최대화(617): 제목 표시줄 두 번 누르기 → 전체 화면, 독 숨김 → 복귀 단추로 되돌리기
  if (obj("창 복귀 1")) {
    const item2 = (list, a) => item(list, a).then(String);
    { const [x, y] = await where("창 제목 1"); const [px, py] = await toPage(x, y);  // 같은 자리 두 번 (위치를 다시 재지 않음)
      await page.mouse.move(px, py, { steps: 4 });
      for (let k = 0; k < 2; k++) { await page.mouse.down(); await page.waitForTimeout(60); await page.mouse.up(); await page.waitForTimeout(90); }
      log("double-click 창 제목 1"); }
    await page.waitForTimeout(140); await snap("shell-maximizing");  // 620: 창 모양 판이 커지는 중
    await waitOpen(1); await page.waitForTimeout(1800); await snap("shell-maximized");
    if ((await item2("창 최대", 1)) !== "1") fail("최대화 안 됨");
    { const [bx, by] = await where("셸 bg1"); if (Math.abs(bx) > 1 || Math.abs(by) > 1) fail(`최대화한 셸 배경이 가운데가 아님 (${bx}, ${by})`); }
    await expectState("최대화", ["1", "*", "*", "*", "*", "*", "*"], { "독 숨김": 1, "활성 창": 1 });
    await press("창 복귀 1").catch((e) => fail(e.message)); await waitOpen(1); await page.waitForTimeout(1800); await snap("shell-restored");
    if ((await item2("창 최대", 1)) !== "0") fail("복귀 안 됨");
    await expectState("복귀", ["1", "*", "*", "*", "*", "*", "*"], { "독 숨김": 0 });
    // 끌기 범위(W2): 제목 표시줄을 독 아래로 끌어도 독 위에 멈춘다
    const [x, y] = await where("창 제목 1"); const [px, py] = await toPage(x, y); const [qx, qy] = await toPage(x, -200);
    await page.mouse.move(px, py); await page.mouse.down(); await page.mouse.move(qx, qy, { steps: 20 }); await page.waitForTimeout(300); await page.mouse.up();
    await page.waitForTimeout(600);
    const [, ty] = await where("창 제목 1"); const dockTop = -113 + 86 * 0.42 / 2;
    log("끌기 범위: 제목 y", ty.toFixed(1), "독 위 끝", dockTop.toFixed(1));
    if (ty - 10 < dockTop - 1) fail(`제목 표시줄이 독 아래로 감 (${ty})`);
    await snap("shell-drag-limit");
    { const [a, b2] = await where("창 제목 1"); const [p1, p2] = await toPage(a, b2); const [r1, r2] = await toPage(a + 40, 100);
      await page.mouse.move(p1, p2); await page.mouse.down(); await page.mouse.move(r1, r2, { steps: 20 }); await page.waitForTimeout(300); await page.mouse.up(); await page.waitForTimeout(600); }
  }

  // 전화 창 (셸 위로)
  await press("callIcon"); await waitOpen(3); await page.waitForTimeout(1500); await snap("phone-open"); await checkBounds(3, "phone-open");
  await press("전화 탭 키패드").catch((e) => fail(e.message)); await page.waitForTimeout(800); await snap("phone-keypad");
  // 셸 창 본문을 눌러 앞으로
  await press("창 본문 1", -150, 60).catch((e) => fail(e.message)); await page.waitForTimeout(1500); await snap("shell-front");
  // 문자 창
  await press("mesgIcon"); await waitOpen(4); await page.waitForTimeout(1500); await snap("messages-open"); await checkBounds(4, "messages-open");
  // 최소화·닫기
  await press("창 최소화 4"); await waitOpen(4, 2); await page.waitForTimeout(90); await snap("messages-minimizing");  // 620
  { const v = await page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), obj("opclAnim"));
    if (!v) log("최소화 애니 판이 안 보임(이미 끝났을 수 있음)"); }
  await page.waitForTimeout(800); await snap("messages-minimized");
  { // 되돌리기(620): 최소화된 창을 창 열기로 → 아이콘에서 창 자리로 커진 뒤 창이 돌아옴
    const id = project.messages.find((x) => x.name === "창 열기 4")?.id;
    if (id && project.messages.some((x) => x.name === "창 복원 애니 4")) {
      await page.evaluate((m) => { Entry.engine.raiseMessage(m); }, id); await page.waitForTimeout(150); await snap("messages-restoring");
      await waitOpen(4); await page.waitForTimeout(900); await snap("messages-restored");
      const anim = await page.evaluate((i) => Entry.container.getObject(i).entity.getVisible(), obj("opclAnim"));
      if (anim) fail("되돌린 뒤 애니 판이 남아 있음");
      await press("창 최소화 4"); await waitOpen(4, 2); await page.waitForTimeout(800);
    } }
  await press("창 닫기 3"); await waitOpen(3, 0); await page.waitForTimeout(1200); await snap("phone-closed");
  // 설정 → 음악
  await press("moreIcon"); await waitOpen(6); await page.waitForTimeout(2200); await snap("settings-open"); await checkBounds(6, "settings-open");
  if (obj("설정 위젯 스위치")) {  // 설정의 홈 위젯 켜기/끄기 (619)
    const shown = () => page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), obj("위젯 시계 카드"));
    await press("설정 위젯 스위치"); await page.waitForTimeout(600);
    const off = [await value("위젯 켜짐"), await shown(), await page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj("설정 위젯 스위치")),
      await page.evaluate((id) => Entry.container.getObject(id).entity.getBGColour(), obj("설정 위젯 스위치"))];
    await snap("settings-widgets-off");
    await press("설정 위젯 스위치"); await page.waitForTimeout(600);
    const on = [await value("위젯 켜짐"), await shown()];
    log("위젯 스위치", JSON.stringify(off), JSON.stringify(on));
    if (obj("설정 시계 형식 스위치")) {  // 설정 › 24시간 시계, 애니메이션 (619·621)
      const text = (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj(n));
      await press("설정 시계 형식 스위치"); await page.waitForTimeout(1200);
      const t24 = await text("트레이 시각"), w24 = await text("위젯 시각");
      log("24시간", t24, w24, await value("시계 24시간"));
      if (await value("시계 24시간") !== "1" || !/^\d{1,2}:\d{2}$/.test(t24) || !/^\d{1,2}:\d{2}$/.test(w24)) fail(`24시간 시계 "${t24}" "${w24}"`);
      await snap("settings-24h");
      await press("설정 시계 형식 스위치"); await page.waitForTimeout(800);
      if (!/^오[전후] /.test(await text("트레이 시각"))) fail("12시간으로 안 돌아옴");
      await press("설정 애니 스위치"); await page.waitForTimeout(300);
      if (await value("애니 켜짐") !== "0") fail("애니 끄기 안 됨");
      await press("창 최소화 6"); await page.waitForTimeout(60);
      const seen = await page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), obj("opclAnim"));
      await waitOpen(6, 2); log("애니 끔 최소화: 판 보임", seen);
      if (seen) fail("애니를 껐는데 판이 보임");
      await press("moreIcon"); await waitOpen(6); await page.waitForTimeout(600);
      await press("설정 애니 스위치"); await page.waitForTimeout(300);
      if (await value("애니 켜짐") !== "1") fail("애니 다시 켜기 안 됨");
    }
    if (off[0] !== "0" || off[1] || off[2] !== "○ 꺼짐" || String(off[3]).toLowerCase() !== "#5a6b86" || on[0] !== "1" || !on[1]) fail(`위젯 스위치 ${off} ${on}`);
  }
  await viaLauncher("음악").catch((e) => fail(e.message)); await waitOpen(2); await page.waitForTimeout(2500); await snap("music-open"); await checkBounds(2, "music-open");
  { // 음악 창 일시정지 단추 가운데(투명한 막대 사이) 누르기 (617)
    const before = await value("음악 상태"); await press("음악 startStop"); await page.waitForTimeout(700); const mid = await value("음악 상태");
    await press("음악 startStop"); await page.waitForTimeout(700); const after = await value("음악 상태");
    log("음악 창 단추", before, "→", mid, "→", after);
    if (obj("창 복귀 1") && (mid === before || after !== before)) fail(`음악 창 단추 가운데 누르기 ${before} → ${mid} → ${after}`); }
  // 음악 창 닫고(닫기 애니메이션), 런처 → HGAI
  await press("창 닫기 2"); await waitOpen(2, 0); await page.waitForTimeout(150); await snap("music-closing"); await page.waitForTimeout(1000);
  await viaLauncher("HGAI").catch((e) => fail(e.message)); await waitOpen(5); await page.waitForTimeout(2000); await snap("hgai-warning");
  { const [x, y] = await where("HGAI Warning"); const [px, py] = await toPage(x, y); await page.mouse.move(px, py, { steps: 6 }); await page.mouse.down(); await page.waitForTimeout(250); await page.mouse.up(); }
  await page.waitForTimeout(4000); await snap("hgai-intro");
  await page.waitForTimeout(6000); await snap("hgai-menu"); await checkBounds(5, "hgai-menu");
  // 전원
  await press("powerIcon"); await waitOpen(7); await page.waitForTimeout(1500); await snap("power-open"); await checkBounds(7, "power-open");
  // 모두 닫기 (닫기 애니메이션)
  for (const a of [7, 5, 6, 1]) { await press(`창 닫기 ${a}`).catch((e) => fail(e.message)); await page.waitForTimeout(900); }
  await page.waitForTimeout(1200); await snap("all-closed");
  await expectState("모두 닫은 뒤", ["0", "0", "0", "2", "0", "0", "0"], { "창 관리 중": 0 });
  // 왼쪽 아래 런처 (614): 열기 → 바깥 눌러 닫기 → 런처로 음악·HGAI 열기
  if (obj("런처 버튼")) {
    const launcher = async () => { await press("런처 버튼"); await page.waitForTimeout(700); };
    await launcher(); await snap("launcher-open"); await expectState("런처 열림", ["*", "*", "*", "*", "*", "*", "*"], { "런처 열림": 1 });
    { const [px, py] = await toPage(120, 60); await page.mouse.click(px, py); }
    await page.waitForTimeout(700); await snap("launcher-closed"); await expectState("바깥 눌러 닫음", ["*", "*", "*", "*", "*", "*", "*"], { "런처 열림": 0 });
    await launcher(); await press("런처 음악"); await waitOpen(2); await page.waitForTimeout(1500); await snap("launcher-music");
    await launcher(); await snap("launcher-over-window"); await press("런처 전화"); await waitOpen(3); await page.waitForTimeout(1500); await snap("launcher-phone");
    await expectState("런처로 연 뒤", ["0", "1", "1", "2", "0", "0", "0"], { "런처 열림": 0, "런처 움직임": 0 });
    log("런처 상태", JSON.stringify(await page.evaluate((ids) => ids.map((id) => Entry.variableContainer.getVariable(id).getValue()),
      ["런처 열림", "런처 움직임"].map((n) => project.variables.find((v) => v.name === n).id))));
  }
  // 트레이·독 표시점·알림·미니 플레이어 (616)
  if (obj("트레이")) {
    const ent = (n) => page.evaluate((id) => { const e = Entry.container.getObject(id).entity;
      return { visible: e.getVisible(), text: e.type === "textBox" ? e.getText() : null, alpha: e.effect?.alpha ?? 1 }; }, obj(n));
    const raise = (m) => page.evaluate((id) => { Entry.engine.raiseMessage(id); }, project.messages.find((x) => x.name === m).id);
    const clock = (await ent("트레이 시각")).text, day = (await ent("트레이 날짜")).text;
    if (!/^오[전후] \d{1,2}:\d{2}$/.test(clock)) fail(`트레이 시각 "${clock}"`);
    if (!/^\d{1,2}월 \d{1,2}일$/.test(day)) fail(`트레이 날짜 "${day}"`);
    log("트레이", clock, day);
    // 독 표시점: 전화 열림(보임), 문자 최소화(흐림), 셸 닫힘(숨김)
    const d3 = await ent("독 표시점 3"), d4 = await ent("독 표시점 4"), d1 = await ent("독 표시점 1");
    if (!d3.visible || d3.alpha < 0.9) fail(`독 표시점 3 ${JSON.stringify(d3)}`);
    if (!d4.visible || d4.alpha > 0.6) fail(`독 표시점 4 ${JSON.stringify(d4)}`);
    if (d1.visible) fail("독 표시점 1이 보임 (셸 닫힘)");
    await snap("tray-dots");
    // 알림: 문자 창이 최소화(앞에 없음)일 때 문자 도착 → 알림 → 눌러서 문자 창 열기
    await raise("문자 도착"); await page.waitForTimeout(700); await snap("toast");
    await expectState("알림 보임", ["*", "*", "*", "2", "*", "*", "*"], { "알림 보임": 1, "알림 앱": 4, "트레이 알림 수": 1 });
    await press("알림").catch((e) => fail(e.message)); await waitOpen(4); await page.waitForTimeout(1500); await snap("toast-opened");
    await expectState("알림 눌러 엶", ["*", "*", "*", "1", "*", "*", "*"], { "알림 보임": 0, "트레이 알림 수": 0, "활성 창": 4 });
    // 문자 창이 앞에 열려 있으면 알리지 않는다
    await raise("문자 도착"); await page.waitForTimeout(600);
    await expectState("앞의 창은 알림 없음", ["*", "*", "*", "*", "*", "*", "*"], { "알림 보임": 0 });
    // 미니 플레이어: 음악이 시작된 뒤 트레이에서 일시정지·재생
    if ((await value("음악 시작됨")) === "1") {
      if (!(await ent("트레이 재생")).visible) fail("트레이 재생 단추가 안 보임");
      const before = await value("음악 상태");
      await press("트레이 재생"); await page.waitForTimeout(1200); const mid = await value("음악 상태");
      await snap("tray-player");
      await press("트레이 재생"); await page.waitForTimeout(1200); const after = await value("음악 상태");
      log("미니 플레이어", before, "→", mid, "→", after);
      if (mid === before || after !== before) fail(`미니 플레이어 재생/정지 ${before} → ${mid} → ${after}`);
    } else log("미니 플레이어: 음악이 시작되지 않아 건너뜀");
  }
  // 런처 길게 누르기 = 창 전환 (617 묶음): 열린 창의 단추만
  if (obj("런처 셸 점")) {
    { const [x, y] = await where("런처 버튼"); const [px, py] = await toPage(x, y);
      await page.mouse.move(px, py, { steps: 6 }); await page.mouse.down(); await page.waitForTimeout(900); await page.mouse.up(); }
    await page.waitForTimeout(800); await snap("launcher-switch");
    await expectState("창 전환", ["*", "*", "*", "*", "*", "*", "*"], { "런처 열림": 1, "런처 전환": 1, "런처 길게": 0 });
    const vis = async (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), obj(n));
    const st = await stateOf();
    for (const [a, label] of [[1, "셸"], [2, "음악"], [3, "전화"], [4, "문자"], [5, "HGAI"], [6, "설정"], [7, "전원"]]) {
      const open = st.windows[a - 1] !== "0", v = await vis(`런처 ${label}`), d = await vis(`런처 ${label} 점`);
      if (v !== open || d !== open) fail(`창 전환 ${label}: 창 ${st.windows[a - 1]}, 단추 ${v}, 점 ${d}`);
    }
    { // 보이는 단추만 안쪽 호부터 차례로 (614 배치): theme rings로 같은 표를 만들어 맞춘다
      const L = JSON.parse(readFileSync(new URL("../patches/v0.4.7e/theme.json", import.meta.url), "utf8")).launcher;
      const labels = { 1: "셸", 2: "음악", 3: "전화", 4: "문자", 5: "HGAI", 6: "설정", 7: "전원", 8: "계산기", 9: "시계", 10: "메모" };
      const order = L.rings.flatMap(([, apps]) => apps);
      const shown = []; for (const a of order) if (obj(`런처 ${labels[a]}`) && await vis(`런처 ${labels[a]}`)) shown.push(a);
      const slots = []; let left = shown.length;
      for (const [r, apps] of L.rings) { const c = Math.min(left, apps.length); left -= c;
        for (let i = 0; i < c; i++) { const g = (90 - 90 / c * (i + 0.5)) * Math.PI / 180; slots.push([L.corner[0] + r * Math.cos(g), L.corner[1] + r * Math.sin(g)]); } }
      const got = []; for (const [j, a] of shown.entries()) { const [x, y] = await where(`런처 ${labels[a]}`); got.push([a, Math.round(x), Math.round(y)]);
        if (Math.hypot(x - slots[j][0], y - slots[j][1]) > 2) fail(`창 전환 배치 ${labels[a]}: (${x.toFixed(1)}, ${y.toFixed(1)}) ≠ (${slots[j].map((v) => v.toFixed(1))})`); }
      log("창 전환 배치", JSON.stringify(got));
    }
    await press("런처 음악"); await page.waitForTimeout(1500); await snap("launcher-switch-music");
    await expectState("창 전환으로 음악", ["*", "1", "*", "*", "*", "*", "*"], { "활성 창": 2, "런처 열림": 0 });
  }
  // 작은 앱 (618): 런처로 계산기·시계·메모 열기
  if (obj("계산기 화면")) {
    const text = (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj(n));
    const launch = async (label, a) => {
      await viaLauncher(label); await waitOpen(a); await page.waitForTimeout(1500);
    };
    // 계산기: 12 + 7 × 2 = 38 (누른 차례대로), 0.1 + 0.2 = 0.3, 1 ÷ 0 = 오류, ← 지우기
    await launch("계산기", 8); await checkBounds(8, "calc-open");
    const keys = async (seq) => { for (const k of seq) { await press(`계산기 단추 ${k}`); await page.waitForTimeout(150); } await page.waitForTimeout(250); };
    await keys(["1", "2", "+", "7", "×"]);
    if ((await text("계산기 식")).trim() !== "19 ×") fail(`계산기 식 "${await text("계산기 식")}"`);
    await keys(["2", "="]); const r1 = await value("계산 화면"); await snap("calc-38");
    await keys(["C", ".", "1", "+", "0", ".", "2", "="]); const r2 = await value("계산 화면");
    await keys(["1", "÷", "0", "="]); const r3 = await value("계산 화면");
    await keys(["C", "4", "5", "6", "←"]); const r4 = await value("계산 화면");
    log("계산기", r1, r2, r3, r4);
    if (r1 !== "38" || r2 !== "0.3" || r3 !== "오류" || r4 !== "45") fail(`계산기 ${r1} ${r2} ${r3} ${r4}`);
    // 시계: 시각 형식, 스톱워치 1초쯤, 타이머 10초 → 알림 → 눌러 시계 창
    await launch("시계", 9); await checkBounds(9, "clock-open");
    const big = await text("시계 시각");
    if (!/^오[전후] \d{1,2}:\d{2}:\d{2}$/.test(big)) fail(`시계 시각 "${big}"`);
    await press("시계 스톱워치 시작"); await page.waitForTimeout(1200); await press("시계 스톱워치 시작");
    await page.waitForTimeout(300); const swText = await text("시계 스톱워치");
    const swv = Number(await value("스톱워치 누적"));
    log("시계", big, "스톱워치", swText, swv.toFixed(2));
    if (!(swv > 0.8 && swv < 2.5) || !/^0:0[12]\.\d$/.test(swText)) fail(`스톱워치 ${swText} ${swv}`);
    await press("시계 타이머 0"); await press("시계 타이머 10초"); await page.waitForTimeout(300);
    if ((await text("시계 타이머")) !== "0:10") fail(`타이머 설정 "${await text("시계 타이머")}"`);
    await press("시계 타이머 시작"); await page.waitForTimeout(2500); await snap("clock-timer");
    log("타이머 남은", await text("시계 타이머"));
    await press("창 최소화 9"); await waitOpen(9, 2);
    { const t0 = Date.now(); while (Date.now() - t0 < 12_000 && await value("알림 앱") !== "9") await page.waitForTimeout(200); }
    await page.waitForTimeout(800); await snap("timer-toast");
    if (await value("알림 앱") !== "9" || await value("타이머 상태") !== "0") fail(`타이머 알림 ${await value("알림 앱")} ${await value("타이머 상태")}`);
    if ((await text("알림 제목")) !== "타이머") fail(`알림 제목 "${await text("알림 제목")}"`);
    await press("알림"); await waitOpen(9); await page.waitForTimeout(800);
    await expectState("타이머 알림으로 시계", [], { "활성 창": 9 });
    // 메모: notes.txt 내용, 줄 추가(묻기 답), 마지막 줄 지우기, 셸과 같은 파일
    await launch("메모", 10); await checkBounds(10, "notes-open");
    const before = await text("메모 내용");
    const answer = async (t) => { await page.waitForTimeout(500);
      await page.evaluate((t) => { Entry.stage.inputField.value(t); Entry.dispatchEvent("canvasInputComplete"); }, t);
      await page.waitForTimeout(900); };
    await press("메모 줄 추가"); await answer("장보기: 우유");
    await press("메모 줄 추가"); await answer("숙제 하기");
    const after = await text("메모 내용"); await snap("notes-added");
    if (!after.endsWith("장보기: 우유\n숙제 하기")) fail(`메모 추가 "${after}"`);
    await press("메모 마지막 줄"); await page.waitForTimeout(800);
    { const t0 = Date.now(); while (Date.now() - t0 < 4000 && (await text("메모 내용")).includes("숙제")) await page.waitForTimeout(200); }  // 표시 스레드가 늦을 때
    const popped = await text("메모 내용");
    if (!popped.endsWith("장보기: 우유") || popped.includes("숙제")) fail(`마지막 줄 지우기 "${popped}"`);
    const file = await page.evaluate(([p, c]) => { const P = Entry.variableContainer.getList(p).getArray().map((x) => x.data);
      const C = Entry.variableContainer.getList(c).getArray().map((x) => x.data); return C[P.indexOf("/home/guest/notes.txt")]; },
      [listId("셸 FS 경로"), listId("셸 FS 내용")]);
    log("메모", JSON.stringify(before.slice(0, 40)), "→ 파일 끝", JSON.stringify(String(file).slice(-30)));
    if (!String(file).endsWith("рд장보기: 우유")) fail(`notes.txt "${file}"`);
    await snap("notes-popped");
  }
  // 파일 관리자 (623): 런처로 열기, /home/guest 목록, 파일 보기, 위로
  if (obj("파일 경로")) {
    const txt = (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj(n));
    const vis = (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getVisible(), obj(n));
    const rowsNow = async () => { const r = []; for (let i = 1; i <= 6; i++) if (await vis(`파일 줄 ${i}`)) r.push(await txt(`파일 줄 ${i}`)); return r; };
    await viaLauncher("파일"); await waitOpen(11); await page.waitForTimeout(2500); await snap("files-open"); await checkBounds(11, "files-open");
    const home = await rowsNow(); log("파일 /home/guest", JSON.stringify(home), await txt("파일 경로"));
    if (!home.includes("notes.txt") || !home.includes("readme.txt")) fail(`파일 목록 ${JSON.stringify(home)}`);
    await press(`파일 줄 ${home.indexOf("readme.txt") + 1}`); await page.waitForTimeout(800);
    const body = await txt("파일 보기"); await snap("files-view"); log("파일 보기", JSON.stringify(body.slice(0, 60)), await txt("파일 경로"));
    if (!(await vis("파일 보기")) || (await txt("파일 경로")) !== "/home/guest/readme.txt") fail("readme.txt 보기 안 됨");
    await press("파일 위로"); await page.waitForTimeout(600);
    await press("파일 위로"); await page.waitForTimeout(1500);
    const up = await rowsNow(); log("파일 위로", await txt("파일 경로"), JSON.stringify(up));
    if ((await txt("파일 경로")) !== "/home" || !up.includes("guest/")) fail(`위로 ${await txt("파일 경로")} ${JSON.stringify(up)}`);
    await press(`파일 줄 ${up.indexOf("guest/") + 1}`); await page.waitForTimeout(1500);
    if ((await txt("파일 경로")) !== "/home/guest") fail("폴더 들어가기 안 됨");
    await snap("files-back");
  }
  // 날씨 앱 (624): 런처로 열기, 도시 바꾸기. Tess는 외부 요청을 막아 "정보 없음"만 확인할 수 있다
  if (obj("날씨 도시")) {
    const txt = (n) => page.evaluate((id) => Entry.container.getObject(id).entity.getText(), obj(n));
    await viaLauncher("날씨"); await waitOpen(12); await page.waitForTimeout(2500); await snap("weather-open"); await checkBounds(12, "weather-open");
    const first = [await txt("날씨 도시"), await txt("날씨 오늘 하늘"), await txt("날씨 오늘 기온"), await txt("날씨 내일 카드")];
    log("날씨 앱", JSON.stringify(first));
    if (first[0] !== "서울" || first[1] !== "날씨 정보 없음" || !first[3].includes("정보 없음")) fail(`날씨 앱 ${JSON.stringify(first)}`);
    await press("날씨 다음 도시"); await page.waitForTimeout(800);
    const busan = await txt("날씨 도시"); await press("날씨 이전 도시"); await page.waitForTimeout(400);
    await press("날씨 이전 도시"); await page.waitForTimeout(800); const jeju = await txt("날씨 도시");
    log("날씨 도시 바꾸기", busan, jeju); await snap("weather-city");
    if (busan !== "부산" || jeju !== "제주") fail(`도시 바꾸기 ${busan} ${jeju}`);
  }
  await dateEvent();
  log("창 상태", JSON.stringify(await page.evaluate((id) => Entry.variableContainer.getList(id).getArray().map((x) => x.data), listId("창 열림"))));
  // 다시 켜기(reboot): 로딩 막대가 다시 비어서 시작하는지 (506, 사용자 보고 "로딩 바가 잠깐 이상해짐")
  if (process.env.HIGRA_REBOOT !== "0") {
    await press("shellIcon"); await waitOpen(1); await page.waitForTimeout(1500);
    await page.keyboard.type("reboot", { delay: 70 }); await page.keyboard.press("Enter");
    const t0 = Date.now();
    while (Date.now() - t0 < 15_000 && (await page.evaluate(() => Entry.scene.selectedScene.name)) !== "boot") await page.waitForTimeout(50);
    log("reboot 뒤 장면", await page.evaluate(() => Entry.scene.selectedScene.name), ((Date.now() - t0) / 1000).toFixed(1), "초");
    const seen = await sampleBar("다시 켤 때 로딩 막대", 3000); await snap("rebooted");
    if (!seen.length) fail("다시 켤 때 로딩 막대가 안 보임");
  }
} catch (e) {
  fail("중단: " + e.message); await snap("failed");
} finally {
  log("작품 오류", errors.length, JSON.stringify(errors.slice(0, 8)), "막은 외부 요청", blocked);
  const soundOffset = recordSound ? await saveSound() : null;
  await context.close(); await browser.close(); await server.close?.();
  const vids = readdirSync(out).filter((f) => f.endsWith(".webm") && f !== "audio.webm");
  if (vids.length) renameSync(path.join(out, vids[0]), path.join(out, "demo.webm"));
  log("video", vids.length ? "demo.webm" : "none");
  if (vids.length && soundOffset !== null) {  // 소리 합치기: 녹음이 영상보다 늦게 시작한 만큼 뒤로
    const { spawnSync } = await import("node:child_process");
    const r = spawnSync("ffmpeg", ["-loglevel", "error", "-y", "-i", path.join(out, "demo.webm"),
      "-itsoffset", String(Math.max(0, soundOffset)), "-i", path.join(out, "audio.webm"),
      "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
      "-c:a", "aac", "-b:a", "128k", path.join(out, "demo-sound.mp4")]);
    log("소리", r.status === 0 ? `demo-sound.mp4 (녹음 시작 ${soundOffset.toFixed(2)}초)` : `합치기 실패 ${String(r.stderr).slice(0, 200)}`);
  } else if (recordSound) log("소리: 녹음된 소리 없음");
  const report = { failures, errors, blocked_requests: blocked, overflow, steps };
  writeFileSync(path.join(out, "report.json"), JSON.stringify(report, null, 2));
  log(failures.length || errors.length ? `실패 ${failures.length}, 작품 오류 ${errors.length}` : "모든 단계 통과");
  process.exit(failures.length || errors.length ? 1 : 0);
}
