'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');

class Element{
  constructor(tag){
    this.tag=tag;this.textContent='';this.className='';this.children=[];
    this.dataset={};this.attributes={};this.handlers={};this.open=false;
  }
  appendChild(node){this.children.push(node);return node;}
  append(...nodes){nodes.forEach(node=>this.appendChild(node));}
  replaceChildren(...nodes){this.children=nodes;}
  setAttribute(name,value){this.attributes[name]=String(value);}
  addEventListener(name,handler){this.handlers[name]=handler;}
}
const walk=node=>[node,...node.children.flatMap(walk)];
const matching=(host,cls)=>walk(host).filter(n=>n.className.split(' ').includes(cls));
function setup(){
  const root={
    ConfiaRecognitionView:{renderMathText(el,text){el.textContent=String(text);}},
    ConfIAReport:{presentation:{
      rubricItems:record=>record.rubric_assessment?.items||[],
      isDecided:item=>typeof item.points==='number'&&Number.isFinite(item.points),
      renderTechnicalDetails:()=>{const e=new Element('details');e.className='technical-details';return e;},
      renderEnvironment:()=>{const e=new Element('details');e.className='analysis-environment';return e;},
    }},
  };
  const document={createElement:tag=>new Element(tag)};
  vm.runInNewContext(fs.readFileSync(
    'app/confia_lean_auditor/static/tme/workspace-report.js','utf8'),
    {window:root,document});
  return root;
}
function sample(score='10'){
  const criteria=[1,2].map(i=>({
    id:'criterion_'+i,points:5,max_points:5,
    description:i===1?'Subtrai 6 de ambos os membros e obtém 2x=12.':
      'Conclui x=6 e verifica a equação original.',
    assessment_note:i===1?'A transformação equivalente está correta.':
      'A conclusão e a verificação são válidas.',
    evidence:i===1?['Subtraio 6 de ambos os lados: 2x=12.']:
      ['Divido por 2: x=6.','Verificação: 2*6+6=18.'],
    verification_level:'SEMANTIC_NOT_FORMAL',verification_status:'semantic',
  }));
  const decisions=criteria.map((item,i)=>({
    criterion_id:item.id,description:item.description,explanation:item.assessment_note,
    evidence:item.evidence,semantic_trace:{
      decision:'met',request:{criterion:{title:i===0?'Transformação equivalente':'Conclusão e verificação'}},
    },
  }));
  const reconcile=criteria.map(item=>({
    criterion_id:item.id,max_points:'5',grader_points:'5',
    reviewer_points:'5',reconciled_points:'5',status:'AGREEMENT_UNVERIFIED',
    automation:'REVIEW_ONLY',reason:'Concordância semântica; confirmar com professor.',
    review_required:true,
  }));
  return {
    data:{engine_mode:'DYNAMIC',score:10,max_score:10,review_required:true,
      rubric_assessment:{items:criteria},decisions,analysis:{claims:[
        {claim_id:'sem1',text:'Subtraio 6 de ambos os lados: 2x=12.',
         verification_status:'REVIEW_ONLY'},
      ]},uncertainty:['Preparação exige revisão docente.']},
    options:{uiState:{},auditRun:{status:'COMPLETED'},
      reconciliation:{reconciled_suggested_score:score,grader_score_snapshot:'10',
        max_score:'10',criteria:reconcile,policy_profile:'SCHOOL_EXAM',
        review_required:true,review_reasons:['Conferência docente necessária.']},
      independentReview:{review:{status:'COMPLETED',
        phase_a:{criterion_reviews:[],warnings:[]},
        comparison:{conflicting_criteria:[],agreement_count:2,
                    criteria:[],exact_agreement:true}}},
    },
  };
}

test('DYNAMIC 10/10 harmoniza cartão, critérios em células e auditoria recolhida',()=>{
  const root=setup(),{data,options}=sample(),host=new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,options);
  assert.equal(matching(host,'review-score')[0].textContent,'10 / 10');
  assert.match(matching(host,'review-verdict')[0].textContent,
    /Pontuação determinada · conferência docente necessária/);
  assert.ok(!walk(host).some(x=>x.className==='coverage'),
    'Cobertura duplicada não deve ocupar a coluna de nota');
  const accordion=matching(host,'tme-criteria')[0];
  assert.equal(accordion.tag,'details');
  assert.equal(accordion.open,false);
  assert.match(accordion.children[0].textContent,/Critérios da rubrica · 2 critérios/);
  assert.equal(accordion.children.length,3,'Dois critérios são irmãos diretos');
  const direct=accordion.children.slice(1);
  assert.deepEqual(direct.map(x=>x.dataset.criterionId),['criterion_1','criterion_2']);
  assert.ok(direct.every(x=>x.tag==='details'&&x.open===false));
  assert.ok(direct.every(x=>x.children[0].children.length===2),
    'Rótulo e nota em células separadas como no SPECIALIZED');
  assert.deepEqual(direct.map(x=>x.children[0].children[1].textContent),['5 / 5','5 / 5']);
  assert.match(direct[0].children[0].children[0].textContent,/Transformação equivalente/);
  assert.match(walk(direct[1]).map(x=>x.textContent).join(' '),/Verificação: 2\*6\+6=18/);
  const panels=matching(host,'dynamic-audit-details');
  assert.equal(panels.length,1);
  assert.equal(panels[0].open,false);
  assert.equal(matching(panels[0],'independent-review').length,1);
  assert.equal(matching(panels[0],'dynamic-reconciliation').length,1);
  assert.equal(matching(host,'technical-details').length,1);
  assert.equal(matching(host,'technical-details')[0].open,false,
    'JSON técnico permanece disponível, mas recolhido');
  assert.ok(!walk(host).some(x=>x.textContent==='Critérios da primeira análise'));
});

