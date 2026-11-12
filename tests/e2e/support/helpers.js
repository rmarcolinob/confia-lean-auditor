// Shared steps for the functional suite. Only the paid external OCR (Mathpix) is
// replaced; the FastAPI app, storage and Lean run for real.
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const { expect } = require("@playwright/test");

const ROOT = path.resolve(__dirname, "../../..");
const PASSWORD = process.env.CONFIA_E2E_PASSWORD || "confia-e2e";
const ORIGIN = `http://127.0.0.1:${process.env.CONFIA_E2E_PORT || "8765"}`;

const USERS = {
  student: "aluno.demo",
  teacher: "professor.demo",
  school: "gestao.demo",
  network: "rede.demo",
  admin: "admin.demo",
};

function example(problemId, file = "correct_solution.txt") {
  return fs.readFileSync(path.join(ROOT, "problems", problemId, "examples", file), "utf8");
}

/** API login; the cookie lands in the page's browser context. */
async function login(page, user) {
  const response = await page.request.post("/auth/login", {
    data: { login: user, password: PASSWORD },
    headers: { Origin: ORIGIN },
  });
  expect(response.status(), `login ${user}`).toBe(200);
}

async function loginThroughForm(page, user, password = PASSWORD) {
  await page.goto("/");
  await page.getByLabel("Login").fill(user);
  await page.getByLabel("Senha").fill(password);
  await page.getByRole("button", { name: "Entrar" }).click();
}

/** Mathpix stand-in: echo the prepared version in the preview, and route the
 * post-send recognition to the server's own `fake_test` provider. */
async function stubHandwritingRecognition(page, latex = "a=-1,\\ b=3") {
  await page.route("**/submissions/recognition-preview", async (route) => {
    const body = route.request().postDataJSON();
    const snapshot = JSON.parse(body.snapshot_json);
    await route.fulfill({
      json: {
        client_preview_id: body.client_preview_id,
        problem_id: snapshot.problem_id,
        snapshot_id: snapshot.local_snapshot_id,
        snapshot_sha256: crypto.createHash("sha256").update(body.snapshot_json).digest("hex"),
        page_count: snapshot.pages.length,
        active_stroke_count: snapshot.active_stroke_ids.length,
        result: { segments: [{ page_index: 0, order: 0, kind: "math", latex }], warnings: [] },
      },
    });
  });
  await page.route(/\/submissions\/[^/]+\/recognitions$/, async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const body = route.request().postDataJSON();
    await route.continue({
      postData: JSON.stringify({ ...body, provider: "fake_test", idempotency_key: `fake_test:${body.idempotency_key}` }),
    });
  });
}

async function drawStrokes(page) {
  await page.getByRole("button", { name: "Mouse / teste" }).click();
  const box = await page.frameLocator("iframe").locator("canvas").first().boundingBox();
  for (const [x0, y0] of [[60, 60], [80, 140]]) {
    await page.mouse.move(box.x + x0, box.y + y0);
    await page.mouse.down();
    for (let i = 1; i <= 12; i++) await page.mouse.move(box.x + x0 + i * 12, box.y + y0 + (i % 4) * 8);
    await page.mouse.up();
  }
}

async function openExamNotebook(page, examTitle, questionNumber) {
  await page.goto("/#student/exams");
  await page.getByRole("article").filter({ hasText: examTitle }).getByRole("button", { name: "Abrir avaliação" }).click();
  await page.getByRole("button", { name: `Resolver questão ${questionNumber}` }).click();
  await page.getByRole("button", { name: "Resolver questão do exame" }).click();
  await expect(page.getByRole("region", { name: "Caderno de Resolução ConfIA", exact: true })).toBeVisible();
}

async function selectClassroom(page, view, classroom = "2ª série A") {
  await page.goto(`/#teacher/${view}`);
  await page.getByRole("combobox", { name: "Turma" }).selectOption({ label: classroom });
  await page.waitForLoadState("networkidle");
}

async function openTeacherSubmission(page, problemId) {
  await selectClassroom(page, "submissions");
  await page.getByRole("button", { name: new RegExp(`Abrir solução da questão ${problemId}`) }).first().click();
  await expect(page.getByRole("region", { name: "Solução do aluno e etapas do acompanhamento" })).toBeVisible();
}

module.exports = {
  ORIGIN, PASSWORD, USERS, example, login, loginThroughForm, stubHandwritingRecognition, drawStrokes,
  openExamNotebook, selectClassroom, openTeacherSubmission,
};
