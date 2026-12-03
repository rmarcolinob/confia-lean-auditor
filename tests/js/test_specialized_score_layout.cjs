'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Element {
  constructor(tag) {
    this.tag = tag;
    this.textContent = '';
    this.className = '';
    this.children = [];
    this.dataset = {};
    this.attributes = {};
    this.open = false;
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attributes[name] = String(value); }
}
const walk = node => [node, ...node.children.flatMap(walk)];

test('SPECIALIZED report renders item titles and points in independent cells', () => {
  const root = {};
  const document = { createElement: tag => new Element(tag) };
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js', 'utf8'),
    { window:root, document });
  const leaf = {item_id:'a.step', status:'decided', points_awarded:2,
    known_points:2, possible_points:2, max_points:2, needs_review:false,
    obligations:[], children:[]};
  const item = {item_id:'a', status:'decided', points_awarded:3,
    known_points:3, possible_points:3, max_points:3, needs_review:false,
    obligations:[], children:[leaf]};
  const data = {schema_version:'tme-audit-result.v1',score:3,max_score:3,
    input_warnings:[],assessment:{items:[item],needs_review:false},
    pauta:{obligations:[],items:[{id:'a',description:'Subtração',
      children:[{id:'a.step',description:'Desenvolve a subtração'}]}]},
    bridge:{auditor:{records:[],facts:[]}}};
  const host = new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,{});
  const criteria = walk(host).find(e=>e.className.split(' ').includes('tme-criteria'));
  assert.ok(criteria,'TME styling must be scoped to its own criteria');
  assert.equal(criteria.tag,'details','A pauta deve poder ser expandida e recolhida');
  assert.equal(criteria.open,false,'Pauta inicialmente recolhida');
  assert.equal(criteria.children[0].tag,'summary');
  assert.match(criteria.children[0].textContent,/Critérios da pauta.*1 item/);
  const rows = walk(criteria).filter(e=>e.className==='audit-criterion');
  assert.equal(rows.length,2);
  const steps=walk(rows[0]).find(e=>e.className==='tme-correction-stages');
  assert.ok(steps,'O item deve conter suas etapas');
  assert.equal(steps.tag,'div','Não deve haver um segundo controle recolhível');
  assert.equal(steps.children[0],rows[1],
    'Os critérios devem ser filhos diretos do item');
  assert.ok(rows.every(row=>row.tag==='details'));
  assert.equal(rows[0].open,false,'O item começa recolhido');
  assert.equal(rows[1].open,true,'As etapas já ficam visíveis ao abrir o item');
  assert.deepEqual(rows.map(r=>r.children[0].children.map(c=>c.className)),
    [['criterion-label','criterion-score'],['criterion-label','criterion-score']]);
  assert.equal(rows[0].children[0].children[0].textContent,'Item (a)');
  assert.equal(rows[0].children[0].children[1].textContent,'3 / 3');
  assert.equal(rows[1].children[0].children[0].textContent,'Desenvolve a subtração');
  assert.equal(rows[1].children[0].children[1].textContent,'2 / 2');
});

