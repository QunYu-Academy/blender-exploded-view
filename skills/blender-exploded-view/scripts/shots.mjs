// 展示页验收截图：桌面和手机两种尺寸，各拍 装好 / 爆炸 / 零件 三种看法，记下报错和跑出画面的零件。
// 用法：node shots.mjs 页面目录 输出目录
//   playwright 由 setup_env.sh 装在 ~/.config/blender-exploded-view/node；结果：输出目录/*.png 和 report.json
import { createServer } from "node:http";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { extname, join, resolve } from "node:path";
import { createRequire } from "node:module";
import { homedir } from "node:os";

const [pageDir, outDir] = process.argv.slice(2).map((p) => resolve(p));
const req = createRequire(join(homedir(), ".config/blender-exploded-view/node/package.json"));
const { chromium } = req("playwright");
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".glb": "model/gltf-binary", ".png": "image/png", ".wasm": "application/wasm" };
const server = createServer(async (q, r) => {
  let p = decodeURIComponent(new URL(q.url, "http://x").pathname);
  if (p.endsWith("/")) p += "index.html";
  try { r.writeHead(200, { "Content-Type": TYPES[extname(p)] || "application/octet-stream" }); r.end(await readFile(join(pageDir, p))); }
  catch { r.writeHead(404); r.end(); }
}).listen(0);
const url = `http://127.0.0.1:${server.address().port}/`;
await mkdir(outDir, { recursive: true });
const browser = await chromium.launch({ args: ["--use-gl=angle", "--ignore-gpu-blocklist"] });
const report = { errors: [], offscreen: {}, shots: [] };
for (const [dev, vp] of [["desktop", { width: 1440, height: 900 }], ["phone", { width: 390, height: 844, isMobile: true, deviceScaleFactor: 2 }]]) {
  const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: vp.deviceScaleFactor || 1, isMobile: !!vp.isMobile, hasTouch: !!vp.isMobile });
  page.on("console", (m) => m.type() === "error" && report.errors.push(`${dev}: ${m.text()}`));
  page.on("pageerror", (e) => report.errors.push(`${dev}: ${e}`));
  page.on("response", (r) => r.status() >= 400 && report.errors.push(`${dev}: ${r.status()} ${r.url()}`));
  await page.goto(url);
  await page.waitForFunction(() => window.__viewer?.ready, null, { timeout: 60000 });
  const shot = async (name, fn) => {
    await page.evaluate(fn);
    await page.waitForTimeout(1800);
    await page.evaluate(() => window.__viewer.settle());
    await page.waitForTimeout(300);
    const f = join(outDir, `${dev}_${name}.png`);
    await page.screenshot({ path: f });
    report.offscreen[`${dev}_${name}`] = await page.evaluate(() => window.__viewer.onScreen());
    report.shots.push(f);
  };
  await shot("1_assembled", () => window.__viewer.setMode("assembled"));
  await shot("2_exploded", () => window.__viewer.setMode("exploded"));
  await shot("3_numbers", () => document.querySelector("#numbers").click());
  await shot("4_part", () => { document.querySelector("#numbers").click(); window.__viewer.select(window.__viewer.parts[0]); window.__viewer.setMode("part"); });
  await shot("5_ghost_on", () => document.querySelector("#ghost").click());
  await page.close();
}
await browser.close();
server.close();
await writeFile(join(outDir, "report.json"), JSON.stringify(report, null, 1));
const off = Object.entries(report.offscreen).filter(([, v]) => v.length);
console.log(`截图 ${report.shots.length} 张 → ${outDir}`);
console.log("报错:", report.errors.length ? report.errors : "无");
console.log("跑出画面的零件:", off.length ? Object.fromEntries(off) : "无");
