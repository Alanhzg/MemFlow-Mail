import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const projectRoot = resolve(frontendRoot, "..");
const backendPort = 8011;
const frontendPort = 5174;
const debugPort = 9223;
const backendUrl = `http://127.0.0.1:${backendPort}`;
const frontendUrl = `http://127.0.0.1:${frontendPort}`;
const workDir = mkdtempSync(join(tmpdir(), "memflow-ui-e2e-"));
const resultsDir = join(frontendRoot, "test-results");
const processes = [];

function startProcess(command, args, options = {}) {
  const output = [];
  const child = spawn(command, args, {
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
    ...options,
  });
  child.stdout?.on("data", (chunk) => output.push(chunk.toString()));
  child.stderr?.on("data", (chunk) => output.push(chunk.toString()));
  child.output = output;
  processes.push(child);
  return child;
}

function stopProcess(child) {
  if (!child?.pid || child.exitCode !== null) return;
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"], {
      stdio: "ignore",
      windowsHide: true,
    });
  } else {
    child.kill("SIGTERM");
  }
}

async function waitForUrl(url, timeoutMs = 30_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {
      // The service may still be starting.
    }
    await new Promise((resolveWait) => setTimeout(resolveWait, 150));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function findChrome() {
  const candidates = process.platform === "win32"
    ? [
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
        "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
      ]
    : ["/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"];
  const executable = candidates.find(existsSync);
  if (!executable) throw new Error("Chrome/Edge was not found; install one to run npm run test:e2e");
  return executable;
}

class CdpPage {
  constructor(webSocketUrl) {
    this.socket = new WebSocket(webSocketUrl);
    this.nextId = 1;
    this.pending = new Map();
    this.consoleErrors = [];
    this.failedRequests = [];
    this.badResponses = [];
  }

  async connect() {
    await new Promise((resolveConnect, rejectConnect) => {
      this.socket.addEventListener("open", resolveConnect, { once: true });
      this.socket.addEventListener("error", rejectConnect, { once: true });
    });
    this.socket.addEventListener("message", (event) => this.onMessage(event.data));
    await Promise.all([
      this.call("Runtime.enable"),
      this.call("Log.enable"),
      this.call("Network.enable"),
      this.call("Page.enable"),
    ]);
  }

  onMessage(raw) {
    const message = JSON.parse(typeof raw === "string" ? raw : raw.toString());
    if (message.id) {
      const pending = this.pending.get(message.id);
      this.pending.delete(message.id);
      if (message.error) pending?.reject(new Error(JSON.stringify(message.error)));
      else pending?.resolve(message.result);
      return;
    }
    if (message.method === "Runtime.exceptionThrown") {
      this.consoleErrors.push(message.params.exceptionDetails.text);
    }
    if (message.method === "Log.entryAdded" && message.params.entry.level === "error") {
      this.consoleErrors.push(message.params.entry.text);
    }
    if (message.method === "Network.loadingFailed") {
      this.failedRequests.push(message.params.errorText);
    }
    if (message.method === "Network.responseReceived") {
      const response = message.params.response;
      if (response.status >= 400 && !response.url.endsWith("/favicon.ico")) {
        this.badResponses.push(`${response.status} ${response.url}`);
      }
    }
  }

  call(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolveCall, rejectCall) => {
      this.pending.set(id, { resolve: resolveCall, reject: rejectCall });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }

  async evaluate(expression) {
    const result = await this.call("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
      userGesture: true,
    });
    if (result.exceptionDetails) {
      throw new Error(`Browser evaluation failed: ${result.exceptionDetails.text}`);
    }
    return result.result.value;
  }

  async waitFor(expression, timeoutMs = 10_000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      if (await this.evaluate(expression)) return;
      await new Promise((resolveWait) => setTimeout(resolveWait, 100));
    }
    throw new Error(`Timed out waiting for browser condition: ${expression}`);
  }

  async screenshot(path) {
    const result = await this.call("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: true,
    });
    const { writeFileSync } = await import("node:fs");
    writeFileSync(path, Buffer.from(result.data, "base64"));
  }

  close() {
    this.socket.close();
  }
}

const setInput = (selector, value) => `(() => {
  const element = document.querySelector(${JSON.stringify(selector)});
  if (!element) return false;
  const prototype = element instanceof HTMLTextAreaElement
    ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, "value").set.call(element, ${JSON.stringify(value)});
  element.dispatchEvent(new Event("input", { bubbles: true }));
  return true;
})()`;

const clickByText = (text) => `(() => {
  const target = [...document.querySelectorAll("button")]
    .find((button) => button.textContent.includes(${JSON.stringify(text)}));
  if (!target) return false;
  target.click();
  return true;
})()`;

