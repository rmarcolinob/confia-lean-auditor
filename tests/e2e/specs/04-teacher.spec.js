// @ts-check
const { test, expect } = require("@playwright/test");
const { USERS, login, selectClassroom, openTeacherSubmission } = require("../support/helpers");

function localInput(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

test.describe("Área do professor", () => {
  test.beforeEach(async ({ page }) => login(page, USERS.teacher));

  test("lista os alunos matriculados na turma", async ({ page }) => {
    await selectClassroom(page, "students");
    await expect(page.getByText("Aluno Demo").first()).toBeVisible();
  });

  test("cria um exame em rascunho, publica, e o aluno passa a vê-lo", async ({ page, browser }) => {
    await selectClassroom(page, "exams");
    await page.getByRole("button", { name: "+ Criar exame" }).click();
    const now = new Date();
    await page.getByRole("textbox", { name: "Título" }).fill("Exame E2E — Probabilidade");
    await page.getByRole("textbox", { name: "Instruções" }).fill("Mostre o raciocínio.");
    await page.locator("#teacher-exam-opens").fill(localInput(new Date(now.getTime() - 5 * 60_000)));
    await page.locator("#teacher-exam-closes").fill(localInput(new Date(now.getTime() + 3 * 86_400_000)));
    await page.getByRole("checkbox", { name: /ITA2025F2Q6/ }).check();
    await page.getByRole("spinbutton", { name: "Pontos de ITA2025F2Q6" }).fill("4");
    await page.getByRole("button", { name: "Criar rascunho" }).click();
    await expect(page.getByText("Rascunho salvo. Confira e publique o exame.")).toBeVisible();

    const draft = page.getByRole("article").filter({ has: page.getByRole("button", { name: "Exame E2E — Probabilidade" }) });
    await expect(draft).toContainText("1 questões · 4 pontos");
    await draft.getByRole("button", { name: "Publicar" }).click();
    await expect(draft.getByRole("button", { name: "Publicar" })).toHaveCount(0);
    await expect(draft).toContainText("Disponível");

    const studentContext = await browser.newContext();
    const studentPage = await studentContext.newPage();
    await login(studentPage, USERS.student);
    await studentPage.goto("/#student/exams");
    await expect(studentPage.getByRole("heading", { name: "Exame E2E — Probabilidade" })).toBeVisible();
    await studentContext.close();
  });

  test("abre o acompanhamento de entregas de um exame", async ({ page }) => {
    await selectClassroom(page, "exams");
    await page.getByRole("button", { name: "Avaliação 1", exact: true }).click();
    const progress = page.locator("#teacher-exam-progress");
    await expect(progress.getByRole("heading", { name: "Entregas dos alunos" })).toBeVisible();
    await expect(progress).toContainText("Aluno Demo");
  });

  test("professor encerra um exame pela interface", async ({ page }) => {
    test.fail(true, "Existe POST /assessments/{id}/close, mas nenhum controle na UI o chama");
    test.info().annotations.push({ type: "pendente", description: "Encerrar exame só via API" });
    await selectClassroom(page, "exams");
    await page.getByRole("button", { name: "Avaliação 2", exact: true }).click();
    await expect(page.getByRole("button", { name: /Encerrar/ })).toBeVisible({ timeout: 3000 });
  });

  test("referência do revisor da transcrição vem do professor logado", async ({ page }) => {
    test.fail(true, "Campo é texto livre com padrão 'professor-teste-01' e reviewer_identity_verified é Literal[False]");
    test.info().annotations.push({ type: "pendente", description: "Identidade do revisor não vinculada ao login" });
    await openTeacherSubmission(page, "ITA2025F2Q1");
    const transcription = page.getByRole("region", { name: "Transcrição da solução" });
    await transcription.getByRole("button", { name: "Editar transcrição" }).click();
    await expect(transcription.getByRole("textbox", { name: /Referência do revisor/ })).toHaveValue(/professor\.demo|Professor Demo/, { timeout: 3000 });
  });

  test("demonstração textual local chama a Análise ConfIA real", async ({ page }) => {
    test.info().annotations.push({ type: "demo", description: "Envios Ana/Bruno/Carla são fixos em app.js e ficam só no navegador" });
    await page.goto("/#teacher/text");
    const audit = page.waitForResponse((response) => response.url().endsWith("/audit") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Analisar com ConfIA" }).click();
    expect((await audit).status()).toBe(200);
    await expect(page.locator("#teacher-analysis-status")).toHaveText("Análise ConfIA: Concluída", { timeout: 120_000 });
    await expect(page.locator("#teacher-correction-panel")).toContainText("Resultado sugerido");
  });

  test("exemplo demonstrativo da Ana produz uma análise decidida", async ({ page }) => {
    // No app compat o motor do obm sempre decide uma nota (o crédito é aditivo, nunca "inconclusivo").
    test.fail(process.env.CONFIA_E2E_BACKEND !== "compat", "O texto da Ana descreve a solução em vez de resolvê-la; o motor responde 'inconclusivo'");
    test.info().annotations.push({ type: "bug", description: "Dados de demonstração não exercitam o motor" });
    await page.goto("/#teacher/text");
    await page.getByRole("button", { name: "Analisar com ConfIA" }).click();
    await expect(page.locator("#teacher-analysis-status")).toHaveText("Análise ConfIA: Concluída", { timeout: 120_000 });
    await expect(page.locator("#teacher-correction-panel")).not.toContainText("inconclusivo", { timeout: 3000 });
  });

  test("selo 'Demonstração textual local' da lista não quebra em uma letra por linha", async ({ page }) => {
    test.fail(true, "Coluna estreita deixa o selo vertical a 1366 px");
    test.info().annotations.push({ type: "bug", description: "Layout do selo na lista de demonstração" });
    await page.goto("/#teacher/text");
    const badge = page.locator("#demo-submission-list .submission-row").first().getByText("Demonstração textual local");
    const box = await badge.boundingBox();
    expect(box, "selo visível").not.toBeNull();
    expect(box.height, "altura do selo").toBeLessThan(48);
  });
});
