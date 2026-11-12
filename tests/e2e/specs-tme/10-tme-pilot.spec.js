// @ts-check
// Piloto TME contra o app compat do obm (F6a do plano): caso por foto e por tinta digital,
// enunciado com as figuras oficiais, transcrição automática, decisão e fila filtrada.
// OCR falso do obm (texto fixo). A P3 já é corrigida pela rota única do obm (PLANO_TME_OBM.md §6.1).
const path = require("path");
const { test, expect } = require("@playwright/test");
const { USERS, login } = require("../support/helpers");

const PHOTO = path.join(__dirname, "../fixtures/folha-tme.jpg");

test.describe.configure({ mode: "serial" });

async function newCase(page, code, problemId, mode) {
  await page.goto("/tme?view=new");
  const question = page.getByRole("combobox", { name: "Questão" });
  await expect(question.locator(`option[value="${problemId}"]`)).toHaveCount(1);
  await page.getByRole("textbox", { name: "Código da prova" }).fill(code);
  await question.selectOption({ value: problemId });
  await page.getByRole("button", { name: mode === "photo" ? "Foto / scan" : "Escrever no tablet" }).click();
  await page.getByRole("button", { name: "Continuar" }).click();
}

test.describe("Piloto TME no app compat", () => {
  test.beforeEach(async ({ page }) => login(page, USERS.teacher));

  test("aluno não entra no piloto", async ({ page }) => {
    await login(page, USERS.student);
    expect((await page.request.get("/tme")).status()).toBe(403);
    expect((await page.request.get("/tme/problems")).status()).toBe(403);
  });

  test("caso por foto: envio, enunciado com figura, transcrição automática e decisão", async ({ page }) => {
    await newCase(page, "PROVA-E2E-T01", "TME2026P2", "photo");
    await page.locator("input[type=file]").first().setInputFiles(PHOTO);
    await page.getByRole("button", { name: "Usar esta página" }).click();
    await page.getByRole("button", { name: "Continuar" }).click();

    await expect(page.getByRole("button", { name: "Analisar com ConfIA" })).toBeVisible();
    const figure = page.getByRole("img", { name: /^Nove círculos/ });
    await expect(figure).toBeVisible();
    expect(await figure.evaluate((img) => img.naturalWidth)).toBeGreaterThan(0);
    const original = page.getByRole("img", { name: "Manuscrito original da página 1" });
    await expect(original).toBeVisible();

    await page.getByRole("tab", { name: "Transcrição" }).click();
    await expect(page.getByRole("document", { name: "Transcrição da página 1" })).toContainText("texto reconhecido (fake)");

    await page.getByRole("spinbutton", { name: "Pontuação final" }).fill("8");
    await page.getByRole("button", { name: "Finalizar correção" }).click();
    await expect(page.getByText("Pontuação final do avaliador: 8 / 10")).toBeVisible();
    await expect(page.getByRole("region", { name: "Decisão do avaliador" })).toContainText("Finalizada");
  });

  test("caso por tinta digital: caderno, prévia, envio e workspace", async ({ page }) => {
    await newCase(page, "PROVA-E2E-T02", "TME2026P1", "ink");
    const notebook = page.frameLocator("iframe");
    await expect(notebook.getByRole("heading", { name: "TME² 2026 — Problema 1" })).toBeVisible();
    await notebook.getByRole("button", { name: "Mouse (teste)" }).click();
    const canvas = notebook.locator("canvas").first();
    const box = await canvas.boundingBox();
    for (const [x0, y0] of [[60, 60], [80, 140]]) {
      await page.mouse.move(box.x + x0, box.y + y0);
      await page.mouse.down();
      for (let i = 1; i <= 12; i++) await page.mouse.move(box.x + x0 + i * 12, box.y + y0 + (i % 4) * 8);
      await page.mouse.up();
    }
    await notebook.getByRole("button", { name: "Preparar versão para envio" }).click();
    await notebook.getByRole("button", { name: "Reconhecer para conferir" }).click();
    const sent = page.waitForResponse((response) => response.url().endsWith("/digital-submission"));
    await notebook.getByRole("button", { name: "Enviar solução" }).click();
    expect((await sent).status()).toBe(201);

    // O TME troca o caderno pela correção quando o recibo chega; se não trocar, o avaliador atualiza.
    const analyze = page.getByRole("button", { name: "Analisar com ConfIA" });
    const refresh = page.getByRole("button", { name: "Atualizar correção" });
    await expect(analyze.or(refresh).first()).toBeVisible();
    if (!(await analyze.isVisible())) await refresh.click();
    await expect(analyze).toBeVisible();
    await expect(page.getByRole("img", { name: "Manuscrito original da página 1" })).toBeVisible();
  });

  test("rota única: transcrição com item marcado mostra os critérios do obm", async ({ page }) => {
    test.setTimeout(240_000);
    await newCase(page, "PROVA-E2E-T03", "TME2026P3", "photo");
    await page.locator("input[type=file]").first().setInputFiles(PHOTO);
    await page.getByRole("button", { name: "Usar esta página" }).click();
    await page.getByRole("button", { name: "Continuar" }).click();
    await expect(page.getByRole("button", { name: "Analisar com ConfIA" })).toBeVisible();
    await page.getByRole("tab", { name: "Transcrição" }).click();
    await page.getByRole("button", { name: "Editar" }).click();
    await page.getByRole("textbox", { name: "Editar página 1" }).fill("[a]\ninferiores_brancas: 2\nprimeira_branca: 2/6=1/3");
    await page.getByRole("button", { name: "Salvar nova revisão" }).click();
    await expect(page.getByRole("document", { name: "Transcrição da página 1" })).toContainText("primeira_branca");

    await page.getByRole("button", { name: "Analisar com ConfIA" }).click();
    const panel = page.getByRole("complementary", { name: "Análise ConfIA" });
    await expect(panel).toContainText("Critérios de correção", { timeout: 200_000 });
    await expect(panel).toContainText(/4\s*\/\s*20/);
    await expect(panel).toContainText("(a) P(primeira branca) = 2/6 = 1/3");
    // As testemunhas que o Lean conferiu contam como verificação formal.
    await expect(panel).toContainText(/[1-9]\d* claims? verificados? formalmente/);
  });

  test("fila filtra por questão e mostra os dois casos", async ({ page }) => {
    await page.goto("/tme?view=queue");
    await expect(page.getByText("PROVA-E2E-T01").first()).toBeVisible();
    await expect(page.getByText("PROVA-E2E-T02").first()).toBeVisible();
    await page.goto("/tme?view=queue&question=TME2026P2");
    await expect(page.getByText("PROVA-E2E-T01").first()).toBeVisible();
    await expect(page.getByText("PROVA-E2E-T02")).toHaveCount(0);
    const api = await page.request.get("/tme/cases?view=queue&size=50&question=TME2026P1");
    expect((await api.json()).items.map((item) => item.exam_code)).toEqual(["PROVA-E2E-T02"]);
  });
});
