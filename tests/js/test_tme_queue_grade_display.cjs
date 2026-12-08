const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const source = fs.readFileSync(path.join(__dirname, '../../app/confia_lean_auditor/static/tme/secondary-views.js'), 'utf8');

function elem(tag, text = null) {
  return {
    tag, children: [], textContent: text ?? '', className: '', attrs: {},
    append(...values) { this.children.push(...values); },
    appendChild(value) { this.children.push(value); },
    setAttribute(key, value) { this.attrs[key] = value; },
    addEventListener() {},
  };
}
function view() {
  const window = {
    ConfiaTmeHome: {
      icon: () => elem('svg'),
      StatusPill: () => elem('span', 'Finalizada'),
      status: () => 'Finalizada',
    },
    ConfiaCorrectionWorkspace: { displayExamName: x => x },
  };
  vm.runInNewContext(source, { window, document: { createElement: tag => elem(tag) }, console });
  return window.ConfiaTmeViews;
}
function textOf(node) { return node.textContent + node.children.map(textOf).join(' '); }
function sample(overrides = {}) {
  return {case_id:'case_test',exam_code:'PROVA-1',problem_id:'TME2026P5',
    source_mode:'TEXT',operational_status:'finalized',updated_at:'2026-12-08T01:35:00Z',
    ...overrides};
}

test('fila mostra nota final do item e sugestão sem inventar nota global', () => {
  const table = view().QueueRows([sample({final_item_id:'a',final_score:6,final_max_score:6,
    suggested_score:6,max_score:6,score_adjusted:false})], () => {});
  const output = textOf(table);
  assert.match(output, /Item \(a\)/);
  assert.match(output, /ConfIA: 6 \/ 6/);
  assert.match(output, /Nota final: 6 \/ 6/);
  assert.doesNotMatch(output, /Ajustada pelo professor/);
});

test('fila destaca nota docente diferente da sugestão', () => {
  const output = textOf(view().QueueRows([sample({final_score:5,final_max_score:6,
    suggested_score:4,max_score:6,score_adjusted:true})], () => {}));
  assert.match(output, /ConfIA: 4 \/ 6/);
  assert.match(output, /Nota final: 5 \/ 6/);
  assert.match(output, /Ajustada pelo professor/);
});

test('fila diferencia zero real de sugestão ausente', () => {
  const output = textOf(view().QueueRows([sample({final_score:0,final_max_score:10,
    suggested_score:null,score_adjusted:false})], () => {}));
  assert.match(output, /Nota final: 0 \/ 10/);
  assert.match(output, /ConfIA: não determinada/);
  assert.match(output, /Definida pelo professor/);
});

test('caso sem decisão não mostra nota final inventada', () => {
  const output = textOf(view().QueueRows([sample({suggested_score:null,
    suggestion_available:true})], () => {}));
  assert.match(output, /Não determinada/);
  assert.doesNotMatch(output, /Nota final:/);
});
