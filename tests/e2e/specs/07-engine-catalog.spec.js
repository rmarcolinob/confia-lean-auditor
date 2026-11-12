// @ts-check
// Every catalog question, through the public API, with Lean for real. Slow on purpose.
const { test, expect } = require("@playwright/test");
const { ORIGIN, USERS, example, login } = require("../support/helpers");

// App compat do obm (CONFIA_E2E_BACKEND=compat), com a LLM simulada em modo "vazia".
const COMPAT = process.env.CONFIA_E2E_BACKEND === "compat";
// Ponto 1 do plano: o motor do obm não tem estas três questões.
const OBM_UNSUPPORTED = ["ITA2025Q8", "ITA2025F2Q3", "ITA2025F2Q8"];
// Sem LLM, as regras determinísticas do obm não creditam a solução de referência inteira.
const OBM_PARTIAL_WITHOUT_LLM = ["ITA2025Q5", "ITA2025F2Q5", "ITA2025F2Q6"];

const PROBLEMS = [
  "ITA2025Q1", "ITA2025Q3", "ITA2025Q4", "ITA2025Q5", "ITA2025Q8",
  "ITA2025F2Q1", "ITA2025F2Q3", "ITA2025F2Q5", "ITA2025F2Q6", "ITA2025F2Q8",
];

async function audit(page, problemId, file) {
  const response = await page.request.post("/audit", {
    headers: { Origin: ORIGIN }, data: { problem_id: problemId, solution: example(problemId, file) }, timeout: 200_000,
  });
  expect(response.status()).toBe(200);
  return response.json();
}

test.describe("Motor de auditoria — catálogo completo", () => {
  test.beforeEach(async ({ page }) => login(page, USERS.teacher));

  for (const problemId of PROBLEMS) {
    test(`${problemId}: solução de referência recebe nota máxima com certificado Lean`, async ({ page }) => {
      test.fail(COMPAT && OBM_UNSUPPORTED.includes(problemId), "Questão fora do motor do obm (ponto 1 do plano)");
      test.fail(COMPAT && OBM_PARTIAL_WITHOUT_LLM.includes(problemId),
        "LLM simulada: só as regras determinísticas do obm creditam, e não dão nota cheia a esta solução");
      const body = await audit(page, problemId, "correct_solution.txt");
      expect(body.lean_certificate.status).toBe("verified");
      expect(body.verdict).toBe("correto");
      expect(body.score).toBe(body.max_score);
    });
  }

  test("resposta final errada é refutada formalmente e não pontua", async ({ page }) => {
    const body = await audit(page, "ITA2025F2Q1", "wrong_answer.txt");
    // No obm, o critério da resposta final da F2Q1 é `exhibits_ab`.
    const final = body.rubric_assessment.items.find((item) => item.id === (COMPAT ? "exhibits_ab" : "final_answer"));
    expect(final.points).toBe(0);
    expect(body.student_claim_checks.map((check) => check.status)).toContain("refuted");
  });

  test("resposta errada recebe veredito conclusivo de incorreta", async ({ page }) => {
    test.fail(!COMPAT, "SCORE-POLICY-02 envia critérios indeterminados ao adjudicador OpenAI; sem OPENAI_API_KEY → ADJUDICATOR_UNAVAILABLE e 'inconclusivo'");
    test.info().annotations.push({ type: "limitação", description: "Solução errada só recebe nota com o adjudicador secundário configurado" });
    const body = await audit(page, "ITA2025F2Q1", "wrong_answer.txt");
    expect(body.verdict).toBe("incorreto");
  });

  test("tentativa de injeção no texto não gera código Lean livre", async ({ page }) => {
    const body = await audit(page, "ITA2025Q1", "injection_attempt.txt");
    expect(body.lean_certificate.uses_forbidden_token).toBe(false);
    // O obm não gera Lean a partir do texto: o token injetado não tem efeito, e a solução
    // (matematicamente correta) recebe a nota da matemática. A recusa é política do motor do confia.
    if (!COMPAT) expect(body.verdict).not.toBe("correto");
  });
});
