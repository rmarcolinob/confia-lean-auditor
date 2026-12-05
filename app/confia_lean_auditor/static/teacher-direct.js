/* Direct UI orchestration; existing stores, acceptance, engines and reports own all results. */
(function(root){
  'use strict';
  const confirmation='Conferi explicitamente a transcrição com a solução original antes da auditoria.';
  const n=(tag,text)=>{const el=document.createElement(tag);if(text!=null)el.textContent=text;return el;};
  const field=(text,el)=>{const label=n('label',text);label.append(el);return label;};
  async function request(url,body){
    const response=await fetch(url,body===undefined?{credentials:'same-origin'}:{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:data.detail?.message||'Não foi possível concluir. Seus dados foram mantidos.');return data;
  }
  function create({host,problemId,tmeItemIds=[],onOpen=()=>{},setBusy=()=>{},dynamic=false,ready=()=>true}){
    let busy=false,disposed=false,original=null,previewUrl=null,mode='image',attempt=null,attemptText=null,recognized=null,auditKey=null,generation=0;
    const form=n('form');form.className='dynamic-form tme-panel';
    const status=n('p'),result=n('section'),preview=n('div'),digital=n('div'),solution=n('textarea'),check=n('input');
    status.setAttribute('role','status');result.setAttribute('aria-label','Resultado da correção');result.setAttribute('aria-live','polite');
    solution.rows=8;solution.maxLength=20000;solution.setAttribute('aria-label','Solução já digital');check.type='checkbox';check.setAttribute('aria-label','Confirmo o texto da solução');
    const file=n('input');file.type='file';file.accept='application/pdf,image/jpeg,image/png,image/webp';file.setAttribute('aria-label','Fazer upload da solução');
    const camera=n('input');camera.type='file';camera.accept='image/*';camera.setAttribute('capture','environment');camera.setAttribute('aria-label','Tirar foto da solução');
    const photoButton=n('button','Foto ou upload'),textButton=n('button','Solução já digital');
    for(const button of [photoButton,textButton]){button.type='button';button.className='tme-button secondary';}
    const uploads=n('div');uploads.className='direct-uploads';digital.className='direct-reading';preview.className='direct-preview';uploads.append(field('Tirar foto',camera),field('Fazer upload · PDF, JPG, PNG ou WebP',file),preview);
    if(root.ConfiaTmeHome?.icon){photoButton.prepend(root.ConfiaTmeHome.icon('camera'));textButton.prepend(root.ConfiaTmeHome.icon('file-text'));}
    const submit=n('button','Corrigir solução');submit.type='submit';submit.className='tme-button';
    const readingHelp=n('p','Para soluções que já existem em texto digital, cole o conteúdo abaixo. Não é necessário transcrever manuscritos: imagens aguardam a integração de leitura automática.');
    digital.append(readingHelp,field('Solução já digital',solution),field('Confirmo que este texto corresponde à solução a corrigir',check));
    const actualProblemId=typeof problemId==='function'?problemId():problemId;
    const isTmeScope=!dynamic&&/^TME2026P[1-5]$/.test(actualProblemId);
    // The API catalog is checked against the actual pauta by list_tme_problem_catalog.
    // Never infer a list of items from a problem number in the UI.
    const itemIds=Array.isArray(tmeItemIds)
      ?tmeItemIds.filter((id,index)=>/^[a-d]$/.test(id)&&tmeItemIds.indexOf(id)===index)
      :[];
    const itemsAvailable=!isTmeScope||itemIds.length>0&&itemIds.length===tmeItemIds.length;
    const itemSelect=isTmeScope?n('select'):null;
    const p2Graphic=!dynamic&&actualProblemId==='TME2026P2';
    const diagramBox=p2Graphic?n('fieldset'):null;
    const diagramCheck=p2Graphic?n('input'):null;
    const diagramInputs={};
    if(diagramBox){
      diagramBox.className='tme-p2-diagram';
      diagramBox.setAttribute('aria-label','Transcrição estruturada do desenho P2(a)');
      diagramBox.append(n('legend','Transcrição conferida das posições do desenho P2(a)'),
        n('p','Informe apenas os números efetivamente visíveis na imagem do aluno. Campos vazios permanecem desconhecidos; não complete o desenho com o gabarito.'));
      const positions=['center','A','B','C','D','E','F','G','H'];
      for(const position of positions){
        const input=n('input');input.type='number';input.min='-1000000';
        input.max='1000000';input.step='1';input.placeholder='—';
        input.setAttribute('aria-label','Posição do desenho '+position);
        diagramInputs[position]=input;
        diagramBox.append(field(position==='center'?'Centro X':position,input));
        input.addEventListener('input',()=>{
          diagramCheck.checked=false;check.checked=false;
          attempt=null;attemptText=null;auditKey=null;
          result.replaceChildren();update();
        });
      }
      diagramCheck.type='checkbox';diagramCheck.setAttribute('aria-label',
        'Conferi cada número do desenho com o original do aluno');
      diagramCheck.addEventListener('change',update);
      diagramBox.append(field('Conferi cada número do desenho com o original do aluno',diagramCheck));
      uploads.append(diagramBox);
    }
    if(itemSelect){
      itemSelect.setAttribute('aria-label','Item da resolução TME');
      for(const [value,label] of [
        ['','Selecione o item da resposta'],
        ...itemIds.map(id=>[id,`Item (${id})`]),
        ['complete',`Resolução completa — identificar ${itemIds.map(id=>`[${id}]`).join(', ')}`]
      ]){
        const option=n('option',label);
        option.value=value;
        itemSelect.append(option);
      }
      itemSelect.addEventListener('change',()=>choose(mode));
    }
    form.append(
      n('h2','Solução do aluno'),
      ...(itemSelect?[field('Item a corrigir',itemSelect)]:[]),
      photoButton,textButton,uploads,digital,status,submit
    );
    host.append(form,result);
    const pid=()=>typeof problemId==='function'?problemId():problemId;
    function release(){if(previewUrl)URL.revokeObjectURL(previewUrl);previewUrl=null;}
    function update(){
      // With a photo/PDF, the teacher may explicitly transcribe and confirm
      // the reading while preserving the original. This is NOT automatic OCR.
      digital.hidden=mode==='image'&&!recognized&&!original;
      uploads.hidden=mode==='digital';
      if(diagramBox)diagramBox.hidden=!(mode==='image'&&original&&
        original.type!=='application/pdf'&&itemSelect?.value==='a');
      readingHelp.textContent=mode==='image'
        ?diagramBox&&!diagramBox.hidden
          ?'Transcreva somente o texto realmente escrito. Se o item (a) contém apenas o desenho, deixe a transcrição textual vazia e confirme as posições estruturadas na imagem.'
          :'Original anexado: transcreva fielmente a solução depois de conferi-la com a imagem/PDF. A correção usará o texto confirmado e preservará o original; não há reconhecimento automático neste percurso.'
        :'Para soluções que já existem em texto digital, cole o conteúdo abaixo. Não é necessário transcrever manuscritos: imagens aguardam a integração de leitura automática.';
      photoButton.setAttribute('aria-pressed',String(mode==='image'));textButton.setAttribute('aria-pressed',String(mode==='digital'));
      const explicitHeaders=solution.value.split(/\r?\n/).map(line=>
        /^\s*(?:\[([a-d])\]|\(([a-d])\)|([a-d])\)|Item\s+\(([a-d])\))(?=\s|$)/i.exec(line))
        .filter(Boolean).map(match=>match.slice(1).find(Boolean).toLowerCase());
      const diagramValues=Object.values(diagramInputs).map(input=>String(input.value||'').trim());
      const diagramHasNumbers=diagramValues.some(Boolean);
      const diagramInvalid=diagramValues.some(value=>value!=='' &&
        (!Number.isInteger(Number(value))||Math.abs(Number(value))>1000000));
      const diagramRequired=Boolean(diagramBox&&!diagramBox.hidden&&diagramHasNumbers);
      const diagramUnconfirmed=diagramRequired&&!diagramCheck.checked;
      const missingItemHeader=itemSelect?.value==='complete' &&
        !explicitHeaders.some(id=>itemIds.includes(id));
      const invalidItemHeader=itemSelect?.value==='complete' &&
        explicitHeaders.some(id=>!itemIds.includes(id));
      submit.disabled=busy||!ready()||!check.checked||
        (!recognized&&mode==='image'&&!original)||(!solution.value.trim()&&!diagramRequired)||
        Boolean(itemSelect&&!itemSelect.value)||!itemsAvailable||
        missingItemHeader||invalidItemHeader||diagramInvalid||diagramUnconfirmed;
      if(diagramInvalid)
        status.textContent='Transcreva somente números inteiros visíveis no desenho.';
      else if(diagramUnconfirmed)
        status.textContent='Confirme que as posições do desenho correspondem à imagem do aluno.';
      else if(!itemsAvailable)
        status.textContent='Os itens da pauta estão indisponíveis no catálogo; atualize o problema antes de corrigir.';
      else if(invalidItemHeader)
        status.textContent='A resposta contém um item que não pertence à pauta deste problema.';
      else if(missingItemHeader)
        status.textContent=`Identifique o item no início da linha (por exemplo, [${itemIds[0]}] resposta) ou selecione um único item.`;
    }
    function choose(value){
      if(busy)return;mode=value;recognized=null;attempt=null;attemptText=null;auditKey=null;check.checked=false;
      if(diagramCheck)diagramCheck.checked=false; // Changing mode/item requires renewed visual confirmation.
      solution.readOnly=false;result.replaceChildren();
      status.textContent=value==='image'
        ?'Selecione uma foto ou PDF e transcreva a solução; sem reconhecimento manuscrito automático.'
        :'Somente o texto digital será corrigido; nenhum arquivo será interpretado.';update();
    }
    photoButton.addEventListener('click',()=>choose('image'));textButton.addEventListener('click',()=>choose('digital'));
    check.addEventListener('change',update);solution.addEventListener('input',()=>{check.checked=false;attempt=null;attemptText=null;auditKey=null;result.replaceChildren();update();});
    async function selectFile(input){
      if(busy)return;choose('image');release();preview.replaceChildren();original=input.files?.[0]||null;
      if(diagramBox){
        for(const control of Object.values(diagramInputs))control.value='';
        diagramCheck.checked=false;
      }
      if(!original)return;
      if(!['application/pdf','image/jpeg','image/png','image/webp'].includes(original.type)||original.size>20*1024*1024){input.value='';original=null;status.textContent='Use PDF, JPG, PNG ou WebP de até 20 MiB.';return;}
      previewUrl=URL.createObjectURL(original);const view=n(original.type==='application/pdf'?'iframe':'img');view.src=previewUrl;view.title='Solução original';view.alt='Solução original';view.style.width='100%';view.style.maxHeight='32rem';if(original.type==='application/pdf')view.style.height='32rem';
      preview.append(n('p',original.name),view);
      update();
      status.textContent='Original selecionado para visualização local. Confira a imagem e digite a transcrição antes de corrigir; nenhum texto ou nota foi gerado automaticamente.';
    }
    file.addEventListener('change',()=>selectFile(file));camera.addEventListener('change',()=>selectFile(camera));
    async function originalPayload(file){
      if(!file)return null;
      const base64=await new Promise((resolve,reject)=>{
        const reader=new FileReader();
        reader.onload=()=>{
          const text=String(reader.result||'');
          const encoded=text.includes(',')?text.slice(text.indexOf(',')+1):'';
          if(!encoded)return reject(new Error('Original sem conteúdo legível pelo navegador.'));
          resolve(encoded);
        };
        reader.onerror=()=>reject(new Error('Não foi possível preparar o original para preservação.'));
        reader.readAsDataURL(file);
      });
      return {media_type:file.type,content_base64:base64};
    }
    async function history(c){const base=`/tme/cases/${c.case_id}`;const rows=await request(base+'/transcriptions');if(!rows.length)throw Error('Leitura automática ainda não disponível.');return request(base+'/transcriptions/'+rows[0].transcription.transcription_id);}
    function savedLink(c){const link=n('a','Consultar histórico e decisão docente');link.href=`/tme?case_id=${encodeURIComponent(c.case_id)}`;link.className='tme-button secondary';return link;}
    async function showRun(c,run){
      result.replaceChildren(n('h2','Resultado da correção'),savedLink(c));
      if(run.status!=='COMPLETED'||!run.result){result.append(n('p','Falha técnica da auditoria. Isso não indica erro matemático e não produz nota.'));return;}
      let rec=null,review=null,reviewError='';
      if(dynamic)try{
        const completed=await root.ConfIADynamicCorrection.complete({caseId:c.case_id,run,api:request,post:request});rec=completed?.reconciliation;
        const rows=await request(`/dynamic/attempts/${c.case_id}/audits/${run.audit_run_id}/independent-reviews`);review=rows.find(r=>!r.stale);
      }catch(error){reviewError='Grader preservado. Reviewer ou Reconciliation pendente; nenhuma nota final foi confirmada.';}
      if(disposed)return;
      result.append(n('p',reviewError||'Resultado registrado. Abrindo a análise detalhada…'));
    }
    form.addEventListener('submit',async event=>{
      event.preventDefault();update();if(submit.disabled||disposed)return;
      busy=true;setBusy(true);const controls=[...form.querySelectorAll('input,textarea,button')];controls.forEach(el=>el.disabled=true);
      let openAfter=null;
      try{
        // No mathematics is fabricated for a diagram-only response.
        const submittedText=solution.value.trim()?solution.value:' ';
        if(!recognized && (!attempt||attemptText!==submittedText)){
          status.textContent='Preservando solução digital…';
          const originalDocument=mode==='image'&&!recognized?await originalPayload(original):null;
          const diagramValues=Object.fromEntries(Object.entries(diagramInputs)
            .map(([name,input])=>[name,String(input.value||'').trim()]));
          const diagramProvided=diagramBox&&!diagramBox.hidden&&
            Object.values(diagramValues).some(Boolean)&&diagramCheck.checked;
          const diagramState=diagramProvided?{
            state:{
              center:diagramValues.center===''?null:Number(diagramValues.center),
              positions:Object.fromEntries(Object.entries(diagramValues)
                .filter(([name,value])=>name!=='center'&&value!=='')
                .map(([name,value])=>[name,Number(value)]))
            },
            source:{source_ref:'original_1.bin',image_ref:'original_1.bin',
              page_index:0,confirmed:true,origin:'student'}
          }:null;
          attempt=await request('/tme/direct-solutions',{problem_id:pid(),external_candidate_ref:'SOL-'+root.crypto.randomUUID(),solution:submittedText,
        ...(originalDocument?{original:originalDocument}:{}),
        ...(diagramState?{tme_diagrams:[diagramState]}:{}),
        ...(itemSelect?.value&&itemSelect.value!=='complete'
          ?{tme_item_id:itemSelect.value}:{}),
        allow_preparation_review:true,policy_profile:'SCHOOL_EXAM'});attemptText=submittedText;
        }
        const c=recognized?.case||attempt;
        const h=await history(c),latest=h.revisions.at(-1);
        if(recognized && (h.transcription.transcription_id!==recognized.transcriptionId||latest.revision_number!==recognized.revision)){recognized=null;check.checked=false;throw Error('A leitura automática mudou. Carregue e confira a versão atual antes de corrigir.');}
        if(!recognized && latest.segments.map(s=>[s.text,s.latex].filter(Boolean).join('\n')).join('\n')!==attemptText)throw Error('A solução salva foi alterada em outra revisão. Consulte o histórico antes de corrigir.');
        let acceptance=h.acceptances.find(a=>a.revision_number===latest.revision_number);
        if(!acceptance)acceptance=(await request(`/tme/cases/${c.case_id}/transcriptions/${h.transcription.transcription_id}/accept`,{revision_number:latest.revision_number,reviewer_identity_verified:false,acceptance_note:confirmation})).acceptance;
        status.textContent='Corrigindo com o motor existente…';
        auditKey ||= root.crypto.randomUUID();
        const run=await request(`/tme/cases/${c.case_id}/audits`,{execution_key:auditKey,transcription_id:h.transcription.transcription_id,revision_number:latest.revision_number,acceptance_id:acceptance.acceptance_id});
        // Only a received incomplete result permits a new execution on the next
        // explicit click. A lost HTTP response retains its idempotency key.
        const scoped=run.result?.assessment?.items?.find(i=>i.item_id===itemSelect?.value);
        if(run.status==='FAILED'||(scoped?scoped.status!=='decided':run.result?.score==null))auditKey=null;
        if(disposed)return;await showRun(c,run);if(run.status==='COMPLETED'&&run.result)openAfter=c.case_id;status.textContent=openAfter?'Abrindo a análise completa…':run.status==='COMPLETED'?'Correção disponível abaixo. Confira evidências e pendências.':'Auditoria não concluída; solução preservada.';
      }catch(error){if(!disposed){status.textContent=error.message;if(attempt)result.replaceChildren(savedLink(attempt));}}
      finally{busy=false;if(!disposed){setBusy(false);controls.forEach(el=>el.disabled=false);update();if(openAfter)onOpen(openAfter);}}
    });
    // Integration point for Luis: consume ONLY a server-persisted transcription,
    // preserving its source, revision and acceptance. Never re-label OCR as manual text.
    async function loadAutomaticCase(caseId){
      if(busy||disposed)return;const ticket=++generation;const c=await request(`/tme/cases/${encodeURIComponent(caseId)}`);
      if(c.problem_id!==pid()||Boolean(c.dynamic_context)!==dynamic||c.exam_submission_id)throw Error('Leitura fora do contexto desta correção direta.');
      const h=await history(c),revision=h.revisions.at(-1);
      if(!['automatic','mathpix_strokes','mathpix_image','vision_model','capture'].includes(h.transcription.source)||!revision||revision.input_issues?.some(i=>i.requires_review)||revision.segments.some(s=>s.kind==='unknown'||s.kind==='diagram'))throw Error('Leitura automática ausente ou com trechos não resolvidos.');
      const text=revision.segments.map(s=>[s.text,s.latex].filter(Boolean).join('\n')).join('\n');if(!text.trim())throw Error('Leitura automática vazia.');
      const detail=await request(`/tme/cases/${c.case_id}/submission`);
      if(ticket!==generation||disposed)return;
      recognized={case:c,transcriptionId:h.transcription.transcription_id,revision:revision.revision_number};mode='image';check.checked=false;solution.value=text;solution.readOnly=true;
      preview.replaceChildren(savedLink(c));
      for(const page of detail.submission.page_images||[]){const view=n('img');view.src=`/tme/cases/${c.case_id}/${c.source_mode==='IMAGE_SCAN'?'originals':'pages'}/${page.page_index}`;view.alt=`Original da solução · página ${page.page_index+1}`;view.style.width='100%';preview.append(view);}
      status.textContent='Leitura automática recebida do servidor. Confira o texto antes de corrigir; a origem e a versão serão preservadas.';update();
    }
    function resetContext(){attempt=null;attemptText=null;recognized=null;auditKey=null;check.checked=false;solution.readOnly=false;if(result.children.length)result.replaceChildren(n('p','A configuração mudou. O resultado anterior permanece no histórico; corrija novamente com a rubrica aprovada atual.'));update();}
    choose('image');return {refresh:update,resetContext,loadAutomaticCase,cancel(){disposed=true;++generation;release();}};
  }
  root.ConfIATeacherDirect={create,confirmation};
})(window);
