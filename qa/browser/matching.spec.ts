import { expect, test } from "@playwright/test";
import { capture, createPet, register, staffPage } from "./support";

test("moderated introductions, mutual chat, isolated report and block", async ({
  page,
  browser,
  baseURL,
}) => {
  test.setTimeout(135000);
  const second = await (await browser.newContext({ baseURL })).newPage();
  const mod = await (await browser.newContext({ baseURL })).newPage();
  const a = `QA А ${crypto.randomUUID().slice(0, 4)}`;
  const b = `QA Б ${crypto.randomUUID().slice(0, 4)}`;
  await register(page);
  await register(second);
  await createPet(page, a);
  await createPet(second, b);
  await staffPage(mod, "moderator", true);
  for (const name of [a, b]) {
    const entry = mod.locator("form").filter({ has: mod.getByRole("heading", { name }) });
    await entry.getByLabel("Решение").selectOption("yes");
    await entry.getByLabel("Обоснование").fill("Учебный профиль");
    await entry.getByRole("button", { name: "Применить" }).click();
    await expect(entry).toHaveCount(0);
  }
  for (const [p, target] of [
    [page, b],
    [second, a],
  ] as const) {
    await p.goto("/app/discover");
    await expect(p.getByRole("article")).toContainText(target);
    if (p === page) await capture(p, "discover");
    await p.getByRole("button", { name: "Нравится" }).click();
  }
  await second.getByRole("link", { name: "Начать разговор" }).click();
  await second.getByRole("textbox", { name: "Сообщение" }).fill("Привет! Тестовое знакомство.");
  await second.getByRole("button", { name: "Отправить" }).click();
  await expect(second.getByText("Привет! Тестовое знакомство.")).toBeVisible();
  await page.goto("/app/inbox");
  await expect(page.getByRole("link", { name: new RegExp(b) })).toBeVisible();
  await capture(page, "inbox");
  await page.getByRole("link", { name: new RegExp(b) }).click();
  await expect(page.getByText("Привет! Тестовое знакомство.")).toBeVisible();
  await capture(page, "match");
  await page.getByRole("button", { name: "Пожаловаться" }).click();
  await page.getByLabel("Что случилось").fill("Учебная жалоба");
  await page.getByRole("button", { name: "Отправить жалобу" }).click();
  await expect(page.getByText("Жалоба передана модератору")).toBeVisible();
  await mod.reload();
  const report = mod.locator("form").filter({ hasText: "Учебная жалоба" });
  await expect(report).toBeVisible();
  await capture(mod, "staff");
  await report.getByLabel("Действие по жалобе").selectOption("dismiss");
  await report.getByLabel("Основание").fill("Тест разрешён");
  await report.getByRole("button", { name: "Закрыть жалобу" }).click();
  await expect(report).toHaveCount(0);
  await page.getByRole("button", { name: "Заблокировать" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Подтвердить" }).click();
  await expect(page).toHaveURL(/inbox/);
  await expect(second.getByRole("alert")).toContainText("недоступна", { timeout: 8000 });
  await mod.close();
  await second.close();
  await page.goto("/app/vault");
  await expect(page.getByRole("heading", { name: "Личные файлы" })).toBeVisible();
  await capture(page, "vault");
});
