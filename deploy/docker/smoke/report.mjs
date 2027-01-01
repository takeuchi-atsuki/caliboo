import { chromium } from "playwright";

const [mode, marker] = process.argv.slice(2);
if (!["submit", "verify"].includes(mode) || !/^smoke-[a-f0-9]+$/.test(marker)) {
  throw new Error("合成日報の識別子と操作を指定してください");
}
const origin = "http://frontend";
const browser = await chromium.launch();
try {
  const context = await browser.newContext({ locale: "ja-JP", serviceWorkers: "block" });
  try {
    await context.route("**/*", (route) => {
      const url = new URL(route.request().url());
      return url.origin === origin ? route.continue() : route.abort();
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    await page.goto(origin + "/report");
    await page.locator("#login-id").fill("yuki");
    await page.locator("#login-password").fill("caliboo-yuki");
    await page.getByRole("button", { name: "ログイン", exact: true }).click();
    await page.getByRole("heading", { name: "今日の日報" }).waitFor();
    if (mode === "submit") {
      const fields = page.locator("textarea:visible");
      await fields.nth(0).fill(marker);
      await fields.nth(1).fill("テスト用の課題");
      await fields.nth(2).fill("次の確認");
      await page.getByRole("button", { name: "提出する", exact: true }).click();
      await page.getByText("提出しました！").waitFor();
    }
    await page.getByRole("button", { name: /の日報を開く/ }).first().click();
    await page.getByText(marker, { exact: true }).waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "ログアウト", exact: true }).click();
    await page.locator("#login-id").waitFor();
    if (errors.length) throw new Error(errors.join("\n"));
    console.log("Chromium " + mode + " OK");
  } finally {
    await context.close();
  }
} finally {
  await browser.close();
}
