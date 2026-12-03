'use strict';
// P2 diagram transport tests only: student image + teacher-confirmed positions.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {File}=require('node:buffer');
const {pilot,walk,text}=require('./tme-dom.cjs');

const ids=JSON.parse(fs.readFileSync('examples/pautas/tme2_problem2.v1.json','utf8'))
    .items.map(i=>i.id);
const catalog=[{problem_id:'TME2026P2',title:'Problema 2',statement:'Círculos',
  statement_blocks:ids.map(item_id=>({type:'text',item_id,text:'Item '+item_id}))}];
const find=(ui,label)=>walk(ui.root).find(e=>e.attributes['aria-label']===label);
const button=ui=>walk(ui.root).find(e=>e.tag==='button'&&e.textContent==='Corrigir solução');
async function screen(item='a'){
  const ui=await pilot({initialSearch:'?view=new&mode=specialized',catalog,
    mockFetch:url=>url==='/tme/direct-solutions'
      ?{ok:false,json:async()=>({detail:'Sem persistência em teste DOM'})}:undefined});
  const problem=find(ui,'Problema preparado');
  problem.value='TME2026P2';await problem.handlers.change();
  const selector=find(ui,'Item da resolução TME');selector.value=item;selector.handlers.change();
  await ui.click('Foto ou upload');
  const file=new File([Buffer.from('imagem-original-do-aluno')],
    'p2-aluno.png',{type:'image/png'});
  const upload=find(ui,'Fazer upload da solução');upload.files=[file];
  await upload.handlers.change();
  return ui;
}

test('diagrama P2(a) exige confirmação explícita e preserva valores reais',async()=>{
  const ui=await screen();
  const panel=find(ui,'Transcrição estruturada do desenho P2(a)');
  assert.ok(panel&&!panel.hidden);
  assert.equal(button(ui).disabled,true);
  const values={center:5,A:1,E:9,B:2,F:8,C:3,G:7,D:4,H:6};
  for(const [key,val] of Object.entries(values)){
    const input=find(ui,'Posição do desenho '+key);
    assert(input);
    input.value=String(val);input.handlers.input();
  }
  const solution=find(ui,'Solução já digital');
  solution.value='Os números desenhados constam do original.';
  const confirmDiagram=find(ui,'Conferi cada número do desenho com o original do aluno');
  const confirmText=find(ui,'Confirmo o texto da solução');
  confirmText.checked=true;confirmText.handlers.change();
  assert.equal(button(ui).disabled,true,'Não confundir texto confirmado e desenho confirmado');
  confirmDiagram.checked=true;confirmDiagram.handlers.change();
  assert.equal(button(ui).disabled,false);
  await walk(ui.root).find(e=>e.tag==='form').handlers.submit({preventDefault(){}});
  const call=ui.calls.find(c=>c.url==='/tme/direct-solutions');
  assert(call);
  const body=JSON.parse(call.options.body);
  assert.equal(body.problem_id,'TME2026P2');
  assert.equal(body.tme_item_id,'a');
  assert.equal(body.original.media_type,'image/png');
  assert.equal(body.tme_diagrams.length,1);
  assert.equal(body.tme_diagrams[0].state.center,5);
  assert.deepEqual(body.tme_diagrams[0].state.positions,
    {A:1,B:2,C:3,D:4,E:9,F:8,G:7,H:6});
  assert.deepEqual(body.tme_diagrams[0].source,{
    source_ref:'original_1.bin',image_ref:'original_1.bin',
    page_index:0,confirmed:true,origin:'student'});
  assert.equal(ui.calls.filter(c=>c.url.endsWith('/recognize')).length,0);
});

test('diagramas parciais não são preenchidos artificialmente',async()=>{
  const ui=await screen();
  const a=find(ui,'Posição do desenho A');a.value='4';a.handlers.input();
  find(ui,'Solução já digital').value='Há somente A visível.';
  const diagram=find(ui,'Conferi cada número do desenho com o original do aluno');
  diagram.checked=true;diagram.handlers.change();
  const confirmation=find(ui,'Confirmo o texto da solução');
  confirmation.checked=true;confirmation.handlers.change();
  assert.equal(button(ui).disabled,false);
  await walk(ui.root).find(e=>e.tag==='form').handlers.submit({preventDefault(){}});
  const body=JSON.parse(ui.calls.find(c=>c.url==='/tme/direct-solutions').options.body);
  assert.equal(body.tme_diagrams[0].state.center,null);
  assert.deepEqual(body.tme_diagrams[0].state.positions,{A:4});
});

test('número fracionário na transcrição não pode ser enviado como desenho',async()=>{
  const ui=await screen();
  const a=find(ui,'Posição do desenho A');a.value='3.5';a.handlers.input();
  const diagram=find(ui,'Conferi cada número do desenho com o original do aluno');
  diagram.checked=true;diagram.handlers.change();
  const txt=find(ui,'Solução já digital');txt.value='Desenho';
  const conf=find(ui,'Confirmo o texto da solução');conf.checked=true;conf.handlers.change();
  assert.equal(button(ui).disabled,true);
  assert.match(text(ui.root),/números inteiros/);
});

test('o painel de posições não aparece nos itens (b) ou (c)',async()=>{
  const ui=await screen('b');
  assert.equal(find(ui,'Transcrição estruturada do desenho P2(a)').hidden,true);
});


test('desenho isolado confirmado não exige texto matemático inventado',async()=>{
  const ui=await screen();
  const values={center:5,A:1,E:9,B:2,F:8,C:3,G:7,D:4,H:6};
  for(const [key,value] of Object.entries(values)){
    const input=find(ui,'Posição do desenho '+key);
    input.value=String(value);input.handlers.input();
  }
  assert.equal(find(ui,'Solução já digital').value,'');
  const diagram=find(ui,'Conferi cada número do desenho com o original do aluno');
  diagram.checked=true;diagram.handlers.change();
  const confirmation=find(ui,'Confirmo o texto da solução');
  confirmation.checked=true;confirmation.handlers.change();
  assert.equal(button(ui).disabled,false);
  await walk(ui.root).find(e=>e.tag==='form').handlers.submit({preventDefault(){}});
  const call=ui.calls.find(c=>c.url==='/tme/direct-solutions');
  assert.ok(call);
  const payload=JSON.parse(call.options.body);
  assert.equal(payload.solution,' ');
  assert.equal(payload.tme_diagrams[0].state.center,5);
  assert.equal(Object.keys(payload.tme_diagrams[0].state.positions).length,8);
});
