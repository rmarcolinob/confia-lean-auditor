"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "../..");
const js = fs.readFileSync(path.join(root, "app/confia_lean_auditor/static/tme/tme.js"), "utf8");
const css = fs.readFileSync(path.join(root, "app/confia_lean_auditor/static/tme/correction-dashboard.css"), "utf8");
const html = fs.readFileSync(path.join(root, "app/confia_lean_auditor/static/tme/index.html"), "utf8");

test("SPECIALIZED e DYNAMIC usam o mesmo workspace para posicionar o retry", () => {
  assert.match(js, /CONFIA_RETRY_RIGHT_COLUMN_V1/);
  assert.match(js, /saved\.dashboard && !c\.exam_submission_id/);
  assert.match(js, /primary\?\.textContent === "Tentar novamente"/);
  assert.match(js, /retrySlot\.appendChild\(primary\)/);
  assert.match(js, /decisionBox\.appendChild\(retrySlot\)/);
  assert.match(js, /c\.dynamic_context/); // Both modes share renderCorrection.
  assert.match(js, /actionbar\.appendChild\(primary\)/); // Existing click/disabled behavior preserved.
  assert.equal((js.match(/CONFIA_RETRY_RIGHT_COLUMN_V1/g) || []).length, 1);
});

test("O botão permanece de reanálise, inclusive após falha técnica", () => {
  assert.match(js, /run\?\.status === "FAILED" \|\| incomplete\(c, run\) \? "Tentar novamente"/);
  assert.match(js, /"Analisar com ConfIA", audit/);
});

test("Retry fica no rodapé da decisão à direita, independente da altura da análise", () => {
  assert.match(css, /CONFIA_RETRY_RIGHT_COLUMN_V1/);
  assert.match(css, /\.decision-bar > \.decision-retry-actions/);
  assert.match(css, /border-top: 1px solid #D1DEEF/);
  assert.match(css, /@media \(max-width: 767px\)/);
  const onlyAdd = css.slice(css.indexOf("/* CONFIA_RETRY_RIGHT_COLUMN_V1"));
  assert.doesNotMatch(onlyAdd, /font-family|font-weight|font-size|color:|background:/i);
});

test("Cache das duas folhas afetadas é renovado", () => {
  assert.match(html, /\/static\/tme\/correction-dashboard\.css\?v=document-scroll-20261205/);
  assert.match(html, /\/static\/tme\/tme\.js\?v=retry-right-column-20261205/);
});
