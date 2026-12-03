const test = require('node:test');
const assert = require('node:assert/strict');
const {pilot, walk, text} = require('./tme-dom.cjs');

const catalog = [{
  problem_id: 'TME2026P1',
  title: 'Problema 1',
  statement: 'Calcule 731 - 137.',
  statement_blocks: [
    {type:'text',item_id:'a',text:'Item (a)'},
    {type:'text',item_id:'b',text:'Item (b)'},
    {type:'text',item_id:'c',text:'Item (c)'},
    {type:'text',item_id:'d',text:'Item (d)'}
  ]
}];

const find = (ui, label) => walk(ui.root).find(
  e => e.attributes['aria-label'] === label
);

async function openSpecialized() {
  const ui = await pilot({
    initialSearch: '?view=new&mode=specialized',
    catalog,
    mockFetch: url => url === '/tme/direct-solutions'
      ? {ok:false,json:async()=>({detail:'Falha simulada'})}
      : undefined
  });
  const problem = find(ui, 'Problema preparado');
  problem.value = 'TME2026P1';
  await problem.handlers.change();
  await ui.click('Solução já digital');
  return ui;
}

test('Preserva texto e identifica o item (a)', async () => {
  const ui = await openSpecialized();
  const item = find(ui, 'Item da resolução TME');
  assert(item);
  item.value = 'a';
  item.handlers.change();

  const solution = find(ui, 'Solução já digital');
  solution.value = '43x+54=30';
  const check = find(ui, 'Confirmo o texto da solução');
  check.checked = true;
  check.handlers.change();

  await walk(ui.root).find(e => e.tag === 'form')
    .handlers.submit({preventDefault(){}});

  const call = ui.calls.find(c => c.url === '/tme/direct-solutions');
  assert(call);
  const body = JSON.parse(call.options.body);
  assert.equal(body.tme_item_id, 'a');
  assert.equal(body.solution, '43x+54=30');
  assert.equal(solution.value, '43x+54=30');
});

test('Exige identificação na resolução completa', async () => {
  const ui = await openSpecialized();
  const item = find(ui, 'Item da resolução TME');
  item.value = 'complete';
  item.handlers.change();

  find(ui, 'Solução já digital').value = '43x+54=30';
  const check = find(ui, 'Confirmo o texto da solução');
  check.checked = true;
  check.handlers.change();

  const submit = walk(ui.root).find(
    e => e.tag === 'button' && e.textContent === 'Corrigir solução'
  );
  assert.equal(submit.disabled, true);
});

test('Distingue zero do item e total pendente', async () => {
  const ui = await pilot({startHome:true});
  const items = [
    ['a',3,'decided',0],
    ['b',5,'indeterminate',5],
    ['c',6,'indeterminate',6],
    ['d',6,'indeterminate',6]
  ].map(([id,max,status,possible]) => ({
    item_id:id, max_points:max, status,
    points_awarded:0, known_points:0,
    possible_points:possible, needs_review:true,
    obligations:[], children:[]
  }));

  const result = {
    schema_version:'tme-audit-result.v1',
    score:null, max_score:20, input_warnings:[],
    assessment:{items,needs_review:true},
    pauta:{
      obligations:[],
      items:items.map(i=>({id:i.item_id,children:[]}))
    },
    bridge:{auditor:{records:[],facts:[]}}
  };

  ui.window.ConfiaWorkspaceReport.render(
    result,ui.root,{tmeItemScope:'a'}
  );

  const output = text(ui.root);
  assert.match(output,/0 \/ 3/);
  assert.match(output,/Total da questão \(20 pontos\): não determinado/);
  assert.match(output,/Intervalo 0–5 \/ 5/);
});


test('Resolução completa aceita cabeçalho explícito com resposta na mesma linha', async () => {
  const ui = await openSpecialized();
  const item = find(ui, 'Item da resolução TME');
  item.value = 'complete';
  item.handlers.change();

  const original = '[a] 35\n[b]\n[c]\n[d]';
  const solution = find(ui, 'Solução já digital');
  solution.value = original;
  const confirmation = find(ui, 'Confirmo o texto da solução');
  confirmation.checked = true;
  confirmation.handlers.change();
  const submit = walk(ui.root).find(e => e.tag === 'button' && e.textContent === 'Corrigir solução');
  assert.equal(submit.disabled, false);
  await walk(ui.root).find(e => e.tag === 'form').handlers.submit({preventDefault(){}});
  const call = ui.calls.find(c => c.url === '/tme/direct-solutions');
  assert.ok(call);
  const request = JSON.parse(call.options.body);
  assert.equal(request.solution, original);
  assert.equal('tme_item_id' in request, false, 'Marcadores explícitos governam o escopo completo');
});
