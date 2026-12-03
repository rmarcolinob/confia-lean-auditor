'use strict';
// UI placement and actions; backend replies are synthetic, not new grading evidence.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pilot, walk, text} = require('./tme-dom.cjs');
const fixture = require('../fixtures/rich_audit_response.json');

function completed(score = 8) {
  const result = structuredClone(fixture);
  result.score = score;
  result.max_score = 10;
  return {
    audit_run_id: 'aud_' + 'e'.repeat(64),
    status: 'COMPLETED',
    stale: false,
    acceptance_id: 'accept_auto',
    result
  };
}
const byId = (root, id) => walk(root).find(el => el.id === id);
const buttons = root => walk(root).filter(el => el.tag === 'button').map(el => el.textContent);

test('correção direta: finalização fica após o relatório na coluna da nota, sem repetição', async () => {
  const ui = await pilot({auditRun: completed(), desktop: true});
  await ui.click('Abrir');
  const aside = byId(ui.root, 'analysis-pane');
  const decision = byId(ui.root, 'evaluator-decision');
  assert.ok(aside && decision);
  assert.equal(aside.className.includes('analysis-with-decision'), true);
  assert.ok(aside.children.includes(decision), 'Decisão deve pertencer à coluna ANÁLISE CONFIA');
  assert.equal(aside.children.at(-1), decision, 'Decisão vem após o relatório');
  assert.ok(!ui.root.children.includes(decision), 'Decisão não pode ocupar a largura de toda a tela');
  assert.ok(!walk(decision).some(el => el.className === 'decision-suggestion'),
    'Nota já está no relatório e não deve se repetir na finalização');
  assert.ok(buttons(decision).includes('Finalizar correção'));
  assert.ok(buttons(decision).includes('Usar sugestão'));
  assert.equal(walk(ui.root).filter(el => el.className === 'correction-action-bar').length, 0,
    'Não repetir barra fixa para finalizar depois de obter nota');
  assert.equal(ui.root.style['--decision-clearance'], '0px',
    'Sem reservar espaço global para uma barra que agora é local');
  assert.ok(text(aside).includes('Sugestão ConfIA'), 'Pontuação continua apresentada na análise');
});

test('Pontuação final, Usar sugestão e Ajustar compartilham o mesmo grupo horizontal', async () => {
  const ui = await pilot({auditRun: completed(8), desktop: true});
  await ui.click('Abrir');
  const decision = byId(ui.root, 'evaluator-decision');
  const row = walk(decision).find(el => el.className === 'decision-score-row');
  assert.ok(row, 'O grupo da pontuação final deve existir');
  assert.equal(row.children.length, 2);
  const [grade, actions] = row.children;
  assert.equal(grade.tag, 'label');
  assert.equal(walk(grade).find(el => el.name === 'final')?.value, '');
  assert.equal(actions.className, 'decision-score-buttons');
  assert.deepEqual(buttons(actions), ['Usar sugestão', 'Ajustar']);
  assert.ok(!buttons(row).includes('Finalizar correção'),
    'A finalização permanece abaixo do grupo');
  await ui.click('Usar sugestão');
  assert.equal(walk(grade).find(el => el.name === 'final').value, '8');
  await ui.click('Ajustar');
  const observations = walk(decision).find(el => el.className === 'decision-observation');
  assert.equal(observations.open, true);
});

test('a ação do professor continua enviando a pontuação escolhida pelo mesmo serviço', async () => {
  const ui = await pilot({auditRun: completed(8), desktop: true});
  await ui.click('Abrir');
  const decision = byId(ui.root, 'evaluator-decision');
  await ui.click('Usar sugestão');
  assert.equal(walk(decision).find(el => el.name === 'final').value, '8');
  await ui.click('Finalizar correção');
  const writes = ui.calls.filter(call => call.options.method === 'POST' && call.url.endsWith('/decision'));
  assert.equal(writes.length, 1);
  assert.equal(JSON.parse(writes[0].options.body).final_points, 8);
  assert.equal(JSON.parse(writes[0].options.body).audit_run_id, completed().audit_run_id);
  const current = byId(ui.root, 'evaluator-decision');
  assert.ok(current && walk(byId(ui.root, 'analysis-pane')).includes(current));
  assert.match(text(current), /Correção registrada/);
});

test('antes da auditoria, o atalho de analisar pode continuar no rodapé móvel', async () => {
  const ui = await pilot({automatic: true});
  await ui.click('Abrir');
  const decision = byId(ui.root, 'evaluator-decision');
  assert.ok(walk(byId(ui.root, 'analysis-pane')).includes(decision));
  const shortcuts = walk(ui.root).filter(el => el.className === 'correction-action-bar');
  assert.equal(shortcuts.length, 1);
  assert.match(text(shortcuts[0]), /Analisar com ConfIA/);
  assert.doesNotMatch(text(shortcuts[0]), /Sugestão ConfIA|Finalizar/);
});

test('CSS da decisão na análise é responsivo e a finalização permanece visível', () => {
  const css = fs.readFileSync('app/confia_lean_auditor/static/tme/correction-workspace.css','utf8');
  assert.match(css, /analysis-column\.analysis-with-decision > \.decision-bar/);
  assert.match(css, /analysis-column\.analysis-with-decision > \.decision-bar > form > button:not\(\.secondary\)/);
  assert.match(css, /analysis-column\.analysis-with-decision > \.analysis-panel/);
  assert.match(css, /grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(css, /input\[name="final"\]/);
  assert.match(css, /decision-score-row/);
  assert.match(css, /decision-score-buttons/);
  assert.match(css, /grid-column:\s*1 \/ -1;/);
  assert.match(css, /width:\s*112px;/);
});
