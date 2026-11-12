// @ts-check
// Prova completa (F6c): o avaliador navega pelas questões em abas com estado, ajusta a nota com
// motivo, confirma cada questão (e reabre), e finaliza a prova uma vez.
const { test, expect } = require("@playwright/test");
const { USERS, login, loginThroughForm } = require("../support/helpers");
const { preparedCase } = require("../support/tme");

test.describe.configure({ mode: "serial" });

test("sem sessão, /tme leva ao login e volta para o /tme", async ({ page }) => {
  await page.goto("/tme?view=queue");
  await expect(page).toHaveTitle("Entrar — ConfIA");
  expect(new URL(page.url()).searchParams.get("next")).toBe("/tme?view=queue");
  await page.getByLabel("Login").fill(USERS.teacher);
  await page.getByLabel("Senha").fill(process.env.CONFIA_E2E_PASSWORD || "confia-e2e");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/tme\?view=queue$/);
});

test("abas com estado, ajuste com motivo, reabrir e finalizar a prova uma vez", async ({ page }) => {
  await login(page, USERS.teacher);
  const p1 = await preparedCase(page, "PROVA-E2E-EXAM", "TME2026P1", "[a]\n731-137=594");
  const p3 = await preparedCase(page, "PROVA-E2E-EXAM", "TME2026P3", "[a]\ninferiores_brancas: 2\nprimeira_branca: 2/6=1/3");
  expect(p1.exam_id).toBe(p3.exam_id);

  await page.goto(`/tme?case_id=${p1.case_id}`);
  const tabs = page.getByRole("navigation", { name: "Questões da prova" });
  await expect(tabs.getByRole("button", { name: "Questão 1 · 3 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");
  await expect(tabs.getByRole("button", { name: "Questão 3 · 4 / 20 · Revisar" })).toBeVisible();

  const review = page.getByRole("region", { name: "Revisão da questão" });
  await expect(review).toContainText("Sugestão ConfIA: 3 / 20");
  await expect(review.getByRole("list", { name: "Pendências desta questão" })).toContainText("Item (b) precisa de revisão.");
  await review.getByLabel("Nota da questão").fill("5");
  await review.getByRole("button", { name: "Confirmar questão" }).click();
  await expect(review.getByRole("alert")).toHaveText("Informe o motivo para divergir da sugestão ConfIA.");
  await review.getByLabel("Motivo para divergir da sugestão").fill("Item (b) parcialmente correto na folha.");
  await review.getByLabel("Devolutiva").fill("Boa conta no item (a).");
  await review.getByRole("button", { name: "Confirmar questão" }).click();

  // Avança sozinho para a próxima questão sem confirmação.
  await expect(tabs.getByRole("button", { name: "Questão 3 · 4 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");
  await expect(tabs.getByRole("button", { name: "Questão 1 · 5 / 20 · Confirmada" })).toBeVisible();
  await expect(review.getByRole("button", { name: "Finalizar prova" })).toHaveAttribute("aria-disabled", "true");

  // Reabrir e confirmar de novo a questão 1.
  await tabs.getByRole("button", { name: "Questão 1 · 5 / 20 · Confirmada" }).click();
  await review.getByRole("button", { name: "Reabrir questão" }).click();
  await expect(tabs.getByRole("button", { name: /^Questão 1 · 5 \/ 20 · Revis/ })).toBeVisible();
  await review.getByRole("button", { name: "Confirmar questão" }).click();
  await expect(tabs.getByRole("button", { name: "Questão 3 · 4 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");

  await review.getByRole("button", { name: "Confirmar questão" }).click();
  await expect(tabs.getByRole("button", { name: "Questão 3 · 4 / 20 · Confirmada" })).toBeVisible();
  await expect(review).toContainText("2 de 2 questões confirmadas");
  await expect(review).toContainText("Nota da prova: 9 / 40");
  await review.getByRole("button", { name: "Finalizar prova" }).click();

  const summary = page.getByRole("region", { name: "Resumo da prova" });
  await expect(summary.getByRole("heading", { name: "Prova finalizada" })).toBeVisible();
  await expect(summary).toContainText("Nota da prova: 9 / 40");
  await expect(summary).toContainText("Item (b) parcialmente correto na folha.");

  const decision = await (await page.request.get(`/tme/cases/${p1.case_id}/decision`)).json();
  expect([decision.final_points, decision.max_points, decision.feedback]).toEqual(["5", "20", "Boa conta no item (a)."]);
  const exam = await (await page.request.get(`/tme/exams/${p1.exam_id}`)).json();
  expect([exam.status, exam.confirmed_count]).toEqual(["FINALIZED", 2]);
});
