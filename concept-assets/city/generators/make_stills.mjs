// Takes the /city page's still pictures from the page itself, so they match the live scene: the opening view by day and
// by night (shown while the city loads) and the avenue by night (where there is no WebGL), wide and upright.
//
//   node node_modules/vite/bin/vite.js dev --port 5190      (in another terminal, from the repo's root)
//   node concept-assets/city/generators/make_stills.mjs [http://localhost:5190] [browser]
//
// Needs a Chromium browser (default brave-browser) and cwebp. Run it after every export that changes the look.
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const [site = "http://localhost:5190", browser = "brave-browser"] = process.argv.slice(2);
const OUT = join(dirname(fileURLToPath(import.meta.url)), "../../../static/city");
const SIZES = { "": [1920, 1080], "-tall": [886, 1920] };
const SHOTS = [["day", "day", 0], ["night", "night", 0], ["avenue", "night", 1 / 6]];      // name, mode, how far through the ride (CITY_PROGRESS in HomeScene.ts)
const QUALITY = "78";

const dir = mkdtempSync(join(tmpdir(), "stills-"));
const child = spawn(browser, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run", "--hide-scrollbars",
  "--force-device-scale-factor=1", "--enable-gpu", "--ignore-gpu-blocklist", "about:blank"], { stdio: ["ignore", "ignore", "pipe"], detached: true });
try {
  const port = await new Promise((done, fail) => {
    const late = setTimeout(() => fail(new Error("the browser did not start")), 20000);
    child.stderr.on("data", (d) => { const m = /ws:\/\/127\.0\.0\.1:(\d+)/.exec(d); if (m) { clearTimeout(late); done(m[1]); } });
  });
  const target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page");
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  const waiting = new Map();
  let id = 0;
  ws.onmessage = ({ data }) => { const m = JSON.parse(data); waiting.get(m.id)?.(m); waiting.delete(m.id); };
  const send = (method, params = {}) => new Promise((done, fail) => {
    waiting.set(++id, (m) => (m.error ? fail(new Error(`${method}: ${m.error.message}`)) : done(m.result)));
    ws.send(JSON.stringify({ id, method, params }));
  });
  const run = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  for (const [suffix, [width, height]] of Object.entries(SIZES)) {
    // Still people and water, so the picture is the same every time.
    await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: `${site}/city?quality=0` });
    await run(`(async () => { for (let k = 0; k < 400; k++) { if (document.querySelector('.still.hidden')) return; await new Promise(r => setTimeout(r, 100)); }
      throw new Error('the city did not load') })()`);
    await run(`document.head.insertAdjacentHTML('beforeend', '<style>.main-menu, .cue, .page-loader, .still, .below { display: none !important } </style>')`);
    for (const [name, mode, scroll] of SHOTS) {
      await run(`(async () => { const s = __home; s.setMode('${mode}'); s.setProgress(${scroll}, 0, true); await new Promise(r => setTimeout(r, 3500)); })()`);
      const png = join(dir, "shot.png");
      writeFileSync(png, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
      const to = join(OUT, `still-${name}${suffix}.webp`);
      execFileSync("cwebp", ["-quiet", "-q", QUALITY, png, "-o", to]);
      console.log(to);
    }
  }
  ws.close();
} finally {
  const ended = new Promise((r) => child.once("exit", r));
  // The command may be a launcher script: stop its whole group, or the browser itself lives on and keeps this waiting.
  const stop = (signal) => { try { process.kill(-child.pid, signal); } catch { /* already gone */ } };
  stop("SIGTERM");
  const stuck = setTimeout(() => stop("SIGKILL"), 5000);
  await ended;
  clearTimeout(stuck);
  stop("SIGKILL");
  rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
