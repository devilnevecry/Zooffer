import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { capture, chooseDistrict, createPet, register } from "./support";

test("web registration, pet ownership, edit, export, delete", async ({ page }) => {
  test.setTimeout(120000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await page.getByRole("link", { name: "Создать анкету" }).click();
  await expect(page.getByLabel("Электронная почта")).toBeVisible();
  await capture(page, "onboarding");
  await page.getByLabel("Электронная почта").fill(`${crypto.randomUUID()}@zooffer.test`);
  await chooseDistrict(page);
  const start = page.waitForResponse("**/api/v1/auth/web/start");
  await page.getByRole("button", { name: "Получить код" }).click();
  const { challenge } = await (await start).json();
  await page
    .getByLabel("Код из восьми цифр")
    .fill(readFileSync(`.local/test-mail/${challenge}.txt`, "utf8"));
  await page.getByRole("button", { name: "Подтвердить код" }).click();
  await expect(page.getByLabel("Кличка")).toBeVisible();
  await capture(page, "pet-create");
  await page.locator('input[type="file"]').setInputFiles("docs/design/telegram.png");
  await createPet(page, "Тестовый пёс");
  await page.reload();
  await expect(page.getByText("На проверке", { exact: true })).toBeVisible();
  await capture(page, "pet");
  await page.getByRole("link", { name: "Редактировать" }).click();
  await expect(page.getByLabel("Кличка")).toHaveValue("Тестовый пёс");
  await capture(page, "pet-edit");
  await page.getByLabel("Кличка").fill("Тестовая Руна");
  await page.getByRole("button", { name: "Сохранить анкету" }).click();
  await expect(page.getByRole("heading", { name: "Тестовая Руна" })).toBeVisible();
  await page.goto("/app/pets");
  await expect(page.getByRole("link", { name: /Тестовая Руна/ })).toBeVisible();
  await capture(page, "pets");
  await page.goto("/app/settings");
  await expect(page.getByText("Идентификатор аккаунта")).toBeVisible();
  await capture(page, "settings");
  const exported = page.waitForEvent("download");
  await page.getByRole("button", { name: "Скачать данные" }).click();
  const file = await exported;
  expect(JSON.parse(readFileSync(await file.path(), "utf8")).records.publications[0].title).toBe(
    "Тестовая Руна",
  );
  await page.getByRole("button", { name: "Удалить аккаунт" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Подтвердить" }).click();
  await expect(page).toHaveURL("/");
  await page.goto("/app/settings");
  await expect(page).toHaveURL(/onboarding/);
  expect(errors).toEqual([]);
});

test("Mini App signed launch, independent second owner, private route denial", async ({
  page,
  browser,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await register(page);
  await createPet(page, "Локальная проверка");
  const url = page.url();
  await expect(page.getByText("На проверке", { exact: true })).toBeVisible();
  const second = await browser.newPage({ baseURL: "http://127.0.0.1:3100" });
  await register(second);
  await second.goto(url);
  await expect(second.getByRole("alert")).toContainText("недоступна");
  await second.close();
});
