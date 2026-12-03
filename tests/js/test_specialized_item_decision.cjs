'use strict';
// UI transport test: no provider calls, no mathematical evaluation.
const test=require('node:test');
const assert=require('node:assert/strict');
const {pilot,walk,text}=require('./tme-dom.cjs');
const cid='case_'+'a'.repeat(32);
const auditId='aud_'+'e'.repeat(64);
const reply=data=>({ok:true,json:async()=>data});
const items=[
  {item_id:'a',status:'decided',points_awarded:0,max_points:3,known_points:0,possible_points:0,needs_review:true,obligations:[],children:[]},
  ...[['b',5],['c',6],['d',6]].map(([item_id,max_points])=>({
    item_id,status:'indeterminate',points_awarded:null,max_points,known_points:0,
    possible_points:max_points,needs_review:true,obligations:[],children:[]
  }))
];
function makeRun(first=items[0]){
  const line=[first,...items.slice(1)];
  return {audit_run_id:auditId,status:'COMPLETED',stale:false,acceptance_id:'accept_auto',
    result:{schema_version:'tme-audit-result.v1',score:null,max_score:20,
      accepted_transcription_revision_id:'tr_demo:1',input_warnings:[],
      assessment:{items:line,needs_review:true},
      pauta:{obligations:[],items:line.map(i=>({id:i.item_id,children:[]}))},
      bridge:{auditor:{records:[],facts:[]}}}};
}
async function screen(first,{itemScope=true}={}){
  const current={
    case_id:cid,submission_id:'sub_'+'b'.repeat(32),source_mode:'TEXT',
    problem_id:'TME2026P1',external_candidate_ref:'PROVA-1'
  };
  const run=makeRun(first);
  const ui=await pilot({auditRun:run,mode:'TEXT',automatic:true,
    mockFetch:(url,options={})=>{
      if(url==='/tme/cases')return reply([current]);
      if(url.startsWith('/tme/cases?'))return reply({items:[{...current,exam_code:'PROVA-1',operational_status:'inconclusive',
        suggestion_available:true,updated_at:'2026-12-02T12:00:00Z'}],total:1,page:1,size:50,questions:['TME2026P1']});
      if(url==='/tme/cases/'+cid)return reply(current);
      if(url==='/tme/cases/'+cid+'/original-text')return reply({text:'35',teacher_confirmation_required:false});
      if(url==='/tme/problems')return reply([{problem_id:'TME2026P1',title:'TME² P1'}]);
      if(url==='/tme/cases/'+cid+'/transcriptions/tr_demo')
        return reply({transcription:{transcription_id:'tr_demo'},
          revisions:[{revision_number:1,segments:[{segment_id:'text:0',page_index:0,order:0,
            kind:'text',text:'35',...(itemScope?{tme_item_id:'a'}:{})}]}],
          acceptances:[{revision_number:1,acceptance_id:'accept_auto'}]});
      return undefined;
    }});
  await ui.click('Abrir');
  return ui;
}
test('item (a) decidido 0/3 permite usar sugestão mesmo com total 20 pendente',async()=>{
  const ui=await screen();
  const pane=walk(ui.root).find(n=>n.id==='evaluator-decision');
  assert.ok(pane);
  assert.match(text(pane),/exclusiva do item \(a\)/);
  const use=walk(pane).find(n=>n.tag==='button'&&n.textContent==='Usar sugestão');
  assert.equal(use.disabled,false);
  const max=walk(pane).find(n=>n.name==='max');
  assert.equal(max.value,'3');
  assert.equal(max.readOnly,true);
  await ui.click('Usar sugestão');
  assert.equal(walk(pane).find(n=>n.name==='final').value,'0');
  assert.equal(walk(pane).find(n=>n.name==='reason').required,false);
  await ui.click('Finalizar correção');
  const writes=ui.calls.filter(c=>c.url.endsWith('/decision')&&c.options.method==='POST');
  assert.equal(writes.length,1);
  const saved=JSON.parse(writes[0].options.body);
  assert.equal(saved.tme_item_id,'a');
  assert.equal(saved.max_points,3);
  assert.equal(saved.final_points,0);
  assert.equal(saved.audit_run_id,auditId);
  assert.match(text(walk(ui.root).find(n=>n.id==='evaluator-decision')),/Item \(a\).*0 \/ 3/);
});
test('item indeterminado não ganha 0 automático e exige justificativa humana',async()=>{
  const ui=await screen({...items[0],status:'indeterminate',possible_points:3,points_awarded:0});
  const pane=walk(ui.root).find(n=>n.id==='evaluator-decision');
  assert.equal(walk(pane).find(n=>n.tag==='button'&&n.textContent==='Usar sugestão').disabled,true);
  const input=walk(pane).find(n=>n.name==='final');input.value='0';input.handlers.input();
  assert.equal(walk(pane).find(n=>n.name==='reason').required,true);
});

test('nota total pendente exige adjudicação humana justificada em vez de terminar sem nota',async()=>{
  const ui=await screen(items[0],{itemScope:false});
  const pane=walk(ui.root).find(n=>n.id==='evaluator-decision');
  assert.match(text(pane),/Para concluir, o professor deve informar a pontuação final/);
  assert.equal(walk(pane).find(n=>n.tag==='button'&&n.textContent==='Usar sugestão').disabled,true);
  const final=walk(pane).find(n=>n.name==='final');
  final.value='1';final.handlers.input();
  const reason=walk(pane).find(n=>n.name==='reason');
  assert.equal(reason.required,true);
  await ui.click('Finalizar correção');
  assert.equal(ui.calls.filter(c=>c.url.endsWith('/decision')&&c.options.method==='POST').length,0);
  reason.value='Conferência docente dos critérios do problema inteiro.';
  reason.handlers.input();
  await ui.click('Finalizar correção');
  const write=ui.calls.find(c=>c.url.endsWith('/decision')&&c.options.method==='POST');
  assert.ok(write);
  const payload=JSON.parse(write.options.body);
  assert.equal(payload.final_points,1);
  assert.equal(payload.max_points,20);
  assert.equal(payload.override_reason,reason.value);
  assert.equal(Object.hasOwn(payload,'tme_item_id'),false);
});
