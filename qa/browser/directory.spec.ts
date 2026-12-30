import { expect, test } from "@playwright/test";
import { capture, publish, register, staffPage } from "./support";

function localDay(n: number) {
  const date = new Date(Date.now() + n * 86400000);
  date.setHours(11, 30, 0, 0);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

test("independently checked providers, appointment requests and non-payment directories", async ({
  page,
  browser,
  baseURL,
}) => {
  test.setTimeout(260000);
  const provider = await (await browser.newContext({ baseURL })).newPage();
  const admin = await (await browser.newContext({ baseURL })).newPage();
  const mod = await (await browser.newContext({ baseURL })).newPage();
  await register(page);
  await register(provider);
  await staffPage(admin, "admin");
  await staffPage(mod);
  for (const [kind, title, details] of [
    ["services", "Учебная запись на груминг", "График и цена по запросу"],
    ["shelters", "Учебная карточка приюта", "Нужны волонтёры для прогулок"],
    ["market", "Проверка карточки поводка", "Учебный образец. Наличие по запросу"],
  ] as const) {
    const url = `/app/${kind}`;
    await provider.goto(`${url}/new`);
    await provider.getByLabel("Название карточки").fill(title);
    await provider.getByLabel("Организация или специалист").fill("Тестовая организация");
    await provider
      .locator("textarea[name=body]")
      .fill("Данные изолированного теста. Нет реального предложения.");
    await provider.locator("textarea[name=details]").fill(details);
    await provider.getByLabel("Я вправе представлять").check();
    await capture(provider, `${kind}-create`);
    await provider.getByRole("button", { name: "Отправить на проверку" }).click();
    await expect(provider.getByText("Ожидает проверки полномочий", { exact: false })).toBeVisible();
    await admin.reload();
    const form = admin.locator("form").filter({ hasText: title });
    await form.getByLabel("Решение о полномочиях").selectOption("yes");
    await form.getByLabel("Код проверки").fill("QA-TEST");
    await form.getByLabel("Проверка действует до").fill(localDay(10));
    await form.getByLabel("Основание проверки").fill("Учебное решение");
    if (kind === "services") await capture(admin, "staff-org");
    await form.getByRole("button", { name: "Сохранить решение" }).click();
    await expect(form).toHaveCount(0);
    await publish(mod, title);
    await page.goto(url);
    await expect(page.getByText(title)).toBeVisible();
    await capture(page, kind);
    await page.getByText(title).click();
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    await capture(page, `${kind}-detail`);
    if (kind !== "services") continue;
    await page.locator("input[name=slot]").fill(localDay(1));
    await page.getByLabel("Текст заявки").fill("Запрос на утреннее время");
    await page.getByRole("button", { name: "Отправить заявку" }).click();
    await expect(page.getByText("Отправлено", { exact: true })).toBeVisible();
    await provider.goto("/app/requests");
    await expect(provider.getByRole("link", { name: new RegExp(title) })).toBeVisible();
    await capture(provider, "requests");
    await provider.getByRole("link", { name: new RegExp(title) }).click();
    await provider.getByRole("button", { name: "Принять", exact: true }).click();
    await expect(provider.getByText("Подтверждено", { exact: true })).toBeVisible();
    await provider.getByLabel("Сообщение по заявке").fill("Время согласовано");
    await provider.getByRole("button", { name: "Отправить", exact: true }).click();
    await expect(provider.getByText("Время согласовано")).toBeVisible();
    await page.reload();
    await expect(page.getByText("Время согласовано")).toBeVisible();
    await capture(page, "request");
    await page.getByRole("button", { name: "Отменить заявку" }).click();
    await expect(page.getByText("Отменено", { exact: true })).toBeVisible();
  }
  await provider.context().close();
  await admin.context().close();
  await mod.context().close();
});
