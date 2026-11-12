// @ts-check
const { test, expect } = require("@playwright/test");
const { ORIGIN, USERS, login, loginThroughForm } = require("../support/helpers");

test.describe("Autenticação e sessão", () => {
  test("sem sessão, / mostra o login e as APIs exigem autenticação", async ({ page, request }) => {
    await page.goto("/");
    await expect(page).toHaveTitle("Entrar — ConfIA");
    await expect(page.getByLabel("Login")).toBeVisible();
    expect((await request.get("/problems")).status()).toBe(401);
    expect((await request.get("/auth/me")).status()).toBe(401);
  });

  test("credenciais inválidas mostram erro genérico e não abrem sessão", async ({ page }) => {
    await loginThroughForm(page, USERS.student, "senha-errada");
    await expect(page.getByRole("alert")).toHaveText(/credenciais inválidas|não foi possível/i);
    expect((await page.request.get("/auth/me")).status()).toBe(401);
  });

  const landings = [
    { user: USERS.student, area: "Área do Aluno", heading: "Início", detail: "Olá, Aluno Demo" },
    { user: USERS.teacher, area: "Área do Professor", heading: "Início", detail: "Professor Demo" },
    { user: USERS.school, area: "Área da Gestão", heading: "Indicadores", detail: "CETI Centro" },
    { user: USERS.network, area: "Área da Gestão", heading: "Indicadores", detail: "Visão geral da rede" },
  ];
  for (const { user, area, heading, detail } of landings) {
    test(`${user} entra pelo formulário e cai na própria área`, async ({ page }) => {
      await loginThroughForm(page, user);
      await expect(page.getByText(area, { exact: true }).first()).toBeVisible();
      await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      await expect(page.getByText(detail).first()).toBeVisible();
      // The demo profile switcher only exists without authentication.
      await expect(page.locator(".profile-switch")).toHaveCount(0);
    });
  }

  test("Sair encerra a sessão no servidor", async ({ page }) => {
    await loginThroughForm(page, USERS.student);
    await expect(page.getByRole("heading", { name: "Olá, Aluno Demo" })).toBeVisible();
    await page.getByRole("button", { name: "Sair" }).click();
    await expect(page).toHaveTitle("Entrar — ConfIA");
    expect((await page.request.get("/auth/me")).status()).toBe(401);
  });

  test("mutações sem Origin de mesma origem são rejeitadas", async ({ page }) => {
    await login(page, USERS.student);
    const foreign = await page.request.post("/audit", {
      data: { problem_id: "ITA2025F2Q1", solution: "x" },
      headers: { Origin: "http://evil.example" },
    });
    expect(foreign.status()).toBe(403);
    const sameOrigin = await page.request.post("/auth/logout", { headers: { Origin: ORIGIN } });
    expect(sameOrigin.status()).toBe(204);
  });

  test("conta ADMIN abre uma área estável", async ({ page }) => {
    test.fail(true, "ADMIN não tem perfil no shell: location.replace('/') em loop (shell.js:158-161)");
    test.info().annotations.push({ type: "bug", description: "Papel ADMIN recarrega a página indefinidamente" });
    let documentRequests = 0;
    // Past the third reload, serve a script-free page so the loop stops and teardown stays fast.
    await page.route("**/*", (route) => {
      if (route.request().resourceType() !== "document") return route.continue();
      documentRequests += 1;
      if (documentRequests > 3) return route.fulfill({ contentType: "text/html", body: "<title>loop interrompido</title>" });
      return route.continue();
    });
    await login(page, USERS.admin);
    await page.goto("/");
    await page.waitForTimeout(4000);
    expect(documentRequests, "carregamentos do documento em 4 s").toBeLessThanOrEqual(1);
  });
});
