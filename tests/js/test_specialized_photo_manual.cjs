'use strict';
// Transport-only. An original is preserved, but no AI/OCR text is invented.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {File}=require('node:buffer');
const {pilot,walk,text}=require('./tme-dom.cjs');

const catalog=Array.from({length:5},(_,i)=>{
  const n=i+1;
  const ids=JSON.parse(fs.readFileSync('examples/pautas/tme2_problem'+n+'.v1.json','utf8'))
    .items.map(item=>item.id);
  return {problem_id:'TME2026P'+n,title:'Problema '+n,
    statement:'Teste de transcrição conferida',
    statement_blocks:ids.map(item_id=>({type:'text',item_id,text:'Item '+item_id}))};
});
const find=(ui,label)=>walk(ui.root).find(node=>node.attributes['aria-label']===label);
const correct=ui=>walk(ui.root).find(node=>node.tag==='button'&&node.textContent==='Corrigir solução');

for(const n of [1,2,3,4,5]){
 test('P'+n+': foto preservada com texto humano sem simular OCR',async()=>{
   const ui=await pilot({initialSearch:'?view=new&mode=specialized',catalog,
      mockFetch:url=>url==='/tme/direct-solutions'
        ?{ok:false,json:async()=>({detail:'Teste não publica caso'})}:undefined});
   const problem=find(ui,'Problema preparado');
   problem.value='TME2026P'+n;await problem.handlers.change();
   const item=find(ui,'Item da resolução TME');
   item.value='a';item.handlers.change();
   await ui.click('Foto ou upload');
   const file=new File([Buffer.from('original-mock-'+n)],'folha.png',{type:'image/png'});
   const upload=find(ui,'Fazer upload da solução');
   upload.files=[file];
   await upload.handlers.change();
   assert.equal(correct(ui).disabled,true,'Original sozinho não vira avaliação');
   const solution=find(ui,'Solução já digital');
   assert.equal(solution.value,'');
   solution.value='Transcrição conferida do item (a).';
   const check=find(ui,'Confirmo o texto da solução');
   check.checked=true;check.handlers.change();
   assert.equal(correct(ui).disabled,false);
   await walk(ui.root).find(node=>node.tag==='form').handlers.submit({preventDefault(){}});
   const call=ui.calls.find(row=>row.url==='/tme/direct-solutions');
   assert.ok(call);
   const request=JSON.parse(call.options.body);
   assert.equal(request.problem_id,'TME2026P'+n);
   assert.equal(request.tme_item_id,'a');
   assert.equal(request.solution,'Transcrição conferida do item (a).');
   assert.equal(request.original.media_type,'image/png');
   assert.equal(Buffer.from(request.original.content_base64,'base64').toString(),'original-mock-'+n);
   assert.equal(ui.calls.filter(row=>row.url.endsWith('/recognize')&&row.options.method==='POST').length,0);
   assert.match(text(ui.root),/não há reconhecimento automático|nenhuma leitura automática|não há reconhecimento manuscrito automático|sem reconhecimento automático|leitura manuscrita não é automática/i);
 });
}

test('upload sem transcrição ou sem confirmação não envia nenhuma correção',async()=>{
  const ui=await pilot({initialSearch:'?view=new&mode=specialized',catalog});
  const problem=find(ui,'Problema preparado');problem.value='TME2026P4';await problem.handlers.change();
  const item=find(ui,'Item da resolução TME');item.value='b';item.handlers.change();
  await ui.click('Foto ou upload');
  const upload=find(ui,'Fazer upload da solução');
  upload.files=[new File([Buffer.from('sample')],'folha.png',{type:'image/png'})];
  await upload.handlers.change();
  assert.equal(correct(ui).disabled,true);
  find(ui,'Solução já digital').value='Textual';
  const check=find(ui,'Confirmo o texto da solução');check.checked=false;check.handlers.change();
  assert.equal(correct(ui).disabled,true);
  await walk(ui.root).find(node=>node.tag==='form').handlers.submit({preventDefault(){}});
  assert(!ui.calls.some(row=>row.url==='/tme/direct-solutions'));
});
