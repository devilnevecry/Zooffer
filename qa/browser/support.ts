import { randomInt } from "node:crypto";
import { readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import { sign } from "@tma.js/init-data-node";

const env = parseEnv(readFileSync(".local/test.env", "utf8"));
if (env.ZOO_MODE !== "test" || env.ZOO_ORIGIN !== "http://127.0.0.1:3100" || !env.ZOO_BOT_TOKEN)
  throw Error("Isolated test settings required");

export function signedLaunch(uid = randomInt(100000, 900000000)) {
  const data = sign(
    { user: { id: uid, first_name: "Synthetic" }, query_id: crypto.randomUUID() },
    env.ZOO_BOT_TOKEN ?? "",
    new Date(),
  );
  return new URLSearchParams({
    tgWebAppData: data,
    tgWebAppVersion: "8.0",
    tgWebAppPlatform: "web",
  }).toString();
}

export async function capture(page: Page, name: string, widths = [320, 390, 768, 1440]) {
  const old = page.viewportSize();
  for (const width of widths) {
    await page.setViewportSize({ width, height: width > 768 ? 950 : 844 });
    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading, name).toHaveCount(1);
    await expect(heading, name).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => Promise.all(Array.from(document.images).map((i) => i.decode())));
    expect(await page.evaluate(() => document.documentElement.scrollWidth), name).toBeLessThanOrEqual(
      width,
    );
    await page.evaluate(() => window.scrollTo(0, 0));
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    if (width <= 768 && height > 844) {
      await page.screenshot({ path: `artifacts/screens/${width}/${name}-viewport.png` });
      await page.setViewportSize({ width, height });
    }
    await page.screenshot({ path: `artifacts/screens/${width}/${name}.png`, fullPage: true });
    if (width === 390) {
      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(
        results.violations.map((v) => [v.id, v.nodes.map((n) => [n.target, n.failureSummary])]),
        name,
      ).toEqual([]);
    }
  }
  if (old) await page.setViewportSize(old);
}

export async function chooseDistrict(page: Page) {
  await page.getByLabel("Район").selectOption("volzhskiy");
  await page.getByLabel("Мне исполнилось").check();
  await page.getByLabel("Принимаю правила").check();
}
export async function register(page: Page, uid?: number) {
  await page.goto(`/app/onboarding?mode=create#${signedLaunch(uid)}`);
  await chooseDistrict(page);
  await page.getByRole("button", { name: "Войти через Telegram" }).click();
  await expect(page).toHaveURL(/\/pets\/new/);
}

export async function createPet(page: Page, name: string) {
  await page.getByLabel("Кличка").fill(name);
  await page.getByLabel("Порода").selectOption("lab");
  await page.locator("input[name=born]").fill("2023-02-16");
  await page.locator("select[name=sex]").selectOption("female");
  await page.locator("select[name=size]").selectOption("large");
  await page.getByLabel("Показать анкету для дружбы").check();
  await page.getByRole("button", { name: "Сохранить анкету" }).click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
}

export async function staffPage(page: Page, role = "moderator", evidence = false) {
  const { execFileSync } = await import("node:child_process");
  const uid = randomInt(100000, 900000000);
  await register(page, uid);
  const { user } = await (await page.request.get("/api/v1/session")).json();
  const code = execFileSync("scripts/run", ["test", "-m", "qa.step_up", user.id, role], {
    encoding: "utf8",
  });
  await page.goto(`/app/onboarding?next=/staff#${signedLaunch(uid)}`);
  await page.getByRole("button", { name: "Войти через Telegram" }).click();
  await expect(page.getByLabel("Код из приложения")).toBeVisible();
  if (evidence) await capture(page, "staff-mfa");
  await page.getByLabel("Код из приложения").fill(code);
  await page.getByRole("button", { name: "Подтвердить" }).click();
  await expect(page.getByLabel("Код из приложения")).toHaveCount(0);
}

export async function publish(mod: Page, name: string) {
  await mod.goto("/staff");
  const card = mod.locator("form").filter({ hasText: name });
  await card.getByLabel("Решение").selectOption("yes");
  await card.getByLabel("Обоснование").fill("Тестовая публикация");
  await card.getByRole("button", { name: "Применить" }).click();
  await expect(card).toHaveCount(0);
}