test('SPECIALIZED CSS avoids the 18px text column and aligns grades', () => {
  const css=fs.readFileSync('app/confia_lean_auditor/static/tme/correction-workspace.css','utf8');
  assert.match(css,/\.tme-criteria \.audit-criterion > summary\s*\{\s*display:\s*grid;/);
  assert.match(css,/grid-template-columns:\s*minmax\(0,\s*1fr\)\s+max-content\s+12px/);
  assert.match(css,/\.tme-criteria \.audit-criterion > summary \.criterion-score/);
  assert.match(css,/\.tme-criteria > summary\s*\{/);
});

test('evidências compartilhadas por caminhos alternativos aparecem uma vez por item', () => {
  const root = {};
  const document = { createElement: tag => new Element(tag) };
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    { window:root, document });
  const obligation = {obligation_id:'a.identifies_137',effective_status:'indeterminate',
    verification_source:'deterministic',source_claim_ids:[],metadata:{}};
  const leaf = id => ({item_id:id,status:'indeterminate',points_awarded:null,
    known_points:0,possible_points:3,max_points:3,needs_review:true,
    obligations:[obligation],children:[]});
  const one = leaf('a.full'), two = leaf('a.identification');
  const item = {item_id:'a',status:'indeterminate',points_awarded:null,
    known_points:0,possible_points:3,max_points:3,needs_review:true,
    obligations:[obligation],children:[one,two]};
  const data={schema_version:'tme-audit-result.v1',score:null,max_score:20,
    input_warnings:[],assessment:{items:[item],needs_review:true},
    pauta:{obligations:[{id:'a.identifies_137',description:'Identifica 137'}],
      items:[{id:'a',children:[{id:'a.full',children:[]},{id:'a.identification',children:[]}]}]},
    bridge:{auditor:{records:[],facts:[]}}};
  const host = new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,{});
  const criteria=walk(host).find(e=>e.className.split(' ').includes('tme-criteria'));
  const boxes=walk(criteria).filter(e=>e.className==='criterion-evidence');
  assert.equal(boxes.length,1,'A mesma obrigação não deve ser repetida em duas etapas');
  const itemRow=walk(criteria).find(e=>e.className==='audit-criterion' && e.dataset.criterionId==='a');
  const nestedRows=walk(itemRow).filter(e=>e.className==='audit-criterion' && e!==itemRow);
  assert.equal(itemRow.open,false);
  assert.ok(nestedRows.length>0 && nestedRows.every(e=>e.open),
    'Um único clique no item deve revelar as decisões e evidências dos critérios');
  assert.equal(walk(itemRow).filter(e=>e.className==='tme-correction-stages')[0].tag,'div');
  const reviews=walk(criteria).filter(e=>e.tag==='p' && e.textContent.includes('Pontos confirmados'));
  assert.equal(reviews.length,1,'O aviso de revisão deve aparecer uma vez no nível do item');
  assert.ok(!walk(criteria).some(e=>e.textContent==='Verificação matemática da evidência encontrada.'),
    'Uma evidência indeterminada não deve ser anunciada como verificada');
});

test('Faixa parcial não oculta obrigações ainda pendentes do item (a)', () => {
  const root = {};
  const document = { createElement: tag => new Element(tag) };
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    {window:root,document});
  const obligation=(id,status)=>({
    obligation_id:id,effective_status:status,verification_source:'deterministic',
    source_claim_ids:[],metadata:{},
  });
  const identify=obligation('a.identifies_137','supported');
  const subtract=obligation('a.constructs_subtraction','indeterminate');
  const result=obligation('a.result_594','indeterminate');
  const arithmetic=obligation('a.arithmetic_error_only','indeterminate');
  const leaf=(id,max,obligations,status='indeterminate')=>({
    item_id:id,status,max_points:max,known_points:status==='decided'?max:0,
    possible_points:max,points_awarded:status==='decided'?max:null,
    needs_review:status!=='decided',obligations,children:[],
  });
  const full=leaf('a.full',3,[identify,subtract,result]);
  const arithmeticOnly=leaf('a.arithmetic_only',2,[identify,subtract,arithmetic]);
  const identification=leaf('a.identification',1,[identify],'decided');
  const item={item_id:'a',status:'indeterminate',known_points:1,possible_points:3,
    points_awarded:1,max_points:3,needs_review:true,selected_band:'a.identification',
    obligations:[identify,subtract,result,arithmetic],
    children:[full,arithmeticOnly,identification]};
  const data={schema_version:'tme-audit-result.v1',score:null,max_score:20,
    assessment:{items:[item],needs_review:true},input_warnings:[],
    pauta:{obligations:[identify,subtract,result,arithmetic].map(o=>({
      id:o.obligation_id,description:o.obligation_id.replace('a.','').replaceAll('_',' ')
    })),items:[{id:'a',children:[{id:'a.full',children:[]},
      {id:'a.arithmetic_only',children:[]},{id:'a.identification',children:[]}]}]},
    bridge:{auditor:{records:[],facts:[]}}};
  const host=new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,{});
  const rows=walk(host).filter(e=>e.className==='audit-criterion');
  assert.deepEqual(rows.map(r=>r.dataset.criterionId),
    ['a','a.identification','a.full','a.arithmetic_only'],
    'Exibir crédito obtido e demais caminhos de pontuação ainda em aberto');
  assert.deepEqual(rows.map(r=>r.open),[false,true,true,true]);
  const boxes=walk(host).filter(e=>e.className==='criterion-evidence');
  assert.equal(boxes.length,4,'Cada obrigação matemática deve aparecer apenas uma vez');
  assert.equal(boxes.filter(b=>b.dataset.mathematicalStatus==='supported').length,1);
  assert.equal(boxes.filter(b=>b.dataset.mathematicalStatus==='indeterminate').length,3);
  assert.ok(!rows.some(r=>r.children[0].children[0].textContent==='Etapa da correção'));
});


