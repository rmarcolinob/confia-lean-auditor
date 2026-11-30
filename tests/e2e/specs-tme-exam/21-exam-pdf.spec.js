// @ts-check
// Prova completa em PDF (F6d): o avaliador envia o PDF da prova inteira, acompanha as etapas,
// atribui as páginas que a regra não resolveu e revisa a prova montada (com questão sem resposta).
// As telas seguem o desenho da demonstração V1 (static/tme/exam-review.js).
// As páginas são lidas pelo leitor de teste do compat (texto embutido no PDF; não é OCR).
const path = require("path");
const { test, expect } = require("@playwright/test");
const { USERS, login } = require("../support/helpers");

test.describe.configure({ mode: "serial" });
const FIXTURES = path.join(__dirname, "..", "fixtures");
let examId = "";  // a prova do primeiro teste segue no segundo (modo serial)

// "Nova correção" abre no envio da prova completa (desenho da demonstração V1).
async function sendPdf(page, code, file) {
  await page.goto("/tme?view=new");
  await expect(page.getByRole("heading", { name: "Nova correção" })).toBeVisible();
  const send = page.getByRole("button", { name: "Enviar para correção" });
  await expect(send).toBeDisabled();  // sem código e sem arquivo não há envio
  await page.getByLabel("PDF da prova inteira").setInputFiles(path.join(FIXTURES, file));
  await expect(page.getByText(`${file}`, { exact: true })).toBeVisible();
  await page.getByLabel("Código da prova").fill(code);
  await send.click();
  await expect(page).toHaveURL(/\/tme\?view=processing&exam_id=exam_[0-9a-f]{32}$/);
}

