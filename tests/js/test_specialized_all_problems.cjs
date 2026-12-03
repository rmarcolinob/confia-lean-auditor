'use strict';
// Frontend transport tests only; the catalog mirrors actual pauta item IDs.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {pilot,walk,text}=require('./tme-dom.cjs');

const pid=n=>'TME2026P'+n;
const pauta=n=>JSON.parse(fs.readFileSync('examples/pautas/tme2_problem'+n+'.v1.json','utf8'));
const ids=n=>pauta(n).items.map(item=>item.id);
const catalog=Array.from({length:5},(_,i)=>{
  const n=i+1;
  return {problem_id:pid(n),title:'Problema '+n,
    statement:'Enunciado de demonstração',
    statement_blocks:ids(n).map(item_id=>({type:'text',item_id,text:'Item ('+item_id+')'}))};
});
const find=(ui,label)=>walk(ui.root).find(node=>node.attributes['aria-label']===label);
async function screen(n,entries=catalog){
  const ui=await pilot({initialSearch:'?view=new&mode=specialized',catalog:entries,
    mockFetch:url=>url==='/tme/direct-solutions'
      ?{ok:false,json:async()=>({detail:'Teste não publica caso'})}:undefined});
  const problem=find(ui,'Problema preparado');
  problem.value=pid(n);await problem.handlers.change();
  await ui.click('Solução já digital');
  return ui;
}
function answer(ui,txt){
  const solution=find(ui,'Solução já digital');solution.value=txt;
  const check=find(ui,'Confirmo o texto da solução');
  check.checked=true;check.handlers.change();
  return solution;
}
const correct=ui=>walk(ui.root).find(n=>n.tag==='button'&&n.textContent==='Corrigir solução');
for(const n of [1,2,3,4,5]){
  test('P'+n+': seletor expõe exatamente os itens autorizados pela pauta',async()=>{
    const ui=await screen(n);
    const dropdown=find(ui,'Item da resolução TME');
    assert.ok(dropdown);
    assert.deepEqual(dropdown.children.map(node=>node.value),['',...ids(n),'complete']);
    for(const id of ids(n))assert.equal(
      dropdown.children.some(node=>node.textContent==='Item ('+id+')'),true);
    const id=ids(n).at(-1);
    dropdown.value=id;dropdown.handlers.change();
    const solution=answer(ui,'Cálculo do participante; sem extrapolar.');
    assert.equal(correct(ui).disabled,false);
    await walk(ui.root).find(node=>node.tag==='form')
      .handlers.submit({preventDefault(){}});
    const call=ui.calls.find(row=>row.url==='/tme/direct-solutions');
    assert.ok(call);
    const submitted=JSON.parse(call.options.body);
    assert.equal(submitted.problem_id,pid(n));
    assert.equal(submitted.tme_item_id,id);
    assert.equal(submitted.solution,solution.value);
  });
  test('P'+n+': resolução completa exige ao menos um marcador autorizado',async()=>{
    const ui=await screen(n);
    const select=find(ui,'Item da resolução TME');
    select.value='complete';select.handlers.change();
    answer(ui,'Cálculo sem item identificado.');
    assert.equal(correct(ui).disabled,true);
    answer(ui,'['+ids(n)[0]+'] 7');
    assert.equal(correct(ui).disabled,false);
    await walk(ui.root).find(node=>node.tag==='form')
      .handlers.submit({preventDefault(){}});
    const call=ui.calls.find(row=>row.url==='/tme/direct-solutions');
    assert.ok(call);
    const submitted=JSON.parse(call.options.body);
    assert.equal(submitted.solution,'['+ids(n)[0]+'] 7');
    assert.equal('tme_item_id' in submitted,false);
  });
}
for(const n of [2,3,4]){
  test('P'+n+': marcador [d] fora da pauta é explicitamente bloqueado',async()=>{
    const ui=await screen(n);
    const select=find(ui,'Item da resolução TME');
    select.value='complete';select.handlers.change();
    answer(ui,'[a] 5\n[d] 16');
    assert.equal(correct(ui).disabled,true);
    assert.match(text(ui.root),/não pertence à pauta/);
    assert.equal(ui.calls.filter(call=>call.url==='/tme/direct-solutions').length,0);
  });
}
test('catálogo incompleto não autoriza adivinhar os itens do problema',async()=>{
  const incomplete=[{problem_id:pid(3),title:'Problema 3',statement:'Enunciado'}];
  const ui=await screen(3,incomplete);
  const select=find(ui,'Item da resolução TME');
  assert.ok(select);
  select.value='complete';select.handlers.change();
  answer(ui,'[a] 1');
  assert.equal(correct(ui).disabled,true);
  assert.match(text(ui.root),/itens da pauta estão indisponíveis/);
});