for (const [problem, expectedIds] of [
  [1, ['a', 'b', 'c', 'd']],
  [2, ['a', 'b', 'c']],
  [3, ['a', 'b', 'c']],
  [4, ['a', 'b', 'c']],
  [5, ['a', 'b', 'c', 'd']],
]) {
  test('P' + problem + ': todos os itens da pauta ficam juntos, mesmo com somente (a) enviado', () => {
    const root = {};
    const document = {createElement:tag=>new Element(tag)};
    vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
      {window:root,document});
    const config=JSON.parse(fs.readFileSync(
      'examples/pautas/tme2_problem' + problem + '.v1.json','utf8'));
    assert.deepEqual(config.items.map(item=>item.id),expectedIds);
    const items=config.items.map((item,index)=>({
      item_id:item.id,max_points:item.max_points,
      status:index===0?'decided':'indeterminate',
      points_awarded:index===0?2:null,
      known_points:index===0?2:0,
      possible_points:index===0?2:item.max_points,
      needs_review:index!==0,obligations:[],children:[],
    }));
    const data={schema_version:'tme-audit-result.v1',score:null,
      max_score:config.max_score,input_warnings:[],
      assessment:{items,needs_review:true},
      pauta:{obligations:[],items:config.items},
      bridge:{auditor:{records:[],facts:[]}}};
    const host=new Element('div');
    root.ConfiaWorkspaceReport.render(data,host,{tmeItemScope:'a'});
    const criteria=walk(host).find(e=>e.className==='dense-criteria tme-criteria');
    assert.ok(criteria);
    assert.equal(criteria.open,false,'O grupo principal pode permanecer recolhido');
    assert.match(criteria.children[0].textContent,
      new RegExp('Critérios da pauta · '+expectedIds.length+' itens'));
    // All direct children become visible with ONE click on "Critérios".
    assert.equal(criteria.children.length,expectedIds.length+1);
    const directItems=criteria.children.slice(1);
    assert.ok(directItems.every(e=>e.tag==='details' && e.className==='audit-criterion'));
    assert.deepEqual(directItems.map(e=>e.dataset.criterionId),expectedIds);
    assert.deepEqual(directItems.map(e=>e.children[0].children[0].textContent),
      expectedIds.map(id=>'Item ('+id+')'));
    assert.ok(directItems.every(e=>e.open===false),
      'Cada item mantém a possibilidade de expandir somente seus próprios detalhes');
    assert.equal(directItems[0].children[0].children[1].textContent,
      '2 / '+config.items[0].max_points);
    assert.ok(!walk(criteria).some(e=>
      e.tag==='summary'&&e.textContent.includes('Outros itens da pauta')),
      'Não deve haver uma segunda expansão para os demais itens');
    assert.match(walk(host).map(e=>e.textContent).join(' '),
      /Escopo informado pelo professor: item \(a\)/);
  });
}


test('P4(b): nota 2/6 determinada não é apresentada como revisão inconclusiva', () => {
  const root = {};
  const document = {createElement: tag=>new Element(tag)};
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    {window:root,document});
  const pauta=JSON.parse(fs.readFileSync('examples/pautas/tme2_problem4.v1.json','utf8'));
  const items=pauta.items.map(rule=>({
    item_id:rule.id,status:rule.id==='b'?'decided':'indeterminate',
    points_awarded:rule.id==='b'?2:null,
    known_points:rule.id==='b'?2:0,
    possible_points:rule.id==='b'?2:rule.max_points,
    max_points:rule.max_points,needs_review:true,obligations:[],children:[],
  }));
  const data={
    schema_version:'tme-audit-result.v1',score:null,max_score:20,input_warnings:[],
    assessment:{items,needs_review:true},
    pauta:{items:pauta.items,obligations:[]},
    bridge:{auditor:{records:[],facts:[]}},
  };
  const host=new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,{tmeItemScope:'b'});
  const item=walk(host).find(el=>el.className==='audit-criterion'&&el.dataset.criterionId==='b');
  assert.ok(item);
  const paragraphs=walk(item).filter(el=>el.tag==='p').map(el=>el.textContent);
  assert.ok(paragraphs.some(line=>/Pontuação determinada: 2 \/ 6/.test(line)));
  assert.ok(paragraphs.some(line=>/Conferência docente recomendada/.test(line)));
  assert.ok(!paragraphs.some(line=>/Revisão necessária|revisão necessária/.test(line)),
    'Um item decidido não pode ser apresentado como pontuação pendente');
  assert.equal(walk(host).find(el=>el.className==='review-score').textContent,'2 / 6');
  assert.deepEqual(walk(host).filter(el=>el.className==='audit-criterion')
    .map(el=>el.dataset.criterionId),['a','b','c']);
});