try {
  const cleanEnv = {
    ...process.env,
    UV_CACHE_DIR: join(projectRoot, "..", ".uv-cache"),
    MEMFLOW_MODEL_PROVIDER: "mock",
    MEMFLOW_DEEPSEEK_API_KEY: "",
    MEMFLOW_DB_PATH: join(workDir, "ui-e2e.sqlite3"),
    MEMFLOW_CREDENTIAL_KEY_PATH: join(workDir, "credential.key"),
  };
  const backend = startProcess(
    "uv",
    ["run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(backendPort)],
    { cwd: projectRoot, env: cleanEnv },
  );
  await waitForUrl(`${backendUrl}/api/health`);

  const npmCommand = process.platform === "win32" ? (process.env.ComSpec || "cmd.exe") : "npm";
  const npmArguments = process.platform === "win32"
    ? ["/d", "/s", "/c", "npm.cmd", "run", "dev", "--", "--host", "127.0.0.1", "--port", String(frontendPort), "--strictPort"]
    : ["run", "dev", "--", "--host", "127.0.0.1", "--port", String(frontendPort), "--strictPort"];
  const frontend = startProcess(
    npmCommand,
    npmArguments,
    { cwd: frontendRoot, env: { ...process.env, VITE_API_TARGET: backendUrl } },
  );
  await waitForUrl(frontendUrl);

  const chrome = startProcess(findChrome(), [
    "--headless=new",
    `--remote-debugging-port=${debugPort}`,
    "--remote-debugging-address=127.0.0.1",
    `--user-data-dir=${join(workDir, "chrome-profile")}`,
    "--no-first-run",
    "--no-default-browser-check",
    "about:blank",
  ]);
  await waitForUrl(`http://127.0.0.1:${debugPort}/json/version`);
  const targetResponse = await fetch(
    `http://127.0.0.1:${debugPort}/json/new?${encodeURIComponent(frontendUrl)}`,
    { method: "PUT" },
  );
  const target = await targetResponse.json();
  const page = new CdpPage(target.webSocketDebuggerUrl);
  await page.connect();
  await page.call("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await page.call("Page.navigate", { url: frontendUrl });
  await page.waitFor("document.querySelector('h1')?.textContent === '收件箱'");
  await page.waitFor("document.querySelectorAll('.mail-row').length === 4");
  mkdirSync(resultsDir, { recursive: true });
  await page.screenshot(join(resultsDir, "inbox.png"));

  assert.equal(await page.evaluate(setInput("[data-testid='inbox-search']", "项目进度")), true);
  await page.evaluate("document.querySelector('.inbox-search').requestSubmit(); true");
  await page.waitFor("document.querySelectorAll('.mail-row').length === 1");
  assert.match(await page.evaluate("document.querySelector('.mail-row b').textContent"), /项目进度确认/);

  assert.equal(await page.evaluate(clickByText("清除")), true);
  await page.waitFor("document.querySelectorAll('.mail-row').length === 4");
  await page.evaluate("document.querySelector('[data-message-id=\"mock-001\"]').click(); true");
  await page.evaluate("document.querySelector('[data-testid=\"start-run\"]').click(); true");

  // 流式处理：先出现进度面板，随后进入审批中心
  await page.waitFor("!!document.querySelector('[data-testid=\"stream-panel\"]')", 10_000);
  await page.screenshot(join(resultsDir, "stream.png"));
  await page.waitFor("document.querySelector('h1')?.textContent === '审批中心'", 20_000);
  assert.equal(
    await page.evaluate("!!document.querySelector('[data-testid=\"stream-panel\"]')"),
    false,
    "处理完成后流式面板应消失",
  );
  await page.waitFor("document.querySelectorAll('.approval-workspace').length === 1");

  // 审批列表改为按页加载后，侧边栏徽标由 /api/summary 提供。
  // 这里验证离开审批页徽标仍然准确，而不是因为列表没加载就变成空。
  const badge = "document.querySelector('[data-page=\"approvals\"] b')?.textContent ?? null";
  assert.equal(await page.evaluate(badge), "1");
  await page.evaluate("document.querySelector('[data-page=\"memories\"]').click(); true");
  await page.waitFor("document.querySelector('h1')?.textContent === '长期记忆'");
  assert.equal(await page.evaluate(badge), "1");
  await page.evaluate("document.querySelector('[data-page=\"approvals\"]').click(); true");
  await page.waitFor("document.querySelectorAll('.approval-workspace').length === 1");

  const originalDraft = await page.evaluate("document.querySelector('[data-testid=\"approval-draft\"]').value");
  assert.equal(await page.evaluate(setInput("[data-testid='approval-draft']", `${originalDraft}\n\n已通过端到端检查。`)), true);
  await page.screenshot(join(resultsDir, "approval.png"));
  assert.equal(await page.evaluate(clickByText("批准并发送")), true);
  await page.waitFor("document.querySelector('h1')?.textContent === '执行轨迹'", 20_000);
  await page.waitFor("document.querySelectorAll('.timeline-item').length >= 6");
  await page.screenshot(join(resultsDir, "trace.png"));

  await page.evaluate("document.querySelector('[data-page=\"calendar\"]').click(); true");
  await page.waitFor("document.querySelector('h1')?.textContent === '日历'");
  assert.equal(await page.evaluate(setInput("[data-testid='free-slot-start']", "2030-01-02T09:00")), true);
  assert.equal(await page.evaluate(setInput("[data-testid='free-slot-end']", "2030-01-02T18:00")), true);
  assert.equal(await page.evaluate(setInput("[data-testid='free-slot-duration']", "60")), true);
  await page.evaluate("document.querySelector('[data-testid=\"find-free-slots\"]').click(); true");
  await page.waitFor("document.querySelectorAll('[data-testid=\"free-slot-option\"]').length === 1");
  await page.evaluate("document.querySelector('[data-testid=\"free-slot-option\"]').click(); true");
  assert.equal(await page.evaluate("document.querySelector('[data-testid=\"new-event-start\"]').value"), "2030-01-02T09:00");
  assert.equal(await page.evaluate("document.querySelector('[data-testid=\"new-event-end\"]').value"), "2030-01-02T10:00");
  await page.screenshot(join(resultsDir, "calendar-free-slot.png"));

  assert.deepEqual(page.consoleErrors, []);
  assert.deepEqual(page.failedRequests, []);
  assert.deepEqual(page.badResponses, []);
  page.close();
  console.log("UI E2E: inbox search, streamed run, approval edit/send, trace, free-slot fill, and cross-page badge passed.");
} catch (error) {
  for (const child of processes) {
    const tail = child.output?.join("").trim().split(/\r?\n/).slice(-8).join("\n");
    if (tail) console.error(tail);
  }
  throw error;
} finally {
  for (const child of processes.reverse()) stopProcess(child);
  rmSync(workDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
