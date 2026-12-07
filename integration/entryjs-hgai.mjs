// Run native HGAI blocks in the pinned local EntryJS player; no official .ent import.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import assert from "node:assert/strict";

const [upstream, playwright, chromiumPath, root] = process.argv.slice(2);
if (!root) throw new Error("usage: node entryjs-hgai.mjs TESS_DIR PLAYWRIGHT_ENTRY CHROMIUM EXTRACTED_TREE");
let server;
let browser;
let restoreCompute;
try {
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

  server = await serveProject({ project, assets, assetDirs: [], name: "hgai-runtime",
    cwd: upstream, port: 0, reload: false });
  const args = process.env.HGAI_SOFTWARE_CANVAS === "1"
    ? ["--disable-gpu", "--disable-accelerated-2d-canvas"]
    : [];
  browser = await chromium.launch({ executablePath: chromiumPath, args });
  const page = await browser.newPage();
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Performance.enable");
  const heapBytes = async () => (await cdp.send("Performance.getMetrics")).metrics
    .find(({ name }) => name === "JSHeapUsedSize")?.value ?? null;
  let runtimeErrors = 0;
  page.on("pageerror", () => runtimeErrors++);
  page.on("console", (event) => {
    if (/Runtime Error:/i.test(event.text())) runtimeErrors++;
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
  const searchNumber = variable("검색 번호");
  const midpoint = 2399;
  const originalKeys = (chunk) => [`원본 질문 ${chunk}`, `원본 답변 ${chunk}`].map(variable);
  const normalizedKeys = ["정규화 키 1", "정규화 인덱스 1"].map(variable);
  const lists = project.variables.filter((item) => item.variableType === "list" && item.id !== dialog)
    .map((item) => item.id);
  const scene = async (name) => page.evaluate((id) => {
    Entry.scene.selectScene(Entry.scene.getSceneById(id));
    Entry.engine.fireEvent("when_scene_start");
  }, project.scenes.find((item) => item.name === name).id);
  const timeout = Number(process.env.HGAI_TIMEOUT_MS ?? 240_000);
  assert.ok(Number.isFinite(timeout) && timeout > 0);
  const generationVars = ["V7_POS", "V7_PROMPTI", "V7_MODE", "찾음", "V7_SUBI", "V7_DELI"].map(variable);
  const ready = () => page.waitForFunction(() => Entry.stage.inputField && !Entry.stage.inputField._isHidden,
    null, { timeout });
  const snapshot = () => page.evaluate((ids) => ids.map((id) =>
    Entry.variableContainer.getList(id)?.getArray().length ?? null), lists);
  async function ask(value, turbo = false, sampleDelayMs = 0) {
    await ready();
    await page.evaluate(({ value, turbo, sampleDelayMs, dialog, position, promptIndex }) => {
      cancelAnimationFrame(window.hgaiTurn?.frame);
      clearTimeout(window.hgaiTurn?.sampleTimer);
      const state = { started: performance.now(), hidden: false, ticks: 0, scriptTicks: 0, scriptMs: 0, turbo };
      window.hgaiTurn = state;
      const elapsed = () => Math.round(performance.now() - state.started);
      const field = Entry.stage.inputField;
      const rows = () => Entry.variableContainer.getList(dialog).getArray();
      const previousQuestionRow = rows().at(-2);
      const sample = () => {
        state.ticks++;
        state.hidden ||= field._isHidden;
        const list = rows();
        const answer = String(list.at(-1)?.data ?? "");
        const questionRow = list.at(-2);
        const questionMatches = questionRow !== previousQuestionRow &&
          questionRow?.data === "[USER] " + value;
        if (state.hidden && questionMatches) {
          if (answer.startsWith("[HGAI/G] ")) {
            if (state.generationStartMs === undefined) {
              state.generationStartMs = elapsed();
              state.searchTicks = state.scriptTicks;
              state.searchScriptMs = Math.round(state.scriptMs);
              state.initialProgress = [position, promptIndex].map((id) =>
                Number(Entry.variableContainer.getVariable(id).getValue()));
            }
            const body = answer.slice("[HGAI/G] ".length);
            if (body.replace(/▌$/, "").length) state.firstPieceMs ??= elapsed();
            if (body.length && !body.endsWith("▌")) state.nonCursorObservedMs ??= elapsed();
          }
          if (!field._isHidden && /^\[HGAI(?:\/[G~R])?\] /.test(answer) &&
              answer !== "[HGAI] 생각 중▌" && !answer.endsWith("▌")) {
            state.inputReadyMs = elapsed();
            return;
          }
        }
        if (!value && !field._isHidden && state.hidden) return;
        state.frame = requestAnimationFrame(sample);
      };
      field.value(value);
      Entry.dispatchEvent("canvasInputComplete");
      state.hidden = field._isHidden;
      if (sampleDelayMs) state.sampleTimer = setTimeout(sample, sampleDelayMs);
      else sample();
    }, { value, turbo, sampleDelayMs, dialog, position: generationVars[0], promptIndex: generationVars[1] });
  }

  async function result(expected, prefix = "[HGAI] ") {
    try {
      await page.waitForFunction(() => window.hgaiTurn.inputReadyMs !== undefined, null, { timeout });
    } catch (error) {
      if (error.name === "TimeoutError") {
        const state = await page.evaluate((ids) => ({
          ...window.hgaiTurn,
          counters: ids.map((id) => Number(Entry.variableContainer.getVariable(id).getValue())),
          elapsedMs: Math.round(performance.now() - window.hgaiTurn.started),
        }), generationVars);
        console.log(JSON.stringify({ ...state, heapBytes: await heapBytes() }));
      }
      throw error;
    }
    const observation = await page.evaluate(({ dialog, mode, found, searchNumber, expected, prefix }) => {
      const rows = Entry.variableContainer.getList(dialog).getArray();
      const answer = String(rows.at(-1)?.data ?? "");
      const { generationStartMs, firstPieceMs, nonCursorObservedMs, inputReadyMs, ticks,
        scriptTicks, scriptMs, searchTicks, searchScriptMs, turbo } = window.hgaiTurn;
      return {
        match: expected === undefined || answer === prefix + expected,
        hasPrefix: answer.startsWith(prefix),
        bodyLength: answer.slice(prefix.length).trim().length,
        rows: rows.length,
        mode: Number(Entry.variableContainer.getVariable(mode).getValue()),
        found: Number(Entry.variableContainer.getVariable(found).getValue()),
        searchNumber: Number(Entry.variableContainer.getVariable(searchNumber).getValue()),
        generationStartMs, firstPieceMs, nonCursorObservedMs, inputReadyMs, sampleFrames: ticks,
        turbo, scriptTicks, scriptMs: Math.round(scriptMs), searchTicks, searchScriptMs,
      };
    }, { dialog, mode, found, searchNumber, expected, prefix });
    console.log(JSON.stringify({ ...observation, heapBytes: await heapBytes() }));
    return observation;
  }

  async function withEdits(edits, run) {
    await page.evaluate((edits) => {
      const rows = edits.map(({ id, offset, values }) => {
        const list = Entry.variableContainer.getList(id).getArray();
        if (!Number.isInteger(offset) || offset < 0 || offset + values.length > list.length) {
          throw new Error("Fixture does not fit the expected table");
        }
        return { list, offset, values };
      });
      window.hgaiRestore = rows.map(({ list, offset, values }) => ({
        list, offset, values: values.map((_, index) => list[offset + index].data),
      }));
      for (const { list, offset, values } of rows) {
        values.forEach((value, index) => { list[offset + index].data = value; });
      }
    }, edits);
    try {
      return await run();
    } finally {
      await page.evaluate(() => {
        for (const { list, offset, values } of window.hgaiRestore) {
          values.forEach((value, index) => { list[offset + index].data = value; });
        }
        delete window.hgaiRestore;
      });
    }
  }

  const midpointSearchNumber = 4800 + midpoint + 1;
  function fixture(question, answer, run) {
    const ids = [...originalKeys(2), ...normalizedKeys];
    const values = [question, answer, question, midpointSearchNumber];
    return withEdits(ids.map((id, i) => ({ id, offset: midpoint, values: [values[i]] })), run);
  }
  async function submit(value, expected, prefix, turbo = false) {
    await ask(value, turbo);
    return result(expected, prefix);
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
  const chatScene = project.scenes.find((item) => item.name === "HGAI4").id;
  const chat = project.objects.find((item) => item.scene === chatScene && item.name === "HGAI2");
  await page.evaluate((id) => {
    const object = Entry.container.getObject(id);
    const compute = Entry.engine.computeFunction;
    const stockTurbo = Entry.isTurbo;
    const probe = { chatCalls: 0, otherCalls: 0, flagLeaks: 0 };
    window.hgaiComputeProbe = probe;
    window.hgaiRestoreCompute = () => { Entry.engine.computeFunction = compute; };
    Entry.engine.computeFunction = function (candidate) {
      if (Entry.isTurbo !== stockTurbo) probe.flagLeaks++;
      const state = window.hgaiTurn;
      if (candidate !== object) {
        probe.otherCalls++;
        try {
          return compute.call(this, candidate);
        } finally {
          if (Entry.isTurbo !== stockTurbo) probe.flagLeaks++;
        }
      }
      probe.chatCalls++;
      if (!state || state.inputReadyMs !== undefined) return compute.call(this, candidate);
      const start = performance.now();
      const previousTurbo = Entry.isTurbo;
      if (state.turbo) Entry.isTurbo = true;
      try {
        return compute.call(this, candidate);
      } finally {
        if (state.turbo) Entry.isTurbo = previousTurbo;
        if (Entry.isTurbo !== stockTurbo) probe.flagLeaks++;
        state.scriptTicks++;
        state.scriptMs += performance.now() - start;
      }
    };
  }, chat.id);
  restoreCompute = () => page.evaluate(() => window.hgaiRestoreCompute());
  const computeProbe = () => page.evaluate(() => window.hgaiComputeProbe);
  const lengths = await snapshot();
  const cases = [];
  const compareSchedulers = process.env.HGAI_COMPARE_SCHEDULERS === "1";
  const only = process.env.HGAI_ONLY;
  async function check(name, run, comparison = false) {
    if (comparison !== compareSchedulers || (only && !name.includes(only)) ||
        (!only && (name.startsWith("scheduler reverse-order") || name.startsWith("numeric text")))) return;
    console.log("RUN " + name);
    try {
      await run();
      cases.push(true);
      console.log("PASS " + name);
    } catch (error) {
      cases.push(false);
      // The private browser page may supply values in exception diagnostics.
      console.log("FAIL " + name + (error.name === "TimeoutError" ? " (timeout)" : ""));
      await page.evaluate(() => {
        if (window.hgaiTurn) {
          cancelAnimationFrame(window.hgaiTurn.frame);
          clearTimeout(window.hgaiTurn.sampleTimer);
          window.hgaiTurn.turbo = false;
        }
      });
      await scene("home");
      await scene("HGAI4");
      await ready();
    }
  }
  await check("existing exact lookup", async () => {
    const stored = (id) => project.variables.find((item) => item.id === id).array[midpoint].data;
    const keys = originalKeys(2);
    const actual = await submit(stored(keys[0]), String(stored(keys[1])));
    assert.ok(actual.match && actual.found === 1 && actual.mode === 1);
    assert.equal(actual.searchNumber, midpointSearchNumber);
  });
  const question = "syntheticruntimekey";
  const answer = "Synthetic runtime response";
  await check("Korean exact and repeated lookup", () =>
    fixture("가상점검전용질문", "합성테스트답변", async () => {
      const first = await submit("가상점검전용질문", "합성테스트답변");
      const second = await submit("가상점검전용질문", "합성테스트답변");
      assert.ok([first, second].every((row) => row.match && row.found === 1 && row.mode === 1));
      assert.equal(second.rows, first.rows + 2);
    }));
  await check("English exact lookup", () => fixture(question, answer, async () => {
    const actual = await submit(question, answer);
    assert.ok(actual.match && actual.found === 1 && actual.mode === 1);
  }));
  await check("normalized similar question", () => fixture(question, answer, async () => {
    const actual = await submit("SYNTHETICRUNTIMEKEY!", answer);
    assert.ok(actual.match && actual.hasPrefix && actual.mode === 3);
    assert.equal(actual.searchNumber, midpointSearchNumber);
  }));
  async function expectRoute(input, expected, expectedMode, prefix, index = 0) {
    const actual = await submit(input, expected, prefix);
    assert.ok(actual.match && actual.found === 1);
    assert.equal(actual.mode, expectedMode);
    assert.equal(actual.searchNumber, index);
  }

  await check("route arithmetic and exact precedence", async () => {
    const input = "317+29";
    await withEdits(originalKeys(1).map((id, i) => ({
      id, offset: midpoint, values: [i ? answer : input],
    })), () => expectRoute(input, answer, 1, "[HGAI] ", midpoint + 1));
    await expectRoute(input, "계산하면 346다냥", 2);
    await expectRoute("31 빼기 47", "계산하면 -16다냥", 2);
    await expectRoute("113 곱하기 19", "계산하면 2147다냥", 2);
    await expectRoute("917 나누기 4", "계산하면 229.25다냥", 2);
    await expectRoute("917/0", "0으로는 나눌 수 없다냥", 2);
  });

  function routeFixture(columns, key, run, offset = midpoint) {
    return withEdits([
      { id: originalKeys(2)[1], offset: midpoint, values: [answer] },
      { id: variable(columns[0]), offset, values: [key] },
      { id: variable(columns[1]), offset, values: [midpointSearchNumber] },
    ], run);
  }

  await check("route canonical meaning", () =>
    routeFixture(["의미 키 1", "의미 인덱스 1"], "qvcanonicalprobe", () =>
      expectRoute("qvcanonicalprobe 설명해줘", answer, 4, "[HGAI] ", midpointSearchNumber)));

  await check("route typo deletion", () =>
    routeFixture(["오타 키 1", "오타 인덱스 1"], "qvzk", () =>
      expectRoute("xqvzk", answer, 5, "[HGAI/~] ", midpointSearchNumber)));

  await check("route RAG keyword", () =>
    routeFixture(["RAG 핵심 용어", "RAG 답변 인덱스"], "qvragprobe", () =>
      expectRoute("qvragprobe 확인", answer, 6, "[HGAI/R] ", midpointSearchNumber), 0));

  await check("numeric text answer preserves digits", async () => {
    for (const digits of ["42", "007"]) {
      await fixture(question, digits, () => expectRoute(question, digits, 1, "[HGAI] ", midpointSearchNumber));
    }
  });

  await check("numeric text exact key uses lexical partition", async () => {
    const input = "314159";
    await withEdits(originalKeys(1).map((id, i) => ({
      id, offset: midpoint, values: [i ? answer : input],
    })), () => expectRoute(input, answer, 1, "[HGAI] ", midpoint + 1));
  });

  await check("numeric text typo keys use lexical partition and deletion", async () => {
    for (const [key, input] of [["627", "x627"], ["1234", "12x34"]]) {
      await routeFixture(["오타 키 1", "오타 인덱스 1"], key, () =>
        expectRoute(input, answer, 5, "[HGAI/~] ", midpointSearchNumber));
    }
  });

  await check("sorted synthetic exact lookup across partition boundaries", async () => {
    const partitions = [4800, 4800, 1096].map((count, chunk) => {
      const stem = ["1probe", "aprobe", "힣probe"][chunk];
      const questions = Array.from({ length: count }, (_, i) => stem + String(i).padStart(4, "0"));
      if (chunk === 0) questions[count - 1] = "7-3";
      if (chunk === 1) questions[count - 1] = "잠 온다";
      assert.ok(questions.every((key, index) => index === 0 || key > questions[index - 1]));
      return { questions, answers: questions.map((_, i) => `Synthetic partition ${chunk + 1} row ${i + 1}`) };
    });
    await withEdits(partitions.flatMap(({ questions, answers }, chunk) =>
      originalKeys(chunk + 1).map((id, i) => ({ id, offset: 0, values: i ? answers : questions }))), async () => {
      for (const [chunk, { questions, answers }] of partitions.entries()) {
        for (const index of [0, questions.length - 1]) {
          const actual = await submit(questions[index], answers[index]);
          assert.ok(actual.match && actual.mode === 1);
          assert.equal(actual.searchNumber, chunk * 4800 + index + 1);
        }
      }
    });
  });
  const rowCount = () => page.evaluate((id) => Entry.variableContainer.getList(id).getArray().length, dialog);
  await check("blank native input does not submit", async () => {
    const before = await rowCount();
    await ask("");
    await page.waitForTimeout(500);
    assert.equal(await rowCount(), before);
    await ready();
  });
  async function compareGeneratedAnswers(question, firstTurbo, secondTurbo) {
    const complete = (turn) => turn.hasPrefix && turn.mode === 0 && turn.bodyLength > 0 &&
      turn.generationStartMs <= turn.firstPieceMs && turn.firstPieceMs <= turn.nonCursorObservedMs &&
      turn.nonCursorObservedMs <= turn.inputReadyMs && turn.searchTicks > 0 &&
      turn.scriptTicks >= turn.searchTicks;
    const beforeLists = await snapshot();
    const beforeTurbo = await page.evaluate(() => Boolean(Entry.isTurbo));
    assert.equal(beforeTurbo, false, "Expected stock scheduling at the start of the case");
    const first = await submit(question, undefined, "[HGAI/G] ", firstTurbo);
    assert.ok(complete(first));
    assert.deepEqual(await snapshot(), beforeLists);
    await page.evaluate((id) => {
      window.hgaiComparisonAnswer = Entry.variableContainer.getList(id).getArray().at(-1).data;
    }, dialog);
    try {
      const second = await submit(question, undefined, "[HGAI/G] ", secondTurbo);
      assert.ok(complete(second));
      assert.deepEqual(await snapshot(), beforeLists);
      assert.ok(await page.evaluate((id) => !Entry.isTurbo && window.hgaiComparisonAnswer ===
        Entry.variableContainer.getList(id).getArray().at(-1).data, dialog));
    } finally {
      await page.evaluate(() => { delete window.hgaiComparisonAnswer; });
    }
  }
  await check("unknown question generated locally", () => compareGeneratedAnswers("§", false, false));
  for (const [label, input, inVocabulary, turboFirst] of [
    ["symbol", "§", false, true],
    ["Korean unknown-token", "뛟", false, false],
    ["Korean vocabulary", "졸", true, false],
  ]) {
    const compareOrder = async (firstTurbo) => {
      const vocabulary = project.variables.find((item) => item.name === "V7_input_chars").array;
      assert.equal(vocabulary.some(({ data }) => data === input), inVocabulary);
      await compareGeneratedAnswers(input, firstTurbo, !firstTurbo);
    };
    await check(`scheduler comparison ${label}`, () => compareOrder(turboFirst), true);
    await check(`scheduler reverse-order ${label}`, () => compareOrder(!turboFirst), true);
  }
  async function checkBackDuringGeneration(turbo = false) {
    await ask("zqxvjjqzx", turbo);
    await page.waitForFunction((ids) => {
      const start = window.hgaiTurn.initialProgress;
      return start && ids.some((id, index) =>
        Number(Entry.variableContainer.getVariable(id).getValue()) > Number(start[index]));
    }, generationVars.slice(0, 2), { timeout });
    const back = project.objects.find((item) => item.name === "backButton6" && item.scene === chatScene);
    await page.evaluate((id) => {
      cancelAnimationFrame(window.hgaiTurn.frame);
      window.hgaiTurn.turbo = false;
      window.hgaiBackStarted = performance.now();
      Entry.engine.fireEventOnEntity("when_object_click_canceled", Entry.container.getObject(id).entity);
    }, back.id);
    await page.waitForFunction((id) => Entry.scene.selectedScene.id === id,
      project.scenes.find((item) => item.name === "more").id, { timeout });
    const stable = (capture) => page.evaluate(({ dialog, ids, capture }) => {
      const state = JSON.stringify([
        Entry.variableContainer.getList(dialog).getArray(),
        ids.map((id) => Entry.variableContainer.getVariable(id).getValue()),
      ]);
      if (capture) window.interruptedState = state;
      return window.interruptedState === state;
    }, { dialog, ids: generationVars, capture });
    const observedExitMs = await page.evaluate(() => Math.round(performance.now() - window.hgaiBackStarted));
    await stable(true);
    const before = await computeProbe();
    await page.waitForTimeout(2500);
    const after = await computeProbe();
    assert.ok(await stable(false));
    assert.equal(after.chatCalls, before.chatCalls);
    assert.ok(after.otherCalls > before.otherCalls);
    console.log(JSON.stringify({ observedExitMs, offSceneChatCalls: after.chatCalls - before.chatCalls,
      offSceneOtherCalls: after.otherCalls - before.otherCalls }));
    assert.equal(await page.evaluate(() => Boolean(Entry.isTurbo)), false);
    await scene("HGAI4");
    await fixture(question, answer, async () => {
      const actual = await submit(question, answer);
      assert.ok(actual.match && actual.mode === 1);
    });
  }
  await check("leave while generating and re-enter", () => checkBackDuringGeneration());
  await check("scheduler comparison Back", () => checkBackDuringGeneration(true), true);
  await check("conversation cap across repeated questions", () => fixture(question, answer, async () => {
    for (let index = 0; index < 10; index++) {
      await ask(question, false, index >= 8 ? 100 : 0);
      const actual = await result(answer);
      assert.ok(actual.match && actual.rows <= 18);
    }
    assert.equal(await rowCount(), 18);
  }));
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
  if (runtimeErrors) console.error("FAIL Entry runtime errors: " + runtimeErrors);
  const { otherCalls, flagLeaks } = await computeProbe();
  console.log(JSON.stringify({ otherCalls, flagLeaks }));
  if (cases.includes(false) || runtimeErrors || flagLeaks || !otherCalls) process.exitCode = 1;
} catch {
  console.error("FAIL HGAI setup or runtime interruption");
  process.exitCode = 1;
} finally {
  try {
    await restoreCompute?.();
  } catch {
    console.error("FAIL restore Entry compute callback");
    process.exitCode = 1;
  }
  const cleanup = await Promise.allSettled([browser?.close(), server?.close()]);
  if (cleanup.some(({ status }) => status === "rejected")) {
    console.error("FAIL HGAI resource cleanup");
    process.exitCode = 1;
  }
}
