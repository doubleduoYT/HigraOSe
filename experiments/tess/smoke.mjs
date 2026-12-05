import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { performance } from "node:perf_hooks";

const [upstream, playwright, browserPath, ...roots] = process.argv.slice(2);
if (!upstream || !playwright || !browserPath || roots.length !== 2) {
  throw new Error("usage: node smoke.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM ORIGINAL_TREE REBUILT_TREE");
}
const from = (directory, name) => import(pathToFileURL(path.resolve(directory, name)));
const { serveProject } = await from(upstream, "packages/player/index.ts");
const { serveVm } = await from(upstream, "packages/tessvm/index.ts");
const { chromium } = await from(".", playwright);
const trials = Number(process.env.TESS_TRIALS ?? 1);
const template = readFileSync(path.join(upstream, "packages/player/src/template.ts"), "utf8");
const vendor = new Map();
for (const url of new Set(template.match(/https:\/\/cdn\.jsdelivr\.net\/npm\/[^'"]+/g))) {
  const body = execFileSync("curl", ["-fsSL", "--max-time", "20", url], { maxBuffer: 16 * 1024 * 1024 });
  vendor.set(url, { body, contentType: url.endsWith(".css") ? "text/css" : "application/javascript" });
}

const browser = await chromium.launch({
  executablePath: browserPath, args: ["--no-sandbox", "--enable-unsafe-swiftshader"],
});

try {
  for (const [index, root] of roots.entries()) {
    const project = JSON.parse(readFileSync(path.join(root, "temp/project.json"), "utf8"));
    const urls = new Set(project.objects.flatMap(({ sprite }) =>
      [...(sprite?.pictures ?? []), ...(sprite?.sounds ?? [])].map((item) => item.fileurl),
    ));
    const assets = [...urls].filter((url) =>
      typeof url === "string" && /^temp\/(?:[\w.-]+\/)*[\w.-]+$/.test(url) &&
      !url.split("/").some((part) => part === "." || part === "..") &&
      existsSync(path.join(root, url)),
    ).map((target) => ({ target, source: path.resolve(root, target) }));
    for (const [runtime, serve] of [["EntryJS", serveProject], ["TessVM", serveVm]]) {
      let server;
      const target = index === 0 ? "original" : "rebuilt";
      try {
        server = await serve({ project, assets, assetDirs: [], name: target,
          cwd: upstream, port: 0, reload: false });
        for (let trial = 1; trial <= trials; trial++) {
          const page = await browser.newPage();
          const errors = [];
          const failed = new Set();
          const blocked = new Set();
          const origin = new URL(server.url).origin;
          page.on("pageerror", (error) => errors.push(error.message));
          page.on("response", (response) => {
            if (response.status() >= 400) failed.add(new URL(response.url()).pathname);
          });
          await page.route("**/*", (route) => {
            const url = new URL(route.request().url());
            if (url.origin === origin && !url.pathname.startsWith("/api/")) return route.continue();
            if (vendor.has(url.href) && route.request().method() === "GET") {
              return route.fulfill({ ...vendor.get(url.href), headers: { "access-control-allow-origin": "*" } });
            }
            blocked.add(url.hostname || url.protocol);
            return route.abort();
          });
          const session = await page.context().newCDPSession(page);
          await session.send("Performance.enable");
          const sample = { target, runtime, trial };
          try {
            const start = performance.now();
            await page.goto(server.url, { waitUntil: "domcontentloaded", timeout: 25_000 });
            if (runtime === "EntryJS") {
              await page.waitForFunction(() => window.Entry?.scene?.selectedScene && document.querySelector("canvas"),
                null, { timeout: 20_000 });
            } else {
              await page.locator("#tessvm-start:enabled").waitFor({ timeout: 20_000 });
            }
            sample.ready_ms = Math.round(performance.now() - start);
            const press = performance.now();
            await page.locator(runtime === "EntryJS" ? "#start-gate" : "#tessvm-start").click({ timeout: 4_000 });
            if (runtime === "EntryJS") {
              await page.locator("#start-gate").waitFor({ state: "detached", timeout: 13_000 });
            } else {
              await page.locator("#tessvm-cover").waitFor({ state: "hidden", timeout: 13_000 });
            }
            sample.start_gate_ms = Math.round(performance.now() - press);
            const render = await page.evaluate(() => new Promise((resolve) => {
              let frames = 0;
              const begin = performance.now();
              function next() {
                frames++;
                if (performance.now() - begin < 2_000) requestAnimationFrame(next);
                else resolve({ frames, duration: performance.now() - begin });
              }
              requestAnimationFrame(next);
            }));
            sample.browser_raf_fps = Math.round(render.frames * 1000 / render.duration);
            sample.canvas_count = await page.locator("canvas").count();
            const { metrics } = await session.send("Performance.getMetrics");
            sample.js_heap_bytes = metrics.find(({ name }) => name === "JSHeapUsedSize")?.value;
          } catch (error) {
            sample.failure = error.message.split("\n")[0];
          } finally {
            sample.runner_error = await page.locator("#fallback-reason, #tessvm-error").textContent({ timeout: 500 }).catch(() => null);
            sample.page_errors = [...new Set(errors)];
            sample.failed_url_count = failed.size;
            sample.failed_url_samples = [...failed].slice(0, 3);
            sample.blocked_hosts = [...blocked];
            console.log(JSON.stringify(sample));
            await page.close();
          }
        }
      } catch (error) {
        console.log(JSON.stringify({ target, runtime, failure: error.message }));
      } finally {
        await server?.close();
      }
    }
  }
} finally {
  await browser.close();
}
