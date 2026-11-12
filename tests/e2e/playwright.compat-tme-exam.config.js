// @ts-check
// Prova completa (F6c) contra o app compat do obm, com o front da branch feat/tme-prova-completa.
//   npx playwright test -c playwright.compat-tme-exam.config.js
// CONFIA_E2E_EXAM_FRONT_DIR aponta outro static/ (padrão: a worktree irmã da branch).
const path = require("path");
const base = require("./playwright.config");

const FRONT = process.env.CONFIA_E2E_EXAM_FRONT_DIR
  || path.resolve(__dirname, "../../../confia-lean-auditor-prova-completa/app/confia_lean_auditor/static");

module.exports = {
  ...base,
  testDir: "./specs-tme-exam",
  webServer: {
    ...base.webServer,
    env: {
      ...base.webServer.env, CONFIA_E2E_BACKEND: "compat", CONFIA_E2E_OCR_PROVIDER: "fake",
      CONFIA_E2E_FRONT_DIR: FRONT, CONFIA_E2E_TME_USE_LEAN: "false",
    },
  },
};
