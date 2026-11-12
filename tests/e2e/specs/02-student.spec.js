// @ts-check
const { test, expect } = require("@playwright/test");
const { USERS, example, login, openExamNotebook } = require("../support/helpers");

test.describe("Área do aluno", () => {
  test.beforeEach(async ({ page }) => login(page, USERS.student));

  test("início mostra escola, turma e as duas entradas (TutorIA e Exames)", async ({ page }) => {
    await page.goto("/#student/home");
    await expect(page.getByRole("status").filter({ hasText: "Escola: CETI Centro · Turma: 2ª série A" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Entrar no TutorIA" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Ver exames" })).toBeVisible();
  });

  test("exames publicados da turma aparecem com prazo e progresso", async ({ page }) => {
    await page.goto("/#student/exams");
    for (const title of ["Avaliação 1", "Avaliação 2"]) {
      const card = page.getByRole("article").filter({ has: page.getByRole("heading", { name: title }) });
      await expect(card).toContainText("2ª série A · Professor Demo");
      await expect(card).toContainText(/Prazo: \d{2}\/\d{2}\/\d{4}/);
      await expect(card).toContainText("2 questões");
    }
  });

  test("abrir uma questão do exame mostra o enunciado com fórmulas renderizadas e o caderno", async ({ page }) => {
    await openExamNotebook(page, "Avaliação 1", 1);
    const statement = page.getByRole("region", { name: "Questão da resolução manuscrita" });
    await expect(statement).toContainText("Encontre os valores reais");
    await expect(statement.getByRole("math").first()).toBeVisible();
    await expect(page.getByRole("toolbar", { name: "Ferramentas de escrita" })).toBeVisible();
    await expect(page.frameLocator("iframe").locator("canvas").first()).toBeVisible();
    await expect(page.getByRole("button", { name: "Enviar solução" })).toBeDisabled();
  });

  test("banco de questões do TutorIA lista o catálogo real e filtra por busca", async ({ page }) => {
    await page.goto("/#student/tutoria/questions");
    await expect(page.getByRole("status").filter({ hasText: "10 questão(ões) encontrada(s)." })).toBeVisible();
    await page.getByRole("searchbox", { name: "Buscar questão" }).fill("F2Q8");
    await expect(page.getByRole("button", { name: /^Resolver ITA/ })).toHaveCount(1);
    await expect(page.getByRole("button", { name: "Resolver ITA2025F2Q8" })).toBeVisible();
  });

  test("filtros de tema, dificuldade, série e origem do banco de questões", async ({ page }) => {
    test.fail(true, "Filtros desabilitados: o catálogo não traz esses metadados (tutoria.js:133-168)");
    test.info().annotations.push({ type: "pendente", description: "Filtros do banco de questões em desenvolvimento" });
    await page.goto("/#student/tutoria/questions");
    for (const name of ["Tema", "Dificuldade", "Série", "Origem"]) {
      await expect(page.getByRole("combobox", { name })).toBeEnabled({ timeout: 2000 });
    }
  });

  test("TutorIA abre a prática da questão escolhida no banco, com caderno e solução digitada", async ({ page }) => {
    await page.goto("/#student/tutoria/questions");
    await page.getByRole("button", { name: "Resolver ITA2025F2Q5" }).click();
    await expect(page.getByRole("heading", { name: "TutorIA · prática com feedback" })).toBeVisible();
    await expect(page.getByRole("toolbar", { name: "Ferramentas de escrita" })).toBeVisible();
    await page.getByRole("button", { name: "Digitar solução" }).click();
    await expect(page.getByRole("heading", { name: /^ITA2025F2Q5 · / })).toBeVisible();
    await page.getByRole("button", { name: "Carregar exemplo" }).click();
    await expect(page.getByRole("textbox", { name: "Solução digitada" })).not.toBeEmpty();
  });

  test("feedback da prática no TutorIA usa a Análise ConfIA real", async ({ page }) => {
    test.fail(true, "requestFeedback devolve texto DEMO fixo e nunca chama /audit (tutoria.js:287-290)");
    test.info().annotations.push({ type: "pendente", description: "Feedback do TutorIA é demonstrativo" });
    const audits = [];
    page.on("request", (request) => { if (request.method() === "POST" && request.url().endsWith("/audit")) audits.push(request); });
    await page.goto("/#student/tutoria/questions");
    await page.getByRole("button", { name: "Resolver ITA2025F2Q1" }).click();
    await page.getByRole("button", { name: "Digitar solução" }).click();
    await page.getByRole("textbox", { name: "Solução digitada" }).fill(example("ITA2025F2Q1"));
    await page.getByRole("button", { name: "Pedir feedback" }).click();
    await expect(page.getByRole("heading", { name: "Feedback da prática" })).toBeVisible();
    expect(audits, "POST /audit disparados pela prática").toHaveLength(1);
  });

  test("conteúdos, trilhas e progresso do TutorIA vêm de dados reais", async ({ page }) => {
    test.fail(true, "Conteúdos, trilhas e progresso usam static/demo/tutoria-demo-data.js");
    test.info().annotations.push({ type: "pendente", description: "TutorIA sem backend de conteúdo/progresso" });
    await page.goto("/#student/tutoria/progress");
    await expect(page.locator('[data-origin="DEMO"]')).toHaveCount(0, { timeout: 3000 });
  });
});