test("envia o PDF, acompanha as etapas e revisa a prova montada", async ({ page }) => {
  await login(page, USERS.teacher);
  await sendPdf(page, "PROVA-E2E-PDF", "prova-tme.pdf");

  await expect(page.getByRole("heading", { name: "Processando a prova" })).toBeVisible();
  const ready = page.getByRole("status").filter({ hasText: "Prova pronta para revisão" });
  await expect(ready).toBeVisible({ timeout: 90_000 });
  const stages = page.getByRole("list", { name: "Etapas do processamento" }).getByRole("listitem");
  await expect(stages).toHaveCount(6);
  for (const item of await stages.all()) await expect(item).toHaveAttribute("data-state", "done");
  const built = page.getByRole("list", { name: "Questões montadas" });
  await expect(built.getByRole("listitem").filter({ hasText: "Questão 2" })).toContainText("Sem páginas");
  await expect(built.getByRole("listitem").filter({ hasText: "Questão 1" })).toContainText("Analisada");
  await expect(page.getByRole("img", { name: "Página 1", exact: true })).toBeVisible();

  await ready.getByRole("button", { name: "Revisar prova" }).click();
  await expect(page).toHaveURL(/\/tme\?view=review&exam_id=exam_[0-9a-f]{32}&q=1$/);
  examId = new URL(page.url()).searchParams.get("exam_id");
  const tabs = page.getByRole("navigation", { name: "Questões da prova" });
  await expect(tabs.getByRole("button")).toHaveCount(5);
  await expect(tabs.getByRole("button", { name: "Questão 1 · 3 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");
  // A análise mostra os critérios por item da pauta, sem termos internos da API.
  const analysis = page.locator("#analysis-pane");
  await expect(analysis.getByRole("heading", { name: "Critérios da pauta" })).toBeVisible();
  await expect(analysis).toContainText("Item (a)");
  await expect(analysis).not.toContainText(/regex|sanitizer|claim|microclaim|verified_by_lean/i);
  await page.getByRole("tab", { name: "Original" }).click();
  await expect(page.getByRole("img", { name: "Página 1 do manuscrito" })).toBeVisible();

  // Questão sem página: o avaliador informa a nota (nunca zero automático) e confirma.
  await tabs.getByRole("button", { name: /^Questão 2 · sem nota · Revisar$/ }).click();
  await expect(page.getByText("Nenhuma página da prova foi atribuída a esta questão.").first()).toBeVisible();
  await expect(analysis).toContainText("Sem resposta");
  const confirm = page.getByRole("region", { name: "Decisão da questão" }).getByRole("button", { name: /^Confirmar/ });
  await confirm.click();  // negativo: sem nota não confirma
  await expect(page.locator(".demo-toast").filter({ hasText: "Informe a nota da questão." })).toBeVisible();
  await expect(tabs.getByRole("button", { name: /^Questão 2 · sem nota · Revisar$/ })).toBeVisible();
  await analysis.getByLabel("Nota da questão").fill("0");
  await analysis.getByRole("button", { name: "Aplicar nota" }).click();
  await expect(tabs.getByRole("button", { name: /^Questão 2 · 0 \/ \d+ · Revisada$/ })).toBeVisible();
  await confirm.click();
  await expect(tabs.getByRole("button", { name: /^Questão 2 · 0 \/ \d+ · Confirmada$/ })).toBeVisible();
  await expect(page.getByText("1 de 5 questões confirmadas")).toBeVisible();
  // Negativo: a prova não finaliza com questão por confirmar.
  // O botão tem aria-disabled, mas responde ao clique com o motivo: o teste clica como uma pessoa.
  await page.getByRole("button", { name: "Finalizar correção" }).click({ force: true });
  await expect(page.locator(".demo-toast").filter({ hasText: "Confirme todas as questões antes de finalizar a prova." })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("ajusta um item, finaliza a prova uma vez e vê o resultado", async ({ page }) => {
  await login(page, USERS.teacher);
  await page.goto(`/tme?view=review&exam_id=${examId}&q=1`);
  const tabs = page.getByRole("navigation", { name: "Questões da prova" });
  const analysis = page.locator("#analysis-pane");
  const decision = page.getByRole("region", { name: "Decisão da questão" });
  await expect(tabs.getByRole("button", { name: "Questão 1 · 3 / 20 · Revisar" })).toHaveAttribute("aria-current", "step");

  // Ajuste por item: sem motivo não aplica; com motivo, a nota da questão e a da prova mudam.
  const item = analysis.locator("details").filter({ hasText: "Item (a)" });
  if (!(await item.evaluate(d => d.open))) await item.locator("summary").click();
  await item.getByRole("button", { name: "Ajustar pontos deste item" }).click();
  const apply = item.getByRole("button", { name: "Aplicar ajuste" });
  await item.getByRole("button", { name: "Tirar um ponto" }).click();
  await expect(apply).toBeDisabled();
  await item.getByRole("button", { name: "Crédito parcial pelo raciocínio" }).click();
  await apply.click();
  await expect(tabs.getByRole("button", { name: /^Questão 1 · 2 \/ 20 · / })).toBeVisible();
  await expect(item).toContainText("Ajustado");
  await expect(item).toContainText("Ajuste do avaliador: Crédito parcial pelo raciocínio");

  // Confirma as questões que faltam; a questão sem página recebe a nota do avaliador.
  const dialog = page.getByRole("dialog", { name: "Finalizar correção" });
  const current = () => tabs.locator('[aria-current="step"]').getAttribute("aria-label");
  for (let guard = 0; guard < 6 && !(await dialog.isVisible()); guard++) {
    if (await analysis.getByText("Não determinada").isVisible()) {
      const before = await current();
      await analysis.getByLabel("Nota da questão").fill("0");
      await analysis.getByRole("button", { name: "Aplicar nota" }).click();
      await expect.poll(current).not.toBe(before);
    }
    const label = await current();
    await decision.getByRole("button", { name: /^Confirmar/ }).click();
    await expect.poll(async () => (await dialog.isVisible()) || (await current()) !== label).toBe(true);
  }
  await expect(dialog).toContainText("Finalizar a correção desta prova?");
  await expect(dialog.getByRole("row", { name: /Questão 1/ })).toContainText("-1");
  await dialog.getByRole("button", { name: "Continuar revisando" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("5 de 5 questões confirmadas")).toBeVisible();

  await decision.getByRole("button", { name: "Finalizar correção" }).click();
  await dialog.getByRole("button", { name: "Finalizar correção" }).click();
  await expect(page).toHaveURL(new RegExp(`/tme\\?view=results&exam_id=${examId}$`));
  await expect(page.getByRole("heading", { name: "Resultados" })).toBeVisible();
  const result = page.locator(".demo-result");
  await expect(result).toContainText("Correção finalizada agora");
  await expect(result).toContainText("Prova PROVA-E2E-PDF");
  await expect(result).toContainText("Ajustes do avaliador");
  await expect(result.getByRole("listitem").filter({ hasText: "Questão 1, item (a)" })).toContainText("3 → 2");

  // Recarregar não repete o "agora"; a prova finalizada não volta para a revisão.
  await page.reload();
  await expect(result).toContainText("Correção finalizada em");
  await page.goto(`/tme?view=review&exam_id=${examId}&q=1`);
  await expect(page.getByRole("heading", { name: "Resultados" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Questões da prova" })).toHaveCount(0);
  const exam = await (await page.request.get(`/tme/exams/${examId}`)).json();
  expect([exam.status, exam.confirmed_count]).toEqual(["FINALIZED", 5]);
  // Finalizar de novo não muda nada: a prova fica com a mesma data de finalização.
  const again = await page.request.post(`/tme/exams/${examId}/finalize`, { data: {}, headers: { Origin: new URL(page.url()).origin } });
  expect(again.status()).toBe(200);
  expect((await again.json()).finalized_at).toBe(exam.finalized_at);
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
