// @ts-check
const { test, expect } = require("@playwright/test");
const { USERS, login } = require("../support/helpers");

test.describe("Área da gestão", () => {
  test("gestão da escola vê só a própria escola e detalha turmas", async ({ page }) => {
    await login(page, USERS.school);
    await page.goto("/#management/overview");
    await expect(page.getByRole("heading", { name: "CETI Centro" }).first()).toBeVisible();
    await expect(page.getByText("CETI Norte")).toHaveCount(0);
    const tile = (label) => page.getByRole("article").filter({ has: page.getByText(label, { exact: true }) });
    await expect(tile("Turmas")).toContainText("2");
    await expect(tile("Alunos")).toContainText("1");
  });

  test("gestão da rede vê as duas escolas", async ({ page }) => {
    await login(page, USERS.network);
    await page.goto("/#management/overview");
    await expect(page.getByRole("heading", { name: "Visão geral da rede" })).toBeVisible();
    await expect(page.getByRole("button", { name: "CETI Centro" })).toBeVisible();
    await expect(page.getByRole("button", { name: "CETI Norte" })).toBeVisible();
  });

  test("perfis de gestão carregam sem erro no cabeçalho", async ({ page }) => {
    test.fail(true, "app.js chama /problems, que devolve 403 para gestores → selo 'Questões indisponíveis'");
    test.info().annotations.push({ type: "bug", description: "Erro de carregamento no perfil de gestão" });
    const forbidden = [];
    page.on("response", (response) => { if (response.status() === 403) forbidden.push(response.url()); });
    await login(page, USERS.school);
    await page.goto("/#management/overview");
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("Questões indisponíveis")).toHaveCount(0, { timeout: 3000 });
    expect(forbidden).toEqual([]);
  });
});
