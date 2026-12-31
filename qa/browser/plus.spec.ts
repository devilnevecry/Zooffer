import { randomInt } from "node:crypto";
import { readFileSync } from "node:fs";
import { parseEnv } from "node:util";
import { expect, test } from "@playwright/test";
import { capture, createPet, register, staffPage } from "./support";

test("simulated Stars through real webhook, saved filters, pause, dual-control refund", async ({
  page,
  browser,
  baseURL,
}) => {
  test.setTimeout(300000);
  const env = parseEnv(readFileSync(".local/test.env", "utf8"));
  const secret = env.ZOO_WEBHOOK_SECRET;
  if (
    !secret ||
    env.ZOO_BILLING !== "simulated" ||
    env.ZOO_MODE !== "test" ||
    baseURL !== "http://127.0.0.1:3100"
  )
    throw Error("Isolated test required");
  const id = randomInt(10000, 900000000);
  await register(page, id);
  await createPet(page, "Учебный фильтр");
  await page.goto("/app/plus");
  await expect(page.getByText("Изолированная проверка.", { exact: false })).toBeVisible();
  await capture(page, "plus");
  const create = async () => {
    await page.getByLabel("Принимаю условия").check();
    const answer = page.waitForResponse(
      (r) => r.url().endsWith("/billing/invoices") && r.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Создать тестовый счёт" }).click();
    const response = await answer;
    expect(response.status()).toBe(201);
    return (await response.json()).id as string;
  };
  await create();
  await page.getByRole("button", { name: "Отменить счёт" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Подтвердить" }).click();
  await expect(page.getByLabel("Принимаю условия")).toBeVisible();
  const invoice = await create();
  const payload = {
    currency: "XTR",
    total_amount: 149,
    invoice_payload: `zp1_${invoice.replaceAll("-", "")}`,
  };
  const post = async (data: object) => {
    const result = await page.request.post("/api/v1/webhook/telegram", {
      headers: { "X-Telegram-Bot-Api-Secret-Token": secret },
      data,
    });
    expect(result.status()).toBe(200);
  };
  await post({
    update_id: 2001,
    pre_checkout_query: { id: "pre-qa-browser", from: { id }, ...payload },
  });
  await page.reload();
  await expect(page.getByText("Ожидаем чек", { exact: false }).first()).toBeVisible();
  await capture(page, "plus-pending");
  await post({
    update_id: 2002,
    message: {
      chat: { id, type: "private" },
      from: { id },
      date: Math.floor(Date.now() / 1000),
      successful_payment: { ...payload, telegram_payment_charge_id: "qa-browser-receipt" },
    },
  });
  await page.reload();
  await expect(page.getByText("Plus действует до", { exact: false })).toBeVisible();
  await capture(page, "plus-active");
  await page.getByRole("button", { name: "Отключить Plus" }).click();
  await expect(page.getByText("Plus приостановлен", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Вернуть доступ" }).click();
  await page.getByRole("link", { name: "К подбору" }).click();
  await page.locator("summary").filter({ hasText: "Фильтры" }).click();
  await page.getByLabel("Только мой район").check();
  await page.getByRole("button", { name: "Применить", exact: true }).click();
  await page.getByLabel("Название фильтра").fill("Соседи");
  await page.getByRole("button", { name: "Сохранить фильтр", exact: true }).click();
  await expect(page.getByRole("button", { name: "Соседи" })).toBeVisible();
  await capture(page, "saved-filters");
  await page.goto("/app/plus/help");
  await page.locator('select[name="invoice"]').selectOption(invoice);
  await page.getByLabel("Вопрос или просьба").fill("Тестовое обращение о возврате");
  await capture(page, "plus-help");
  await page.getByRole("button", { name: "Отправить обращение" }).click();
  await expect(page.getByText("Обращение зарегистрировано.")).toBeVisible();
  const support = await (await browser.newContext({ baseURL })).newPage();
  const admin = await (await browser.newContext({ baseURL })).newPage();
  await staffPage(support, "support");
  await expect(support.getByText("Тестовое обращение о возврате")).toBeVisible();
  await capture(support, "support");
  await support.getByLabel("Решение по обращению").selectOption("yes");
  await support.getByLabel("Ответ пользователю").fill("Учебная проверка");
  await support.getByLabel("Обоснование решения").fill("Учебный возврат");
  await support.getByRole("button", { name: "Передать решение" }).click();
  await expect(support.getByText("Нет открытых обращений.")).toBeVisible();
  await staffPage(admin, "admin");
  await expect(admin.getByText("Тестовое обращение о возврате")).toBeVisible();
  await capture(admin, "staff-billing");
  await admin.getByLabel("Решение по обращению").selectOption("yes");
  await admin.getByLabel("Обоснование решения").fill("Подтверждён учебный возврат");
  await admin.getByLabel("Сверены чек").check();
  await admin.getByRole("button", { name: "Выполнить решение" }).click();
  await expect(admin.getByText("Нет открытых обращений.")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Возвращено", { exact: true })).toBeVisible();
  await page.goto("/app/plus");
  await expect(page.getByText("Возвращено", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Отключить Plus" })).toHaveCount(0);
  await capture(page, "plus-refunded");
  await support.context().close();
  await admin.context().close();
});
