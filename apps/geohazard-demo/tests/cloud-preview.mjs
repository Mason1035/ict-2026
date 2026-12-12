// Run against scripts/preview_cloud.py --port 18286. Never point this test at a live site.
import { chromium } from "playwright";
import assert from "node:assert/strict";

const home = "http://127.0.0.1:18286";
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
const page = await browser.newPage({ viewport: { width: 1440, height: 920 } });
page.setDefaultTimeout(9000);
await page.addInitScript(() => {
  let copied = "";
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText: async text => { copied = text; }, readText: async () => copied },
  });
});
const faults = [];
page.on("pageerror", error => faults.push(error.message));
page.on("response", response => {
  if (response.status() >= 400) faults.push(response.status() + " " + response.url());
});
const button = name => page.getByRole("button", { name, exact: true });
const clipboard = () => page.evaluate(() => navigator.clipboard.readText());
try {
  await page.goto(home + "/");
  await button("云服务").click();
  await page.waitForURL(home + "/assets/zhishao-cloud/index.html");
  await page.getByText("缓存命中", { exact: true }).waitFor();
  assert.equal(await page.locator(".cloud-view .station").count(), 4);
  assert.match(await page.locator(".cloud-view").innerText(), /本机联调/);
  await page.locator(".cloud-view .station").nth(1).press("Enter");
  await button("地表倾斜").press("Enter");
  await page.getByRole("heading", { name: "持续暴雨入渗 · 地表倾斜" }).waitFor();
  await page.locator("h1").click();
  if (process.env.CLOUD_SCREENSHOT) {
    await page.screenshot({ path: process.env.CLOUD_SCREENSHOT, fullPage: true });
  }

  await button("复制部署应用提示词").click();
  assert.match(await clipboard(), /使用 zhishao-cloud-deploy.*禁止切换现网/);
  await button("Codex").click();
  await button("复制开通云服务提示词").click();
  assert.match(await clipboard(), /^\$zhishao-cloud-services .*停在付费确认前/);
  await button("复制部署应用提示词").click();
  assert.match(await clipboard(), /^\$zhishao-cloud-deploy .*禁止切换现网/);
  for (const width of [1440, 1024, 768, 320]) {
    await page.setViewportSize({ width, height: 920 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  }
  await page.setViewportSize({ width: 1440, height: 920 });
  await page.route("**/api/v1/dashboard?include_cloud=true", async route => {
    const original = await route.fetch();
    const data = await original.json();
    data.cloud.via = "postgresql_snapshot";
    await route.fulfill({ json: data });
  });
  await button("刷新读数").click();
  await page.getByText("回退至数据库快照", { exact: true }).waitFor();
  await page.route("**/api/v1/health", route => route.fulfill({
    json: { cloud: { mode: "off", state: "not_connected" } },
  }));
  await page.route("**/api/v1/dashboard?include_cloud=true", route => route.fulfill({
    json: { cloud: { via: "none", stations: [] } },
  }));
  await button("刷新读数").click();
  await page.getByText("云端归档未启用", { exact: false }).waitFor();
  assert.equal(await page.locator(".cloud-view .station").count(), 0);
  await page.getByRole("link", { name: "返回监测平台" }).click();
  await page.waitForURL(home + "/");
  assert.deepEqual(faults, []);
  console.log("四站联调、趋势交互、码道与 Codex 提示词、窄屏、降级及导航均通过。");
} finally {
  await browser.close();
}
