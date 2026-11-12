// @ts-check
// Prova completa em PDF (F6d): o avaliador envia o PDF da prova inteira, acompanha as etapas,
// atribui as páginas que a regra não resolveu e revisa a prova montada (com questão sem resposta).
// As páginas são lidas pelo leitor de teste do compat (texto embutido no PDF; não é OCR).
const path = require("path");
const { test, expect } = require("@playwright/test");
const { USERS, login } = require("../support/helpers");

test.describe.configure({ mode: "serial" });
const FIXTURES = path.join(__dirname, "..", "fixtures");

async function sendPdf(page, code, file) {
  await page.goto("/tme?view=new");
  await page.getByLabel("Código da prova").fill(code);
  await page.getByRole("button", { name: "Prova completa em PDF" }).click();
  await expect(page.getByLabel("Questão", { exact: true })).toBeHidden();
  await page.getByLabel("PDF da prova inteira").setInputFiles(path.join(FIXTURES, file));
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page).toHaveURL(/\/tme\?view=processing&exam_id=exam_[0-9a-f]{32}$/);
  await expect(page.getByRole("heading", { name: `Prova ${code}` })).toBeVisible();
}

test("envia o PDF, acompanha as etapas e revisa a prova montada", async ({ page }) => {
  await login(page, USERS.teacher);
  await sendPdf(page, "PROVA-E2E-PDF", "prova-tme.pdf");

  await expect(page.getByRole("status").filter({ hasText: "Prova pronta para revisão." })).toBeVisible({ timeout: 90_000 });
  const stages = page.getByRole("list", { name: "Etapas do processamento" }).getByRole("listitem");
  await expect(stages).toHaveCount(7);
  for (const item of await stages.all()) await expect(item).toHaveAttribute("data-state", "done");
  const built = page.getByRole("list", { name: "Questões montadas" });
  await expect(built.getByRole("listitem").filter({ hasText: "Questão 2" })).toContainText("Sem resposta");
  await expect(built.getByRole("listitem").filter({ hasText: "Questão 1" })).toContainText("Pré-análise pronta");

  await page.getByRole("button", { name: "Revisar a prova" }).click();
  const tabs = page.getByRole("navigation", { name: "Questões da prova" });
  await expect(tabs.getByRole("button")).toHaveCount(5);
  await expect(tabs.getByRole("button", { name: "Questão 1 · 3 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");
  await expect(page.locator(".original-document img").first()).toBeVisible();

  // Questão sem página: o avaliador informa a nota (nunca zero automático) e confirma.
  await tabs.getByRole("button", { name: /^Questão 2 · sem nota · Revisar$/ }).click();
  await expect(page.getByRole("heading", { name: "Sem resposta" })).toBeVisible();
  const review = page.getByRole("region", { name: "Revisão da questão" });
  await expect(review.getByRole("list", { name: "Pendências desta questão" })).toContainText("Sem resposta");
  await review.getByLabel("Nota da questão").fill("0");
  await review.getByRole("button", { name: "Confirmar questão" }).click();
  await expect(tabs.getByRole("button", { name: /^Questão 2 · 0 \/ \d+ · Confirmada$/ })).toBeVisible();
  await expect(review).toContainText("1 de 5 questões confirmadas");
});

test("página sem cabeçalho: a prova espera o avaliador atribuir as páginas", async ({ page }) => {
  await login(page, USERS.teacher);
  await sendPdf(page, "PROVA-E2E-PDF-2", "prova-tme-sem-cabecalho.pdf");

  const form = page.getByRole("form", { name: "Atribuir páginas às questões" });
  await expect(form).toBeVisible({ timeout: 90_000 });
  await expect(page.getByRole("status").filter({ hasText: "Não foi possível identificar a questão" })).toBeVisible();
  const stages = page.getByRole("list", { name: "Etapas do processamento" });
  await expect(stages.getByRole("listitem").filter({ hasText: "Identificando as questões" })).toHaveAttribute("data-state", "blocked");
  await expect(form.getByLabel("Questão da página 1")).toHaveValue("");
  await expect(form.getByLabel("Questão da página 2")).toHaveValue("TME2026P1");
  await expect(form.getByLabel("Questão da página 3")).toHaveValue("TME2026P3");

  // A prova parada aparece no início, com o caminho de volta.
  await page.goto("/tme");
  const pending = page.getByRole("region", { name: "Provas em PDF em processamento" });
  await expect(pending).toContainText("Atribua as páginas");
  await pending.getByRole("button", { name: "Prova PROVA-E2E-PDF-2" }).click();
  await expect(form).toBeVisible();

  await form.getByLabel("Questão da página 1").selectOption("TME2026P1");
  await form.getByRole("button", { name: "Continuar com estas páginas" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Prova pronta para revisão." })).toBeVisible({ timeout: 90_000 });
  await expect(page.locator(".exam-page-grid.compact figcaption")).toHaveText([/Página 1\s*Questão 1/, /Página 2\s*Questão 1/, /Página 3\s*Questão 3/]);
});
