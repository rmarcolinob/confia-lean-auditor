// @ts-check
// Suíte do piloto TME contra o app compat do obm-auditor, com o OCR falso do obm.
//   npx playwright test -c playwright.compat-tme.config.js
const base = require("./playwright.config");

module.exports = {
  ...base,
  testDir: "./specs-tme",
  webServer: {
    ...base.webServer,
    env: { ...base.webServer.env, CONFIA_E2E_BACKEND: "compat", CONFIA_E2E_OCR_PROVIDER: "fake" },
  },
};
