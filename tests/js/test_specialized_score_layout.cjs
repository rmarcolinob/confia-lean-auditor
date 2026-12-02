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
  assert.ok(rows.every(row=>row.tag==='details' && row.open===false),
    'Itens e etapas devem iniciar recolhidos, sem ocultar os registros de notas');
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
