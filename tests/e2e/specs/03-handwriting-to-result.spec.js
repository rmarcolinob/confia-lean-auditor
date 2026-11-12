// @ts-check
// Main product flow, in order: the student writes and sends, the teacher reviews the
// transcription, runs the Lean-backed analysis, decides and releases, the student reads it.
const { test, expect } = require("@playwright/test");
const {
  USERS, example, login, stubHandwritingRecognition, drawStrokes, openExamNotebook, openTeacherSubmission,
} = require("../support/helpers");

const PROBLEM = "ITA2025F2Q1";
const FEEDBACK = "Ótima redução das potências. Resposta correta.";
const INTERNAL_NOTE = "nota interna e2e — não mostrar ao aluno";

test.describe.configure({ mode: "serial" });

test.describe("Manuscrito → transcrição → Análise ConfIA → decisão → resultado", () => {
  test("sem provedor de OCR, a prévia falha e o envio manuscrito fica bloqueado", async ({ page }) => {
    test.info().annotations.push({
      type: "limitação",
      description: "Prévia sempre usa Mathpix (preview.py:42); sem chaves o aluno não envia manuscrito",
    });
    await login(page, USERS.student);
    await openExamNotebook(page, "Avaliação 1", 1);
    await drawStrokes(page);
    await page.getByRole("button", { name: "Preparar versão para envio" }).click();
    const preview = page.waitForResponse("**/submissions/recognition-preview");
    await page.getByRole("button", { name: "Reconhecer para conferir" }).click();
    expect((await preview).status()).toBe(503);
    await expect(page.getByText("Não foi possível reconhecer esta versão. Tente novamente.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Enviar solução" })).toBeDisabled();
  });

  test("aluno envia a solução manuscrita e recebe recibo e transcrição automática", async ({ page }) => {
    await login(page, USERS.student);
    await stubHandwritingRecognition(page);
    await openExamNotebook(page, "Avaliação 1", 1);
    await drawStrokes(page);
    await page.getByRole("button", { name: "Preparar versão para envio" }).click();
    await page.getByRole("button", { name: "Reconhecer para conferir" }).click();
    const sendRegion = page.getByRole("region", { name: "Preparar e enviar solução" });
    await expect(sendRegion.getByRole("math").first()).toBeVisible();
    await page.getByRole("button", { name: "Enviar solução" }).click();
    await expect(sendRegion.getByRole("button", { name: "Solução recebida" })).toBeDisabled();
    await expect(sendRegion).toContainText(/submission_id: sub_[0-9a-f]{32}/);
    await expect(sendRegion).toContainText(`Questão: ${PROBLEM}`);
    const recognition = page.getByRole("region", { name: "Reconhecimento automático" });
    await expect(recognition).toContainText("Transcrição automática criada · aguarda conferência do professor.");

    await page.goto("/#student/submissions");
    await page.reload();
    await expect(page.getByRole("article").filter({ hasText: `Questão ${PROBLEM}` })).toContainText("Recebida pelo ConfIA");
  });

  test("professor vê a solução na fila, com aluno, exame e manuscrito original", async ({ page }) => {
    await login(page, USERS.teacher);
    await openTeacherSubmission(page, PROBLEM);
    const detail = page.getByRole("region", { name: "Solução do aluno e etapas do acompanhamento" });
    for (const [term, value] of [["Aluno", "Aluno Demo"], ["Avaliação", "Avaliação 1"], ["Turma", "2ª série A"]]) {
      await expect(detail.getByRole("definition").filter({ hasText: value })).toBeVisible();
      await expect(detail.getByRole("term").filter({ hasText: term })).toBeVisible();
    }
    const original = detail.getByRole("img", { name: new RegExp(`Manuscrito original da questão ${PROBLEM}`) });
    await expect(original).toBeVisible();
    expect(await original.evaluate((img) => img.naturalWidth)).toBeGreaterThan(0);
    await expect(detail.getByRole("button", { name: "Executar Análise ConfIA" })).toBeDisabled();
  });

  test("professor corrige e confere a transcrição", async ({ page }) => {
    await login(page, USERS.teacher);
    await openTeacherSubmission(page, PROBLEM);
    const transcription = page.getByRole("region", { name: "Transcrição da solução" });
    await transcription.getByRole("button", { name: "Editar transcrição" }).click();
    await transcription.getByRole("textbox", { name: "Texto-fonte da transcrição" }).fill(example(PROBLEM));
    await transcription.getByRole("button", { name: "Salvar nova versão" }).click();
    await expect(transcription.getByRole("group").filter({ hasText: "Histórico da transcrição (2 revisões)" })).toBeVisible();
    await transcription.getByRole("button", { name: "Conferir transcrição" }).click();
    await expect(transcription.getByText("Transcrição conferida", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Executar Análise ConfIA" })).toBeEnabled();
  });

  test("Análise ConfIA roda o motor Lean e sugere 10/10 para a solução correta", async ({ page }) => {
    await login(page, USERS.teacher);
    await openTeacherSubmission(page, PROBLEM);
    const analysis = page.getByRole("region", { name: "Análise ConfIA desta solução" });
    await analysis.getByRole("button", { name: "Executar Análise ConfIA" }).click();
    await expect(analysis.getByRole("status")).toHaveText("✓ Concluída", { timeout: 200_000 });
    // Escala do motor: a rubrica do confia vale 10; no obm, 5 critérios de 1 ponto (app compat).
    await expect(analysis).toContainText(process.env.CONFIA_E2E_BACKEND === "compat"
      ? "Pontuação sugerida: 5 / 5" : "Pontuação sugerida: 10 / 10");
    await expect(analysis).toContainText("Resultado: correto");
    await expect(analysis).toContainText("Análise baseada em transcrição de teste artificial");
    await expect(analysis).toContainText(/[1-9]\d* claims? verificados?/);
  });

  test("professor finaliza a decisão e libera o resultado", async ({ page }) => {
    await login(page, USERS.teacher);
    await openTeacherSubmission(page, PROBLEM);
    const decision = page.getByRole("region", { name: "Decisão do professor" });
    await decision.getByRole("button", { name: "Iniciar decisão com análise aberta" }).click();
    await expect(decision).toContainText("Pontuação sugerida pelo ConfIA: 5,0 / 5,0");
    await decision.getByRole("button", { name: "Usar sugestão" }).click();
    await decision.getByRole("textbox", { name: "Feedback ao aluno" }).fill(FEEDBACK);
    await decision.getByRole("textbox", { name: "Nota interna (somente professor)" }).fill(INTERNAL_NOTE);
    await decision.getByRole("button", { name: "Salvar rascunho" }).click();
    await expect(decision.getByRole("status")).toHaveText("Rascunho salvo.");
    await decision.getByRole("button", { name: "Finalizar decisão" }).click();
    await expect(decision.getByRole("status")).toHaveText("Decisão finalizada");
    await decision.getByRole("button", { name: "Liberar resultado ao aluno" }).click();
    await expect(decision.getByRole("status")).toHaveText("Resultado liberado ao aluno");
    await expect(decision).toContainText("Pontuação final do professor: 5,0 / 5,0");
  });

  test("aluno vê nota e feedback liberados, sem a nota interna", async ({ page }) => {
    await login(page, USERS.student);
    await page.goto("/#student/exams");
    await page.getByRole("article").filter({ hasText: "Avaliação 1" }).getByRole("button", { name: "Abrir avaliação" }).click();
    const question = page.getByRole("article").filter({ hasText: `Questão 1 · ${PROBLEM}` });
    await expect(question).toContainText("Corrigida");
    await expect(question).toContainText("Pontuação: 5,0 / 5,0");
    await expect(question).toContainText(FEEDBACK);
    await expect(page.getByText(INTERNAL_NOTE)).toHaveCount(0);
    await expect(page.getByRole("status").filter({ hasText: "Progresso: 1/2" })).toBeVisible();
  });

  test("“Minhas submissões” reflete que a solução foi corrigida", async ({ page }) => {
    test.fail(true, "A lista continua mostrando 'Enviada' após o resultado liberado");
    test.info().annotations.push({ type: "pendente", description: "Minhas submissões não mostra o estado da correção" });
    await login(page, USERS.student);
    await page.goto("/#student/submissions");
    await expect(page.getByRole("article").filter({ hasText: `Questão ${PROBLEM}` })).toContainText(/Corrigida|5,0/, { timeout: 3000 });
  });

  test("gestão da escola enxerga o fluxo nos indicadores", async ({ page }) => {
    await login(page, USERS.school);
    await page.goto("/#management/overview");
    for (const [label, value] of [["Submissões", "1"], ["Auditorias", "1"], ["Decisões finalizadas", "1"], ["Resultados liberados", "1"]]) {
      const tile = page.getByRole("article").filter({ has: page.getByText(label, { exact: true }) });
      await expect(tile).toContainText(value);
    }
  });
});