test('P4(b): se intervalo permanece aberto, a revisão necessária é explícita', () => {
  const root={};
  const document={createElement: tag=>new Element(tag)};
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    {window:root,document});
  const pauta=JSON.parse(fs.readFileSync('examples/pautas/tme2_problem4.v1.json','utf8'));
  const items=pauta.items.map(rule=>({
    item_id:rule.id,status:'indeterminate',points_awarded:null,
    known_points:rule.id==='b'?2:0,
    possible_points:rule.id==='b'?6:rule.max_points,
    max_points:rule.max_points,needs_review:true,obligations:[],children:[],
  }));
  const host=new Element('div');
  root.ConfiaWorkspaceReport.render({
    schema_version:'tme-audit-result.v1',score:null,max_score:20,input_warnings:[],
    assessment:{items,needs_review:true},
    pauta:{items:pauta.items,obligations:[]},
    bridge:{auditor:{records:[],facts:[]}},
  },host,{tmeItemScope:'b'});
  const item=walk(host).find(el=>el.className==='audit-criterion'&&el.dataset.criterionId==='b');
  assert.ok(item);
  assert.ok(walk(item).some(el=>el.tag==='p'&&
    /Pontuação não determinada — revisão necessária/.test(el.textContent)));
  assert.equal(walk(host).find(el=>el.className==='review-score').textContent,
    'Pontuação do item não determinada');
});


test('P5: carry-forward 1/4 mostra regra de método e crédito sem sugerir dois pontos', () => {
  const root={};
  const document={createElement: tag=>new Element(tag)};
  vm.runInNewContext(fs.readFileSync('app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    {window:root,document});
  const config=JSON.parse(fs.readFileSync('examples/pautas/tme2_problem5.v1.json','utf8'));
  const cf={item_id:'d.sizes_cf',scoring_strategy:'carry_forward',
    status:'decided',max_points:1,points_awarded:1,known_points:1,possible_points:1,
    needs_review:false,obligations:[],children:[]};
  const direct={item_id:'d.sizes_absolute',scoring_strategy:'all_of',
    status:'decided',max_points:1,points_awarded:0,known_points:0,possible_points:0,
    needs_review:false,obligations:[],children:[]};
  const count={item_id:'d.counts',scoring_strategy:'max_of',selected_method_path:'d.sizes_cf',
    status:'decided',max_points:1,points_awarded:1,known_points:1,possible_points:1,
    needs_review:false,obligations:[],children:[direct,cf]};
  const item={item_id:'d',scoring_strategy:'additive',status:'decided',
    max_points:4,points_awarded:1,known_points:1,possible_points:1,
    needs_review:true,carry_forward_applied:true,obligations:[],children:[count]};
  const others=config.items.slice(0,3).map(rule=>({
    item_id:rule.id,max_points:rule.max_points,status:'decided',
    points_awarded:0,known_points:0,possible_points:0,
    needs_review:false,obligations:[],children:[],
  }));
  const host=new Element('div');
  root.ConfiaWorkspaceReport.render({schema_version:'tme-audit-result.v1',
    score:1,max_score:20,input_warnings:[],
    assessment:{items:[...others,item],needs_review:true},
    pauta:{items:config.items,obligations:[]},
    bridge:{auditor:{records:[],facts:[]}}},
    host,{tmeItemScope:'d'});
  const rows=walk(host).filter(node=>node.className==='audit-criterion');
  assert.deepEqual(rows.map(node=>node.dataset.criterionId),
    ['a','b','c','d','d.counts','d.sizes_cf']);
  const selector=rows.find(node=>node.dataset.criterionId==='d.counts');
  const continuation=rows.find(node=>node.dataset.criterionId==='d.sizes_cf');
  assert.match(selector.children[0].children[0].textContent,
    /Melhor pontuação entre métodos alternativos/);
  assert.match(continuation.children[0].children[0].textContent,
    /Continuidade coerente após erro anterior/);
  assert.equal(selector.children[0].children[1].textContent,'1 / 1');
  assert.equal(continuation.children[0].children[1].textContent,'1 / 1');
  assert.equal(walk(host).find(node=>node.className==='review-score').textContent,'1 / 4');
  assert.ok(!rows.some(node=>
    node.children[0].children[0].textContent==='Critério de 1 ponto'));
});
