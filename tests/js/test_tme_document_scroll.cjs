"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "../..");
const read = p => fs.readFileSync(path.join(root, p), "utf8");
const js = read("app/confia_lean_auditor/static/tme/correction-workspace.js");
const css = read("app/confia_lean_auditor/static/tme/correction-dashboard.css");
const html = read("app/confia_lean_auditor/static/tme/index.html");
const tme = read("app/confia_lean_auditor/static/tme/tme.js");
test("enunciado completo tem altura controlada e rolagem interna", () => {
  assert.match(js, /saved\.dashboard\s*\?\s*"clamp\(220px, 34dvh, 320px\)"\s*:\s*"none"/);
  assert.match(js, /content\.tabIndex=saved\.dashboard\?0:-1/);
  assert.match(css, /\.problem-content\s*\{[\s\S]*?overflow-y:\s*auto;/);
});
test("solução original e transcrição rolam dentro do cartão", () => {
  assert.match(css, /\.solution-panel\[data-tab="original"\] \.solution-views/);
  assert.match(css, /max-height:\s*clamp\(220px, 34dvh, 320px\)/);
  assert.match(css, /overflow:\s*auto;/);
});
test("corretores compartilham os mesmos cartões; cache atualizado", () => {
  assert.match(tme, /Workspace\.ProblemStatement\(problem,saved,state\.presentations\)/);
  assert.match(tme, /solution\.classList\.add\("solution-panel"\)/);
  assert.match(html, /correction-dashboard\.css\?v=document-scroll-20261205/);
  assert.match(html, /correction-workspace\.js\?v=document-scroll-20261205/);
});