test('DYNAMIC com reconciliação sem nota não transforma 10 da primeira análise em nota final',()=>{
  const root=setup(),{data,options}=sample(null),host=new Element('div');
  options.reconciliation.criteria[1].status='REVIEW_REQUIRED';
  root.ConfiaWorkspaceReport.render(data,host,options);
  assert.equal(matching(host,'review-score')[0].textContent,'Pontuação não determinada');
  assert.match(matching(host,'review-verdict')[0].textContent,/revisão docente necessária/);
  assert.match(walk(host).map(x=>x.textContent).join(' '),/Primeira análise preservada: 10 \/ 10/);
  const rows=matching(host,'audit-criterion');
  assert.equal(rows.length,2);
  assert.match(rows[1].children[0].children[1].textContent,/provisório/);
  assert.equal(matching(host,'dynamic-audit-details')[0].open,false);
  assert.equal(matching(host,'review-outcome')[0].dataset.correctionStatus,'INCOMPLETE');
});

test('DYNAMIC distingue falha operacional de erro matemático e nunca conclui sem nota',()=>{
  const root=setup(),{data,options}=sample(null),host=new Element('div');
  options.reconciliation.technical_uncertainty=true;
  options.reconciliation.criteria[0].technical_uncertainty=true;
  root.ConfiaWorkspaceReport.render(data,host,options);
  assert.equal(matching(host,'review-outcome')[0].dataset.correctionStatus,'INCOMPLETE');
  assert.match(walk(host).map(x=>x.textContent).join(' '),/Correção não concluída por falha operacional.*não indica erro matemático/);
  const completed=sample(),other=new Element('div');
  root.ConfiaWorkspaceReport.render(completed.data,other,completed.options);
  assert.equal(matching(other,'review-outcome')[0].dataset.correctionStatus,'COMPLETED');
  assert.equal(matching(other,'review-score')[0].textContent,'10 / 10');
});

test('DYNAMIC sem Reconciliation mostra pendência e preserva controles, sem inventar consenso',()=>{
  const root=setup(),{data,options}=sample(),host=new Element('div');
  options.reconciliation=null;
  options.independentReview=null;
  root.ConfiaWorkspaceReport.render(data,host,options);
  assert.equal(matching(host,'review-score')[0].textContent,'10 / 10');
  assert.match(matching(host,'review-verdict')[0].textContent,/reconciliação pendentes/);
  assert.equal(matching(host,'dynamic-audit-details')[0].open,true);
  assert.equal(matching(host,'audit-criterion').length,2);
  assert.ok(walk(host).some(x=>x.textContent==='Solicitar revisão independente'));
  assert.ok(walk(host).some(x=>x.textContent==='Reconciliar sugestão'));
});

test('DYNAMIC: expansão de critérios é mantida no estado UI sem afetar SPECIALIZED',()=>{
  const root=setup(),{data,options}=sample(),host=new Element('div');
  root.ConfiaWorkspaceReport.render(data,host,options);
  const outer=matching(host,'tme-criteria')[0],inner=matching(host,'audit-criterion')[0];
  outer.open=true;outer.handlers.toggle();
  inner.open=true;inner.handlers.toggle();
  assert.equal(options.uiState.dynamicCriteriaOpen,true);
  assert.equal(options.uiState.dynamicCriteriaOpenItems.criterion_1,true);
  const next=new Element('div');
  root.ConfiaWorkspaceReport.render(data,next,options);
  assert.equal(matching(next,'tme-criteria')[0].open,true);
  assert.equal(matching(next,'audit-criterion')[0].open,true);
});

test('DYNAMIC usa tokens existentes e não altera pontuação por CSS',()=>{
  const css=fs.readFileSync('app/confia_lean_auditor/static/tme/correction-workspace.css','utf8');
  assert.match(css,/\.dynamic-criteria \.audit-criterion > summary \.criterion-label/);
  assert.match(css,/\.tme-criteria \.audit-criterion > summary/);
  assert.match(css,/\.dynamic-audit-details > summary/);
});
