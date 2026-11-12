// @ts-check
// Role boundaries at the HTTP layer, exercised with the same session cookies the UI uses.
const { test, expect } = require("@playwright/test");
const { ORIGIN, USERS, example, login } = require("../support/helpers");

const write = { headers: { Origin: ORIGIN } };

test.describe("Contratos de acesso da API", () => {
  test("aluno não cria exame nem lê dados de outra turma", async ({ page }) => {
    await login(page, USERS.student);
    const create = await page.request.post("/assessments", { ...write, data: { title: "x" } });
    expect(create.status()).toBe(403);
    expect((await page.request.get("/institutional/classrooms/norte-3a-2026/students")).status()).toBe(403);
    expect((await page.request.get("/management/schools")).status()).toBe(403);
  });

  test("professor não envia solução no lugar do aluno", async ({ page }) => {
    await login(page, USERS.teacher);
    const response = await page.request.post("/submissions", { ...write, data: {} });
    expect(response.status()).toBe(403);
  });

  test("resposta pública da auditoria não expõe caminhos locais nem diagnósticos do compilador", async ({ page }) => {
    await login(page, USERS.teacher);
    const response = await page.request.post("/audit", {
      ...write, data: { problem_id: "ITA2025F2Q1", solution: example("ITA2025F2Q1", "wrong_answer.txt") },
    });
    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(body.artifact_dir).toBeNull();
    expect(body.lean_certificate.stdout).toBe("");
    expect(JSON.stringify(body)).not.toMatch(/\/home\/|\/tmp\//);
    expect(body.public_warnings).toContain("COMPILER_DIAGNOSTICS_WITHHELD");
  });

  test("problem_id com path traversal é rejeitado", async ({ page }) => {
    await login(page, USERS.teacher);
    const response = await page.request.post("/audit", { ...write, data: { problem_id: "../auth", solution: "x" } });
    expect(response.status()).toBe(400);
  });

  test("aluno não obtém a nota ConfIA de questão de exame aberto antes da liberação", async ({ page }) => {
    // O app compat do obm fecha o vazamento (só TEACHER chama /audit).
    test.fail(process.env.CONFIA_E2E_BACKEND !== "compat", "/audit aceita STUDENT (main.py:136): nota sugerida vaza antes da decisão do professor");
    test.info().annotations.push({ type: "bug", description: "Vazamento de nota sugerida via /audit para aluno" });
    await login(page, USERS.student);
    const response = await page.request.post("/audit", {
      ...write, data: { problem_id: "ITA2025F2Q3", solution: example("ITA2025F2Q3") },
    });
    expect(response.status()).toBe(403);
  });
});
