(function () {
  "use strict";
  const root = document.querySelector("#app");
  const state = { cases: [], current: null, history: null, audit: null, photos: [], message: "",
    feedback: null, busy: false, adjusting: false, cache: new Map(), view: "home", homePeriod: "today", generation: 0, filters: { cases: {}, results: {} } };
  const Home = window.ConfiaTmeHome;
  const Workspace = window.ConfiaCorrectionWorkspace;
  const Views = window.ConfiaTmeViews;
  const incompleteMessage = "Correção não concluída: há critérios pendentes e nenhuma nota final. A solução está preservada. Se o serviço foi interrompido, aguarde a liberação operacional antes de solicitar nova análise.";
  const incomplete = (c, run) => run?.status === "COMPLETED" &&
    (c.exam_submission_id ? run.suggested_score == null || run.analysis_status === 'INCOMPLETE' :
      c.dynamic_context ? local(c).reconciliation?.reconciled_suggested_score == null || Boolean(local(c).reconciliation?.technical_uncertainty) : run.result?.score == null);
  let fullExam, preparation;
  const viewNames = {home:"home",queue:"cases",cases:"cases",new:"new",results:"results",exams:"exams"};
  let currentURL = "", returnTo = {view:"cases",params:{}};
  function locationRoute() {
    const query = new URLSearchParams(window.location.search || "");
    if(query.get("case_id")) return {view:"workspace",caseId:query.get("case_id")};
    if(query.get("exam_submission_id")) return {view:"workspace",examId:query.get("exam_submission_id"),attemptId:query.get("question_attempt_id")};
    const params={};for(const key of ["search","question","status","source","origin","sample","exam","page","mode","problem_id","assessment_id","step"]) if(query.get(key))params[key]=query.get(key);
    return {view:viewNames[query.get("view")] || "home",params};
  }
  function writeRoute(view, params={}, caseId=null, replace=false) {
    const query=new URLSearchParams();
    if(params.exam_submission_id){query.set("exam_submission_id",params.exam_submission_id);if(params.question_attempt_id)query.set("question_attempt_id",params.question_attempt_id);}
    else if(caseId) query.set("case_id",caseId);
    else { if(view!=="home")query.set("view",view==="cases"?"queue":view);for(const key of ["search","question","status","source","origin","sample","exam","page","mode","problem_id","assessment_id","step"])if(params[key]&&!(key==="page"&&String(params[key])==="1"))query.set(key,params[key]); }
    const url="/tme"+(query.toString()?`?${query}`:"");
    const changed=url!==currentURL;
    if(changed || replace)window.history?.[replace?"replaceState":"pushState"]?.({tme:true,origin:returnTo},"",url);
    currentURL=url;
    for (const link of document.querySelectorAll("[data-correction-view]")) {
      link.setAttribute("aria-current", link.dataset.correctionView === view && (!link.dataset.mode || link.dataset.mode === params.mode) ? "page" : "false");
    }
    return changed;
  }
  const route = id => writeRoute("workspace",{},id);
  function navigate(view, params, record=true) {
    if(state.busy)return;
    document.querySelector(".home-avatar")?.removeAttribute("open");
    view=viewNames[view] || "home";
    if(view==="cases"||view==="exams"){
      state.filters[view]=params ? {...params} : {...(state.filters[view]||{})};
      params=state.filters[view];
    }else params=view==="new" ? {mode:params?.mode,problem_id:params?.problem_id,assessment_id:params?.assessment_id,step:params?.step} : {};
    if(record && !writeRoute(view,params) && state.view===view && state.navigationPending)return state.navigationPending;
    fullExam?.cancel(); preparation?.cancel(); preparation=null;
    window.scrollTo(0,0);document.querySelector("#main")?.scrollTo?.(0,0);
    const pending=Promise.resolve(view==="home"?home():view==="new"?newCase(params):listing(view)).catch(showError)
      .finally(()=>{if(state.navigationPending===pending)state.navigationPending=null;});
    state.navigationPending=pending;return pending;
  }
  async function restoreRoute(){
    const target=locationRoute();
    if(state.busy){window.history?.replaceState?.({tme:true,origin:returnTo},"",currentURL);return;}
    currentURL="/tme"+(window.location.search||"");
    returnTo=window.history?.state?.origin||{view:"cases",params:{}};
    if(target.examId)return openExam(target.examId,target.attemptId,false);
    if(target.caseId)return openCase(target.caseId,false).catch(showError);
    return navigate(target.view,target.params,false);
  }
  window.addEventListener("popstate",restoreRoute);
  async function home() {
    state.view = "home";
    const generation = ++state.generation;
    let summary;
    const render = status => {
      if (generation !== state.generation) return;
      show(Home.TmeHome({ summary, state: status, period: state.homePeriod,
        changePeriod: async value => { state.homePeriod = value; await home(); document.querySelector(".home-overview select")?.focus(); }, navigate,
        open: id => openCase(id).catch(showError), retry: home }));
    };
    render("loading");
    try { summary = await api(`/tme/home-summary?period=${encodeURIComponent(state.homePeriod)}`); render("success"); if(fullExam&&generation===state.generation)await fullExam.list(root,()=>generation===state.generation).catch(()=>{}); } catch (_) { summary = undefined; render("error"); }
  }
  const Scan = window.ConfiaTMEScan;
  const maxPages = Scan.maxPages;
  const node = (tag, value, className) => {
    const item = document.createElement(tag);
    if (value !== undefined) item.textContent = value;
    if (className) item.className = className;
    return item;
  };
  const btn = (label, action, cls = "") => {
    const item = node("button", label, cls); item.type = "button"; item.addEventListener("click", action); return item;
  };
  const card = (title) => { const item = node("section", undefined, "card"); if (title) item.appendChild(node("h2", title)); return item; };
  const actions = (...children) => { const item = node("div", undefined, "actions"); item.append(...children); return item; };
  const field = (title, control) => { const label = node("label", title); label.appendChild(control); return label; };
  const show = (...children) => { root.dataset.view = state.view; if (document.body) document.body.dataset.view = state.view; root.replaceChildren(...children); renderRecentCases(); };
  const note = (message, error = false) => { const p = node("p", message, `message${error ? " error" : ""}`); p.setAttribute("role", "status"); p.setAttribute("aria-live", "polite"); return p; };
  async function api(path, options = {}) {
    const response = await fetch(path, { cache: "no-store", credentials: "same-origin", ...options,
      headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...(options.headers || {}) } });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const captureError = path.startsWith("/tme/exam-submissions") && ({
        409: "A prova ou associação mudou. Reabra a prova e confira os dados antes de tentar novamente.",
        413: "A prova excede o limite de envio. Use até 40 MiB de originais.",
        422: "Confira o código e os arquivos: PDF íntegro e sem senha, ou imagens válidas, até 50 páginas e 20 MiB por arquivo."
      })[response.status];
      const error = new Error(response.status === 401 ? "A sessão não está disponível. Acesse novamente para continuar." : captureError || "Não foi possível concluir esta etapa. Tente novamente.");
      error.code = data?.error_code; error.status=response.status; throw error;
    }
    return data;
  }
  // Keep the existing in-page router and its busy-state protection.
  for (const link of document.querySelectorAll("[data-correction-view]")) link.addEventListener("click", event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (state.busy || [...state.cache.values()].some(s => s.readingDirty)) {
      const notice = document.querySelector("#platform-session-status");
      if (notice) { notice.hidden = false; notice.textContent = "Conclua a operação e salve ou descarte a edição da transcrição antes de sair."; }
      return;
    }
    navigate(link.dataset.correctionView, {mode:link.dataset.mode});
  });
  for (const link of document.querySelectorAll("[data-platform-exit]")) link.addEventListener("click", event => {
    if (state.busy || [...state.cache.values()].some(s => s.readingDirty)) {
      event.preventDefault();
      const notice = document.querySelector("#platform-session-status");
      if (notice) { notice.hidden = false; notice.textContent = "Conclua a operação e salve ou descarte a edição da transcrição antes de sair."; }
    }
  });
  const post = (path, value) => api(path, { method: "POST", body: JSON.stringify(value) });
  const problemPresentation = p => {
    const id = p.problem_id || p.id;
    const match = /^(ITA|TME)(\d{4})(?:F(\d+))?([QP])(\d+)$/.exec(id);
    if (!match) return { id, group: "Outras questões", label: id, number: 0 };
    const [, competition, year, explicitPhase, type, number] = match;
    const phase = Number(explicitPhase || (competition === "TME" ? 2 : 1));
    return { id, group: `${competition === "TME" ? "TME²" : competition} ${year} — ${phase}ª fase`,
      label: `${type === "P" ? "Problema" : "Questão"} ${Number(number)}`, number: Number(number) };
  };
  async function refreshCases() {
    if (!state.caseRequest) state.caseRequest = api("/tme/cases").finally(() => { state.caseRequest = null; });
    state.cases = await state.caseRequest; state.casesLoaded = true;
  }
  const local = c => {
    if (!state.cache.has(c.case_id)) state.cache.set(c.case_id, { page: 0, zoom: 1, rotation: 0, tab: c.data_origin === "synthetic_demo" ? "transcript" : "original", draft: {}, editors: {}, audits: null, history: null, decision: undefined, detail: null, feedback: null });
    return state.cache.get(c.case_id);
  };
  const questionNumber = c => c.question_order || c.problem_id.match(/[QP](\d+)$/)?.[1];
  function renderRecentCases() {
    const recent = document.querySelector("#recent-cases"); if (!recent) return;
    recent.replaceChildren();
    const entries = state.current ? [state.current, ...state.cases.filter(c => c.case_id !== state.current.case_id)] : state.cases;
    for (const c of entries.slice(0, 8)) {
      const item = btn("", () => { if (!state.busy) openCase(c.case_id).catch(showError); }, "recent-case");
      item.title = `${c.external_candidate_ref} · ${c.problem_id} · ${caseStatus(c)}`;
      item.setAttribute("aria-label", `Abrir ${item.title}`);
      item.setAttribute("aria-current", state.view === "workspace" && state.current?.case_id === c.case_id ? "page" : "false");
      const indicator = node("span", "", "case-dot"); indicator.dataset.status = caseStatus(c); indicator.setAttribute("aria-hidden", "true");
      item.append(indicator, node("span", c.external_candidate_ref, "recent-code"), node("span", questionNumber(c) ? `Q${questionNumber(c)}` : c.problem_id, "recent-question")); recent.appendChild(item);
    }
    for (const link of document.querySelectorAll("nav [data-view]")) link.setAttribute("aria-current", link.dataset.view === (state.view === "exams" ? "results" : state.view === "workspace" ? "cases" : state.view) ? "page" : "false");
  }
  const origin = c => c.source_mode === "TEXT" ? "Resolução textual" : c.source_mode === "IMAGE_SCAN" ? "Foto / scan" : "Escrita digital";
  const runFor = c => {
    const saved = local(c);
    if(c.exam_submission_id)return saved.audits?.find(r=>!r.stale);
    if(c.dynamic_context)return saved.audits?.[0];
    if (saved.decision?.audit_run_id) return saved.audits?.find(r => r.audit_run_id === saved.decision.audit_run_id);
    return saved.audits?.find(r => !r.stale && r.status === "COMPLETED") || saved.audits?.[0];
  };
  function caseStatus(c) {
    const saved = local(c), run = runFor(c);
    if (c.exam_submission_id) {
      const status=c.review_state || saved.examReview?.state || "PENDING";
      return {PENDING:"Pendente",READY:"Pronta",REVIEW:"Revisão necessária",CONFIRMED:"Confirmada"}[status];
    }
    if (saved.decision || !c.dynamic_context && c.status === "DECIDED") return "Finalizada";
    if (saved.processing === "audit") return "Analisando";
    if (saved.processing === "recognition") return "Reconhecendo";
    if (run?.status === "FAILED" || saved.feedback?.state === "FAILED") return "Falha técnica";
    if (run?.stale) return "Aguardando análise";
    if (run?.result) return run.result.score == null ? "Inconclusiva" : "Aguardando decisão";
    return saved.history ? "Aguardando análise" : "Aguardando reconhecimento";
  }
  async function loadCaseData(c, force = false) {
    const saved = local(c), base = `/tme/cases/${c.case_id}`;
    if(c.exam_submission_id){
      if(force || !saved.loaded){
        const review=await api(`/tme/question-attempts/${c.case_id}/workspace`);
        if(saved.examPages?.map(p=>p.exam_page_id).join()!==review.pages.map(p=>p.exam_page_id).join())saved.originalPages=new Map();
        Object.assign(c,review.question_attempt);
        Object.assign(saved,{examReview:review,examPages:review.pages,history:review.history,audits:review.audits,
          detail:{submission:{page_images:c.source_mode==="TEXT"?[{page_index:0}]:review.pages.map((p,index)=>({page_index:index}))}},loaded:true,loadError:false});
        for(const item of saved.fullExam?.question_attempts||[]){item.review_state=review.question_states?.[item.case_id]||"PENDING";item.human_decision=review.question_decisions?.[item.case_id]||null;}
        if(c.source_mode==="TEXT")saved.originalText=await api(`${base}/original-text`);
        c.human_decision=review.current_human_decision||null;
        const sibling=saved.fullExam?.question_attempts.find(item=>item.case_id===c.case_id);
        if(sibling)sibling.review_state=review.state;c.review_state=review.state;
      }
      return saved;
    }
    if (!c.submission_id) return saved;
    if (force || !saved.loaded) {
      const [summaries, audits, decision, detail, feedback] = await Promise.all([
        api(`${base}/transcriptions`), api(`${base}/audits`), api(`${base}/decision`),
        saved.detail ? Promise.resolve(saved.detail) : api(`${base}/submission`), c.data_origin === "synthetic_demo" ? Promise.resolve(null) : api(`${base}/recognition-status`),
      ]);
      saved.history = summaries.length ? await api(`${base}/transcriptions/${summaries[0].transcription.transcription_id}`) : null;
      if(c.source_mode==="TEXT")saved.originalText=await api(`/tme/cases/${c.case_id}/original-text`);
      Object.assign(saved, { audits, decision, detail, feedback, loaded: true, loadError: false });
      if(c.dynamic_context) {
        saved.independentReviews ||= {};
        const current=audits[0]?.status==="COMPLETED" && !audits[0].stale?audits[0]:null;
        if(current)try {saved.independentReviews[current.audit_run_id]=await api(`/dynamic/attempts/${c.case_id}/audits/${current.audit_run_id}/independent-reviews`);saved.reviewError="";}
        catch(error){saved.reviewError="Não foi possível consultar a revisão independente. A sugestão original permanece preservada.";}
        saved.reconciliation=null;
        try {
          const [policy,rows,history]=await Promise.all([api(`/dynamic/attempts/${c.case_id}/policy`),current?api(`/dynamic/attempts/${c.case_id}/audits/${current.audit_run_id}/reconciliations`):Promise.resolve([]),api(`/dynamic/attempts/${c.case_id}/human-decisions`)]);
          saved.dynamicPolicy=policy;saved.reconciliation=Array.isArray(rows)?rows.find(r=>!r.stale)?.reconciliation:null;
          saved.dynamicDecisionHistory=Array.isArray(history)?history:[];saved.reconciliationError="";
        }catch(error){saved.reconciliationError="Não foi possível consultar a reconciliação. Recarregue antes de homologar.";}

      }
    }
    return saved;
  }
  async function listing(view) {
    state.view=view;const generation=++state.generation;
    const isQueue=view==="cases",isExams=view==="exams",values=state.filters[view]||{};
    const title=isQueue?(values.exam?`Questões da prova ${Workspace.displayExamName(values.exam)}`:"Fila de correções"):isExams?"Progresso por prova":"Resultados";
    const subtitle=isQueue?"Acompanhe, filtre e continue suas correções.":isExams?"Acompanhe a situação das questões de cada prova.":"Acompanhe o andamento das correções do piloto.";
    const box=Views.Page(title,subtitle),content=node("div",undefined,"tme-page-content");content.append(Views.Loading());box.append(content);show(box);
    const reload=()=>listing(view),change=(key,value)=>navigate(view,{...values,[key]:value,page:1});
    const query=new URLSearchParams({view:isQueue?"queue":view,size:"50",...values});
    try {
      const [data,summary]=await Promise.all([api(`/tme/cases?${query}`),isQueue?api("/tme/home-summary?period=all"):Promise.resolve(null)]);
      if(generation!==state.generation)return;
      content.replaceChildren();
      if(isQueue){const cta=Home.PrimaryCorrectionCTA(summary.priority_cases,id=>openCase(id).catch(showError),"success");cta.classList.add("tme-next");box.heading.append(cta);}
      if(isQueue||isExams){
        content.append(Views.Filters(values,data.questions,change,reload,isExams));
        if(values.exam)content.append(btn("Todas as provas",()=>navigate("exams"),"home-text-button"));
        content.append(data.items.length?(isQueue?Views.QueueRows(data.items,id=>openCase(id).catch(showError)):Views.Exams(data.items,navigate)):Views.Empty(isQueue?"Nenhuma correção encontrada.":"Nenhuma prova disponível."));
        content.append(Views.Pagination(data,page=>navigate(view,{...values,page})));
      }else content.append(Views.Results(data,navigate));
      if(isQueue && fullExam && !values.exam) await fullExam.list(content).catch(()=>content.prepend(note("Não foi possível carregar as provas recebidas. Atualize a fila.",true)));
    }catch(_){if(generation!==state.generation)return;content.replaceChildren(Views.ErrorState(isQueue?"Não foi possível carregar a fila.":isExams?"Não foi possível carregar o progresso das provas.":"Não foi possível carregar os resultados.",reload));}
  }
  const cases=()=>navigate("cases");
  const showError = () => show(note("Não foi possível carregar esta etapa. Tente novamente.", true), actions(btn("Correções", () => cases().catch(showError))));
  async function newCase(params={}) {
    ++state.generation;state.view="new";
    if(params.mode==="specialized") {
      return newSingleCase();
    }
    if(params.mode==="dynamic") {
      const page=Views.Page("Avaliação personalizada","Insira um problema, aprove a rubrica e corrija a resolução que você já possui.");
      page.heading.append(btn("Voltar às opções",()=>navigate("new"),"tme-button secondary"));
      const host=node("div");host.id="confia-preparation";host.style.display=params.problem_id?"":"none";page.append(host);if(params.problem_id)page.heading.append(btn("Trocar questão",()=>navigate("new",{mode:"dynamic"}),"tme-button secondary"));show(page);
      if(params.assessment_id && window.ConfIADynamicAssessment){
        preparation=window.ConfIADynamicAssessment.create({host,simplified:true,setBusy:value=>{state.busy=value;},onSelect:(id,step)=>writeRoute("new",{mode:"dynamic",assessment_id:id,step}),onOpenExam:id=>openExam(id).catch(showError),onUpload:id=>{preparation?.cancel();preparation=null;return fullExam.newCorrection({assessmentId:id});}});
        return preparation.load(params.assessment_id,params.step);
      }
      if(params.step!=="advanced"){
        page.classList.add("dynamic-preparation","teacher-preparation");
        page.heading.prepend(window.ConfiaTmeHome.icon("sparkles"));
        const sidebar=node("aside",undefined,"preparation-sidebar");
        sidebar.setAttribute("aria-label","Orientações da correção");
        const sideCard=(title,iconName)=>{
          const card=node("section",undefined,"preparation-info-card"),heading=node("h2",title);
          heading.prepend(window.ConfiaTmeHome.icon(iconName));card.append(heading);return card;
        };
        const guide=sideCard("Orientações","clipboard"),list=node("ol");
        for(const text of ["Selecione uma questão ou cadastre o enunciado.","Confira os critérios e aprove a rubrica.","Anexe a resposta ou use a solução já digital.","Confira e confirme o texto antes de corrigir."])list.append(node("li",text));
        guide.append(list);
        const observation=sideCard("Observações","unknown");
        observation.append(node("p","A avaliação personalizada corrige questões inéditas com uma rubrica revisada e aprovada pelo professor."),node("p","Ao anexar uma foto ou PDF, transcreva e confirme a solução. Neste percurso, a leitura manuscrita não é automática."));
        sidebar.append(guide,observation);page.append(sidebar);

        // CONFIA_MINHAS_QUESTOES
        const panel = node("section",undefined,"tme-panel");
        const select = node("select");
        select.setAttribute("aria-label","Minhas questões personalizadas");

        const placeholder = node("option","Selecione uma questão cadastrada");
        placeholder.value = "";
        select.append(placeholder);

        const open = btn("Abrir questão",()=>{
          if(select.value)
            navigate("new",{mode:"dynamic",problem_id:select.value});
        },"tme-button secondary");
        open.disabled = true;

        select.addEventListener("change",()=>{
          open.disabled = !select.value;
        });

        const status = node("p","Carregando questões...");
        const create=btn("Cadastrar nova questão",()=>{host.style.display="";panel.style.display="none";page.heading.append(btn("Minhas questões",()=>navigate("new",{mode:"dynamic"}),"tme-button secondary"));},"tme-button secondary");
        panel.append(node("h2","Minhas questões"),node("p","Selecione uma questão para corrigir sem refazer o cadastro."),select,open,status,create);
        host.before(panel);
        if(params.problem_id)panel.style.display="none";

        api("/dynamic/problems").then(problems=>{
          if(!Array.isArray(problems))throw Error("Resposta inválida");

          let count = 0;
          for(const item of problems){
            const last = item.statements?.at(-1);
            const id = item.problem?.problem_id;
            if(!last || !id)continue;

            const name = String(last.title || last.statement).slice(0,75);
            const state = item.current_configuration
              ? "Rubrica aprovada" : "Rubrica pendente";

            const option = node("option",name+" — "+state);
            option.value = id;
            select.append(option);
            count++;
          }

          if(params.problem_id)select.value = params.problem_id;
          open.disabled = !select.value;
          status.textContent = count
            ? count+" questão(ões) disponível(is)."
            : "Nenhuma questão cadastrada.";
        }).catch(()=>{
          status.textContent = "Não foi possível carregar as questões.";
        });

        preparation=window.ConfIADynamicDirect.create({host,setBusy:value=>{state.busy=value;},onOpenAttempt:id=>openCase(id).catch(showError),onSelect:id=>writeRoute("new",{mode:"dynamic",problem_id:id})});
        return preparation.load(params.problem_id);
      }
      preparation=window.ConfIADynamic.create({host,setBusy:value=>{state.busy=value;},
        onSelect:id=>writeRoute("new",{mode:"dynamic",problem_id:id}),onOpenAttempt:id=>openCase(id).catch(showError)});
      return preparation.load(params.problem_id);
    }
    const page=Views.Page("Nova correção","Escolha como começar. A preparação e a correção fazem parte do mesmo ConfIA.");
    const choices=node("div",undefined,"confia-creation-choices");
    for(const [mode,title,description] of [
      ["specialized","Avaliação estruturada","Selecione um problema preparado e insira a resolução do aluno."],
      ["dynamic","Avaliação personalizada","Insira um problema novo, aprove a rubrica e corrija diretamente."]]) {
      const choice=btn("",()=>navigate("new",{mode}),"tme-panel confia-creation-choice");
      choice.setAttribute("aria-label",title);
      const eyebrow = mode === "specialized" ? "QUESTÕES PREPARADAS" : "QUESTÕES PERSONALIZADAS";
      choice.append(node("span",eyebrow,"quiet-label"),node("h2",title),node("p",description),node("span","Continuar →","confia-choice-action"));choices.append(choice);
    }
    page.append(choices);show(page);
  }
  async function openExam(examId,attemptId=null,record=true){
    if(state.busy || !fullExam)return;
    preparation?.cancel(); preparation=null;
    ++state.generation;state.view="workspace";state.current=null;
    if(record)writeRoute("workspace",{exam_submission_id:examId,question_attempt_id:attemptId});
    window.scrollTo(0,0);return fullExam.open(examId,attemptId);
  }
  async function newSingleCase() {
    state.view = "new"; const generation=++state.generation;
    const box = Views.Page("Avaliação estruturada","Questões preparadas · catálogo e competições");
    box.classList.add("specialized-preparation","teacher-preparation");
    box.heading.prepend(window.ConfiaTmeHome.icon("document"));
    const skeleton=Views.Loading();box.append(skeleton);show(box);
    const select = node("select"); select.required = true;
    const placeholder = node("option", "Selecione uma questão"); placeholder.value = ""; select.appendChild(placeholder);
    try {
      const [catalog,presentations] = await Promise.all([
        api("/tme/problems"),
        api("/static/problem-presentations/registry.json").catch(()=>[])
      ]);
      if(generation!==state.generation)return;
      state.problems=catalog;
      state.presentations=Array.isArray(presentations)?presentations:[];
      const entries = catalog.map(problemPresentation)
        .sort((a,b) => a.group.localeCompare(b.group,"pt-BR",{numeric:true}) || a.number-b.number);
      const groups = new Map();
      for (const p of entries) {
        if (!groups.has(p.group)) {
          const group = node("optgroup"); group.label = p.group;
          groups.set(p.group,group); select.appendChild(group);
        }
        const option = node("option",p.label); option.value = p.id; groups.get(p.group).appendChild(option);
      }
    }
    catch (_) { if(generation===state.generation){box.replaceChildren(box.heading,Views.ErrorState("Não foi possível carregar as questões.",newCase));}return; }
    if(generation!==state.generation)return;
    box.replaceChildren(box.heading);
    select.setAttribute("aria-label","Problema preparado");
    const sidebar=node("aside",undefined,"preparation-sidebar");sidebar.setAttribute("aria-label","Orientações da correção");
    const sideCard=(title,iconName)=>{
      const card=node("section",undefined,"preparation-info-card"),heading=node("h2",title);
      heading.prepend(window.ConfiaTmeHome.icon(iconName));card.append(heading);return card;
    };
    const guide=sideCard("Orientações","clipboard"),list=node("ol");
    for(const text of ["Selecione a questão e o item da resposta.","Anexe a foto ou PDF, ou use a solução já digital.","Confira e confirme o texto da solução.","Inicie a correção."])list.append(node("li",text));
    guide.append(list);
    const info=sideCard("Informações da questão","chart"),metadata=node("div",undefined,"preparation-question-tags");
    info.append(field("Problema preparado",select),metadata);
    const observation=sideCard("Observações","unknown");
    observation.append(node("p","A avaliação estruturada corrige questões preparadas do catálogo, com enunciado e itens específicos."),node("p","Ao anexar uma foto ou PDF, transcreva e confirme a solução. Neste percurso, a leitura manuscrita não é automática."));
    sidebar.append(guide,info,observation);
    const empty=node("section",undefined,"preparation-empty");empty.append(node("h2","Escolha uma questão"),node("p","Use o campo Problema preparado para visualizar o enunciado e enviar a solução do aluno."));
    const statement=node("div",undefined,"tme-problem-preview"),intake=node("div",undefined,"preparation-intake");statement.hidden=true;box.append(sidebar,empty,statement,intake);
    select.addEventListener("change",async()=>{
      preparation?.cancel();intake.replaceChildren();statement.replaceChildren();statement.hidden=!select.value;empty.hidden=Boolean(select.value);metadata.replaceChildren();
      if(!select.value)return;
      const selected=state.problems?.find(p=>(p.problem_id||p.id)===select.value);
      if(!selected){
        statement.append(note("Enunciado indisponível. Selecione novamente a questão.",true));
        return;
      }
      const identity=problemPresentation(selected);
      metadata.append(node("span",identity.group),node("span",identity.label));
      if(Number.isFinite(selected.max_score))metadata.append(node("span",`${selected.max_score} pontos`));
      const rendered=Workspace.ProblemStatement(
        selected,{statementOpen:true},state.presentations
      );
      statement.append(rendered);
      rendered.updateStatementLayout();
      const tmeItemIds=Array.isArray(selected.statement_blocks)
        ?selected.statement_blocks.filter(block=>block.type==="text"&&block.item_id).map(block=>block.item_id)
        :[];
      preparation=window.ConfIATeacherDirect.create({host:intake,problemId:select.value,
        tmeItemIds,setBusy:value=>{state.busy=value;},onOpen:id=>openCase(id).catch(showError)});
    });
    const advanced=node('details');advanced.append(node('summary','Outras entradas existentes'));
    advanced.append(btn('Foto / scan ou escrita digital',()=>newLegacyCase(),'secondary'));
    advanced.append(btn('Receber documentos de uma avaliação preparada',()=>fullExam.newCorrection(),'secondary'));box.append(advanced);
    show(box);
  }

  async function newLegacyCase() {
    state.view = "new"; const generation=++state.generation;
    const box = Views.Page("Nova correção","Localize uma prova e escolha a forma de entrada da solução."); const form = node("form",undefined,"tme-new-form");
    const skeleton=Views.Loading();box.append(skeleton);show(box);
    const select = node("select"); select.required = true;
    const placeholder = node("option", "Selecione uma questão"); placeholder.value = ""; select.appendChild(placeholder);
    try {
      const entries = (await api("/tme/problems")).map(problemPresentation)
        .sort((a,b) => a.group.localeCompare(b.group,"pt-BR",{numeric:true}) || a.number-b.number);
      const groups = new Map();
      for (const p of entries) {
        if (!groups.has(p.group)) {
          const group = node("optgroup"); group.label = p.group;
          groups.set(p.group,group); select.appendChild(group);
        }
        const option = node("option",p.label); option.value = p.id; groups.get(p.group).appendChild(option);
      }
    }
    catch (_) { if(generation===state.generation){box.replaceChildren(box.heading,Views.ErrorState("Não foi possível carregar as questões.",newCase));}return; }
    if(generation!==state.generation)return;
    box.replaceChildren(box.heading);
    const code = node("input"); code.required = true; code.maxLength = 80; code.pattern = "[A-Za-z0-9._:/-]+"; code.autocomplete = "off"; code.placeholder = "Ex.: PROVA-2026-0001";
    form.append(field("Código da prova", code), field("Questão", select), node("p", "Use um código pseudônimo; não informe o nome do participante.", "muted"));
    form.appendChild(node("h2", "Forma de entrada"));
    const choices = node("div", undefined, "choice-row"); let mode = null;
    for (const [name, value] of [["Foto / scan", "IMAGE_SCAN"], ["Escrever no tablet", "DIGITAL_INK"]]) {
      const choice = btn(name, () => { mode = value; for (const item of choices.children) { item.classList.toggle("selected", item === choice);item.setAttribute("aria-pressed",String(item===choice)); } }, "choice"); choice.setAttribute("aria-pressed","false");choice.prepend(Home.icon(value==="IMAGE_SCAN"?"camera":"tablet"));choices.appendChild(choice);
    }
    const continueButton=btn("Continuar", async () => {
      if (state.busy || !form.reportValidity()) return;
      if (!mode) { error.textContent = "Escolha uma forma de entrada."; return; }
      state.busy=true;continueButton.disabled=true;
      try { const c = await post("/tme/cases", { problem_id: select.value, external_candidate_ref: code.value.trim(), source_mode: mode }); state.busy=false;await openCase(c.case_id); }
      catch (e) { error.textContent = e.message; }
      finally {state.busy=false;continueButton.disabled=false;}
    }); const error = node("p", "", "field-error");error.setAttribute("role","alert");form.append(choices,actions(continueButton),error);form.addEventListener("submit",event=>{event.preventDefault();continueButton.click();});box.appendChild(form); show(box);
  }
  function steps(active) {
    const list = node("ol", undefined, "steps"); list.setAttribute("aria-label", "Progresso da correção");
    ["Entrada", "Transcrição", "Análise", "Decisão"].forEach((label, i) => {
      const item = node("li", label, i === active ? "active" : ""); item.dataset.state=i<active?"complete":i===active?"current":"upcoming"; if (i === active) item.setAttribute("aria-current", "step"); list.appendChild(item);
    }); return list;
  }
  function context(c, active) {
    return Workspace.CorrectionHeader({ c, cases: c.exam_submission_id ? local(c).fullExam.question_attempts : state.cases, status: item => c.exam_submission_id || item.case_id === c.case_id || local(item).loaded || item.status === "DECIDED" ? caseStatus(item) : "Disponível",
      open: id => { if (!state.busy) (c.exam_submission_id ? openExam(c.exam_submission_id,id) : openCase(id)).catch(showError); }, back: () => c.exam_submission_id ? openExam(c.exam_submission_id) : navigate(returnTo.view,returnTo.params), steps, active, busy: state.busy });
  }
  async function loadWorkspaceContext() {
    if (!state.problemRequest) state.problemRequest = api("/tme/problems").catch(() => { state.problemRequest = null; return []; });
    if (!state.presentationRequest) state.presentationRequest = api("/static/problem-presentations/registry.json").catch(() => { state.presentationRequest = null; return []; });
    const [problems, presentations] = await Promise.all([state.problemRequest, state.presentationRequest, state.casesLoaded ? Promise.resolve() : refreshCases().catch(() => {})]);
    state.problems = problems;
    if(state.current?.dynamic_context) {
      const doc=await api(`/dynamic/problems/${state.current.problem_id}`),version=doc.statements.find(s=>s.version_number===state.current.dynamic_context.statement_version);
      local(state.current).approvedRubric=doc.rubrics?.find(r=>r.rubric_id===state.current.dynamic_context.rubric_id);
      if(version)state.current.display_title=version.title;
      if(version)state.problems=[...problems,{problem_id:state.current.problem_id,title:version.title,statement:version.statement,max_score:Number(version.max_score)}];
    }
    state.presentations = Array.isArray(presentations) ? presentations : [];
  }
  async function openCase(caseId, record=true) {
    if (state.busy) return;
    preparation?.cancel(); preparation=null;
    if(record){if(state.view!=="workspace")returnTo={view:state.view==="new"?"cases":state.view,params:{...(state.filters[state.view]||{})}};route(caseId);}
    state.view = "workspace"; const generation = ++state.generation;
    show(loading("Carregando solução…")); window.scrollTo(0,0);
    const c = await api(`/tme/cases/${caseId}`);
    if (generation !== state.generation) return;
    if(c.exam_submission_id && fullExam)return openExam(c.exam_submission_id,c.case_id,record);
    if (state.current?.case_id !== caseId) { for (const photo of state.photos) URL.revokeObjectURL(photo.url); state.photos = []; }
    state.current = c; state.message = ""; state.adjusting = false; state.feedback = local(c).feedback;
    await loadWorkspaceContext();
    if (generation !== state.generation) return;
    if (!c.submission_id) return c.source_mode === "IMAGE_SCAN" ? renderScan() : renderInk();
    try { await loadCaseData(c); if (generation === state.generation) await renderCorrection(); }
    catch (_) { if (generation === state.generation) show(context(c,0),note("Não foi possível carregar a solução. Seus dados permanecem preservados."),actions(btn("Tentar novamente",()=>openCase(caseId).catch(showError)))); }
  }
  async function completeDynamic(c,run) {
    if(state.busy||savedFinalized(c))return;
    const saved=local(c);state.busy=true;
    try {await window.ConfIADynamicCorrection.complete({caseId:c.case_id,run,api,post});saved.loaded=false;state.message='Correção atualizada. Confira as sugestões e eventuais pendências antes de confirmar.';}
    catch(e){saved.loaded=false;state.message='Correção ainda pendente. '+e.message;}
    finally{state.busy=false;}
    if(state.current===c)await renderCorrection();
  }
  function savedFinalized(c){return Boolean(local(c).examReview?.exam_finalized);}
  async function reviewDynamic(c,run) {
    if(state.busy || run.stale || !c.dynamic_context)return;
    const saved=local(c);state.busy=true;saved.reviewError="";saved.reviewPending=true;
    await renderCorrection();
    try {
      const result=await post(`/dynamic/attempts/${c.case_id}/audits/${run.audit_run_id}/independent-reviews`,{execution_key:window.crypto.randomUUID()});
      saved.independentReviews ||= {};saved.independentReviews[run.audit_run_id]=[result,...(saved.independentReviews[run.audit_run_id]||[])];
      saved.reconciliation=null;saved.decision=null;saved.loaded=false;
    } catch(error){saved.reviewError=error.message || "Revisão independente indisponível.";}
    finally{state.busy=false;saved.reviewPending=false;}
    if(state.current?.case_id===c.case_id && state.view==="workspace")await renderCorrection();
  }
  async function reconcileDynamic(c,run,profile) {
    if(state.busy || run.stale)return;
    const saved=local(c),review=saved.independentReviews?.[run.audit_run_id]?.[0]?.review;
    if(!review)return;
    state.busy=true;saved.reconciliationPending=true;saved.reconciliationError="";await renderCorrection();
    try {
      if(!saved.dynamicPolicy)saved.dynamicPolicy=await post(`/dynamic/attempts/${c.case_id}/policy`,{policy_profile:profile});
      const view=await post(`/dynamic/attempts/${c.case_id}/audits/${run.audit_run_id}/reconciliations`,{independent_review_id:review.review_id});
      saved.reconciliation=view.reconciliation;saved.loaded=false;saved.draft={};
    }catch(error){saved.reconciliationError=error.message||"Reconciliação indisponível.";}
    finally{state.busy=false;saved.reconciliationPending=false;}
    if(state.current?.case_id===c.case_id && state.view==="workspace")await renderCorrection();
  }
  function renderInk() {
    const c = state.current, box = card("Escrever no tablet");
    box.classList.add("tme-entry-panel");
    box.append(node("p", `${c.external_candidate_ref} · ${c.problem_id}`, "muted"));
    const frame = node("iframe", undefined, "frame"); frame.title = "Caderno de escrita digital ConfIA";
    frame.src = `/tme/cases/${c.case_id}/capture?embedded=1&tme_case_id=${encodeURIComponent(c.case_id)}&problem_id=${encodeURIComponent(c.problem_id)}&submission_target=${encodeURIComponent(`/tme/cases/${c.case_id}/digital-submission`)}`;
    frame.addEventListener("load", () => { state.captureWindow = frame.contentWindow; });
    box.append(frame, actions(btn("Atualizar correção", () => openCase(c.case_id), "secondary"))); show(context(c, 0), box);
  }
  function imageInput(capture, onFile) {
    const input = node("input"); input.type = "file"; input.accept = "image/*"; if (capture) input.setAttribute("capture", "environment");
    input.className = "sr-only"; input.addEventListener("change", () => { if (input.files?.[0]) onFile(input.files[0]); input.value = ""; });
    return input;
  }
  function acceptFile(file, index = null) {
    let photo;
    try { Scan.validate(file); photo = Scan.photo(file, URL.createObjectURL(file), new Date().toISOString());
      if (index === null) Scan.add(state.photos, photo);
      else URL.revokeObjectURL(Scan.replace(state.photos, index, photo).url);
    } catch (e) {
      if (photo) URL.revokeObjectURL(photo.url);
      state.message = e.message; return renderScan();
    }
    state.message = "Confira a página e selecione Usar esta página."; renderScan();
  }
  function renderScan() {
    const c = state.current, box = card("Fotografar solução"); box.classList.add("tme-entry-panel");box.append(node("p", `${c.external_candidate_ref} · ${c.problem_id}`),
      node("p", "Fotografe a folha inteira, evite sombras, mantenha a câmera paralela ao papel e confira se a escrita está legível.", "muted"));
    box.appendChild(scanStatus("WAITING"));
    if (state.adjusting) box.appendChild(note("Ao continuar, será criada uma nova correção com as páginas ajustadas. Esta versão e seus originais ficam preservados."));
    const camera = imageInput(true, f => acceptFile(f)); const existing = imageInput(false, f => acceptFile(f));
    const cameraButton = btn("Fotografar página", () => camera.click());
    const existingButton = btn("Selecionar imagem", () => existing.click(), "secondary");
    cameraButton.disabled = existingButton.disabled = state.photos.length >= maxPages;
    box.append(camera, existing, actions(cameraButton, existingButton));
    if (state.photos.length) {
      const grid = node("div", undefined, "scan-grid");
      state.photos.forEach((photo, i) => {
        const item = node("div", undefined, "photo"); item.append(node("h2", `Página ${i + 1}`));
        const img = node("img"); img.src = photo.url; img.alt = `Prévia da página ${i + 1}`; img.style.transform = `rotate(${photo.rotation}deg)`; item.appendChild(img);
        const replace = imageInput(true, f => acceptFile(f, i)); item.appendChild(replace);
        item.append(actions(btn("Repetir foto", () => replace.click(), "secondary"),
          btn("Girar 90°", () => { Scan.rotate(photo); renderScan(); }, "secondary"),
          btn("Usar esta página", () => { Scan.confirm(photo); renderScan(); }),
          btn("Remover", () => { URL.revokeObjectURL(Scan.remove(state.photos, i).url); renderScan(); }, "danger"),
          btn("Mover para cima", () => movePhoto(i, -1), "secondary"), btn("Mover para baixo", () => movePhoto(i, 1), "secondary")));
        item.appendChild(node("p", photo.confirmed ? "Página confirmada" : "Aguardando conferência", "muted")); grid.appendChild(item);
      }); box.appendChild(grid);
    }
    if (state.photos.length < maxPages) box.appendChild(actions(btn("Adicionar página", () => camera.click(), "secondary")));
    const continueButton = btn("Continuar", uploadScan); continueButton.disabled = !Scan.ready(state.photos);
    box.append(actions(continueButton));
    if (state.adjusting) box.appendChild(actions(btn("Voltar à versão preservada", () => openCase(c.case_id), "secondary")));
    if (state.message) box.appendChild(note(state.message, /erro|não|inválid|indisponível/i.test(state.message)));
    if (state.busy) for (const control of box.querySelectorAll("button,input")) control.disabled = true;
    show(context(c, 0), box);
  }
  function movePhoto(index, direction) { Scan.move(state.photos, index, direction); renderScan(); }
  async function fileBase64(file) {
    return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(",")[1]); reader.onerror = () => reject(new Error("Não foi possível ler a foto.")); reader.readAsDataURL(file); });
  }
  const derive = photo => Scan.derive(photo, (...args) => createImageBitmap(...args), () => document.createElement("canvas"));
  async function uploadScan() {
    let c = state.current;
    if (state.busy || !Scan.ready(state.photos)) return;
    state.busy = true;
    state.message = "Preservando originais e preparando reconhecimento…"; renderScan();
    try {
      const pages = await Promise.all(state.photos.map(async p => ({ original_base64: await fileBase64(p.file),
        original_mime: p.file.type, captured_at: p.capturedAt, rotation_degrees: p.rotation, ...await derive(p) })));
      if (state.adjusting) {
        c = await post("/tme/cases", { problem_id: c.problem_id,
          external_candidate_ref: c.external_candidate_ref, source_mode: "IMAGE_SCAN" });
        state.current = c; state.adjusting = false; route(c.case_id);
      }
      await post(`/tme/cases/${c.case_id}/scan`, { pages });
      state.current = await api(`/tme/cases/${c.case_id}`);
      state.message = "Páginas preservadas."; state.busy = false;
      await recognize();
    } catch (e) {
      state.busy = false; state.message = e.message;
      // A lost upload response may still have bound the immutable source.
      state.current = await api(`/tme/cases/${c.case_id}`).catch(() => c);
      if (state.current.submission_id && !state.adjusting) await renderCorrection(); else renderScan();
    }
  }
  function scanStatus(value) {
    const labels = { WAITING: "Aguardando reconhecimento", RECOGNIZING: "Reconhecendo", RECOGNIZED: "Reconhecida", FAILED: "Falha de reconhecimento" };
    const status = node("p", labels[value] || labels.WAITING, "status status-pill");
    status.dataset.kind = value === "FAILED" ? "error" : value === "RECOGNIZED" ? "success" : "pending";
    status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite"); return status;
  }
  async function adjustPages() {
    if (state.busy) return;
    const c = state.current, restored = [];
    try {
      const manifest = await api(`/tme/cases/${c.case_id}/scan-manifest`);
      for (const page of [...manifest.pages].sort((a, b) => a.index - b.index)) {
        const response = await fetch(`/tme/cases/${c.case_id}/originals/${page.index}`, { cache: "no-store", credentials: "same-origin" });
        if (!response.ok) throw new Error("Não foi possível recuperar as páginas preservadas. Tente novamente.");
        const file = new File([await response.blob()], `pagina-${page.index + 1}`, { type: page.original_mime });
        const photo = Scan.photo(file, URL.createObjectURL(file), page.captured_at);
        photo.rotation = page.rotation_degrees; restored.push(photo);
      }
      for (const photo of state.photos) URL.revokeObjectURL(photo.url);
      state.photos = restored; state.adjusting = true;
      state.message = "Ajuste as páginas e confirme cada uma antes de continuar."; renderScan();
    } catch (e) {
      for (const photo of restored) URL.revokeObjectURL(photo.url);
      state.message = e.message; await renderCorrection();
    }
  }
  async function recognize() {
    if (state.busy) return;
    const c = state.current;
    state.busy = true; local(c).processing = "recognition"; state.message = "";
    state.feedback = { state: "RECOGNIZING", message: "Reconhecendo as páginas preservadas…" };
    try {
      await renderCorrection();
      const run = await post(`/tme/cases/${c.case_id}/recognize`, {});
      if (state.current?.case_id !== c.case_id) return;
      state.feedback = await api(`/tme/cases/${c.case_id}/recognition-status`);
      state.message = run.status === "FAILED" ? "" : "Transcrição automática disponível.";
    } catch (error) {
      if (state.current?.case_id !== c.case_id) return;
      state.feedback = { state: "FAILED", error_code: error.code,
        message: error.code ? error.message : "Não foi possível reconhecer esta solução agora. As páginas foram preservadas." };
    } finally { state.busy = false; local(c).processing = null; local(c).loaded = false; }
    if (state.current?.case_id === c.case_id && state.view === "workspace") await renderCorrection();
  }
  function manuscriptPage(c, index) {
    const saved = local(c); saved.originalPages ||= new Map();
    if (saved.originalPages.has(index)) return saved.originalPages.get(index);
    const page = node("div", undefined, "page-review"); page.appendChild(node("h3", `Página ${index + 1}`));
    if(c.source_mode==="TEXT") {if(saved.originalText?.original){const url=`/tme/cases/${c.case_id}/original-document`;const link=node("a","Abrir original anexado");link.href=url;link.target="_blank";link.rel="noopener";page.append(link);const view=node(saved.originalText.original.media_type==="application/pdf"?"iframe":"img");view.src=url;view.title="Solução original preservada";view.alt="Solução original preservada";view.style.width="100%";view.style.maxHeight="32rem";if(view.tagName==="IFRAME")view.style.height="32rem";page.append(view);}const source=node("pre",saved.originalText?.text || "Fonte indisponível.","document");source.style.whiteSpace="pre-wrap";page.appendChild(source);saved.originalPages.set(index,page);return page;}
    const examPage=saved.examPages?.[index];
    const examAsset=examPage && saved.fullExam.submission.original_documents.find(a=>a.asset_id===examPage.original_asset_id);
    if(examPage)page.children[0].textContent=`Página ${examPage.page_number} da prova`;
    const originalUrl = examPage ? `/tme/exam-submissions/${c.exam_submission_id}/assets/${examPage.original_asset_id}` : c.source_mode === "IMAGE_SCAN" ? `/tme/cases/${c.case_id}/originals/${index}` : `/tme/cases/${c.case_id}/pages/${index}`;
    const img = node("img"); img.src = examPage && examAsset?.media_type==="application/pdf" ? `/tme/exam-submissions/${c.exam_submission_id}/assets/${examPage.preview_asset_id}` : originalUrl; img.alt = `Manuscrito original da página ${index + 1}`;
    if(examPage)img.alt=`Página ${examPage.page_number} da prova`;
    const imageState = note("Carregando solução…"); page.appendChild(imageState);
    img.onload = () => { imageState.hidden = true; saved.updateOriginal?.(); };
    img.draggable = false;
    img.onerror = () => {
      img.onerror = () => { imageState.hidden = false; imageState.textContent = "Não foi possível carregar a solução."; };
      if (c.source_mode === "IMAGE_SCAN" && !examPage) {
        img.src = `/tme/cases/${c.case_id}/pages/${index}`; img.alt = `Prévia normalizada da página ${index + 1}`;
        page.appendChild(node("p", "Este navegador exibe a prévia normalizada. O original continua preservado.", "muted"));
      }
    };
    const surface=node("div",undefined,"manuscript-surface"); surface.appendChild(img); page.appendChild(surface);
    if (c.source_mode === "IMAGE_SCAN") {
      const link = node("a", "Abrir original preservado"); link.href = originalUrl + (examPage && examAsset?.media_type==="application/pdf" ? `#page=${examPage.original_page_number}` : ""); link.target = "_blank"; link.rel = "noopener";
      page.appendChild(link);
    }
    saved.originalPages.set(index, page); return page;
  }
  function loading(message) {
    const box = node("div", undefined, "processing-state"); box.appendChild(note(message));
    const skeleton = node("div", undefined, "skeleton-lines"); skeleton.setAttribute("aria-hidden", "true");
    for (let i = 0; i < 3; i++) skeleton.appendChild(node("span")); box.appendChild(skeleton); return box;
  }
  async function renderCorrection() {
    const c = state.current, saved = await loadCaseData(c);
    if (state.current !== c || state.view !== "workspace") return;
    saved.dashboard = !c.exam_submission_id; root.dataset.layout = saved.dashboard ? "dashboard" : "exam";
    state.history = saved.history; root.dataset.decisionState=saved.decision?"finalized":"active";
    const latest = saved.history?.revisions.at(-1), run = runFor(c);
    const documentsCollapsed=Boolean(saved.decision || run?.status==="COMPLETED" && !run.stale);
    let revealSolution=()=>{};
    // Only explicit per-segment item metadata from the accepted current
    // revision can authorize item-scoped teacher decisions.
    const activeSegments=(latest?.segments||[]).filter(s=>s.text||s.latex||(s.tme_diagrams||[]).length);
    const scopedItemId=run?.status==="COMPLETED" && !run.stale &&
      run.result?.schema_version==="tme-audit-result.v1" &&
      run.result.accepted_transcription_revision_id===
        `${saved.history?.transcription?.transcription_id}:${latest?.revision_number}` &&
      activeSegments.length && activeSegments.every(s=>
        s.tme_item_id && s.tme_item_id===activeSegments[0].tme_item_id)
      ?activeSegments[0].tme_item_id:null;
    const layout = node("div", undefined, "correction-workspace"), solution = card(), right = node("aside", undefined, "analysis-column");
    solution.classList.add("solution-panel"); solution.id = "solution-pane"; right.id = "analysis-pane"; right.setAttribute("aria-label", "Análise ConfIA");
    const solutionHeading = node("header", undefined, "pane-header"); solutionHeading.appendChild(node("h2", "Solução do participante"));
    const expandSolution = btn("⤢", () => { revealSolution();saved.solutionExpanded=!saved.solutionExpanded;updateExpanded(); }, "secondary expand-solution");
    const updateExpanded=()=>{layout.dataset.solutionExpanded=String(Boolean(saved.solutionExpanded));const label=saved.solutionExpanded?"Restaurar análise":"Expandir solução";expandSolution.setAttribute("aria-label",label);expandSolution.title=label;expandSolution.replaceChildren(window.ConfiaTmeHome.icon(saved.solutionExpanded?"collapse":"expand"));expandSolution.setAttribute("aria-expanded",String(Boolean(saved.solutionExpanded)));};
    expandSolution.setAttribute("aria-controls","solution-pane analysis-pane");updateExpanded();solutionHeading.appendChild(expandSolution);
    const tabs = node("div", undefined, "solution-tabs"), views = node("div", undefined, "solution-views"); views.id = "solution-views"; views.setAttribute("role", "tabpanel"); views.tabIndex = 0;
    tabs.setAttribute("aria-label", "Visualização da solução"); tabs.setAttribute("role", "tablist");
    const original = node("section", undefined, "original-document"), transcript = node("section", undefined, "transcript-document");
    original.setAttribute("aria-label", "Original"); transcript.setAttribute("aria-label", "Transcrição");
    if(c.data_origin === "synthetic_demo") transcript.appendChild(note("Texto sintético importado. A aceitação registra fidelidade ao texto fornecido, sem avaliação humana."));
    else if (!c.exam_submission_id && /^TME2026P[1-5]$/.test(c.problem_id)) transcript.appendChild(note("Identifique cada item em uma linha própria: [a], [b], [c] ou [d], conforme a questão. Confira e aceite a transcrição antes da análise."));
    const pages = [...new Set([...(saved.detail?.submission?.page_images || []).map(p => p.page_index), ...(latest?.segments || []).map(s => s.page_index)])].sort((a,b) => a-b);
    const pageNodes = pages.map(index => manuscriptPage(c, index)); original.append(...pageNodes);
    if(c.source_mode!=="TEXT")Workspace.attachPan(original,saved);
    if(c.data_origin === "synthetic_demo") original.prepend(note("CASO SINTÉTICO — fonte textual importada. Consulte a transcrição aceita."));
    if (!pages.length) original.appendChild(note("Nenhuma página original disponível."));
    saved.page = Math.min(saved.page, Math.max(0, pages.length - 1));
    const pagination = node("span", "", "page-position");
    const updatePages = () => {
      pageNodes.forEach((page, i) => { page.hidden = i !== saved.page; const img = page.querySelectorAll("img")[0]; if(img)Workspace.layoutOriginal(page,img,original,saved); });
      fit.value=Workspace.originalFitMode(saved);
      pagination.textContent = `${Math.round(saved.zoom * 100)}% · Página ${pages.length ? saved.page + 1 : 0}/${pages.length}${c.exam_submission_id && saved.examPages?.[saved.page] ? ` · folha ${saved.examPages[saved.page].page_number} da prova` : ""}`;
    };
    saved.updateOriginal = updatePages;
    const resetFit = mode => { saved.fitMode=mode; saved.zoom=1; delete saved.customWidth; original.scrollTop=0; original.scrollLeft=0; updatePages(); };
    const manualZoom = delta => {
      if(Workspace.originalFitMode(saved)!=="custom") saved.customWidth=parseFloat(pageNodes[saved.page]?.querySelectorAll("img")[0]?.style.width)||0;
      saved.fitMode="custom";saved.zoom=Math.max(.5,Math.min(3,saved.zoom+delta));updatePages();
    };
    const toolbar = actions(btn("Zoom −", () => manualZoom(-.25), "secondary"), pagination,
      btn("Zoom +", () => manualZoom(.25), "secondary"),
      btn("Anterior", () => { saved.page = Math.max(0, saved.page - 1); updatePages(); }, "secondary"),
      btn("Próxima", () => { saved.page = Math.min(Math.max(0, pages.length - 1), saved.page + 1); updatePages(); }, "secondary"),
      btn("Rotacionar", () => { saved.rotation = (saved.rotation + 90) % 360; if(Workspace.isDesktop()) resetFit("page"); else updatePages(); }, "secondary"));
    for (const [control,label,symbol] of [[toolbar.children[0],"Zoom −","minus"],[toolbar.children[2],"Zoom +","plus"],[toolbar.children[3],"Anterior","previous"],[toolbar.children[4],"Próxima","chevron"],[toolbar.children[5],"Rotacionar","rotate"]]) { control.replaceChildren(window.ConfiaTmeHome.icon(symbol));control.setAttribute("aria-label",label);control.title=label; }
    const fit = node("select",undefined,"viewer-fit");fit.setAttribute("aria-label","Ajuste da solução");
    for(const [value,label] of [["page","Ajustar à página"],["width","Ajustar à largura"],["custom","Zoom manual"]]) {const option=node("option",label);option.value=value;option.disabled=value==="custom";fit.appendChild(option);}
    fit.value=Workspace.originalFitMode(saved);
    fit.addEventListener("change",()=>{if(fit.value!=="custom") resetFit(fit.value);});
    toolbar.appendChild(fit);
    if(c.source_mode==="TEXT")toolbar.hidden=true;
    toolbar.classList.add("viewer-commands"); toolbar.setAttribute("aria-label", "Comandos do original"); updatePages();
    const editor = node("div", undefined, "transcription-editor"); editor.hidden = !saved.editing;
    const documentView = node("div"); documentView.hidden = Boolean(saved.editing);
    if (latest || c.exam_submission_id && pages.length) {
      for (const index of pages) {
        const segments = (latest?.segments||[]).filter(s => s.page_index === index).sort((a,b) => a.order-b.order);
        const text = segments.map(s => s.text || s.latex || "").join("\n\n");
        const doc = node("div", undefined, "document"); doc.setAttribute("role", "document"); doc.setAttribute("aria-label", `Transcrição da página ${index + 1}`);
        for (const segment of segments) { const block = node("div"); window.ConfiaRecognitionView.renderMathText(block, segment.text || segment.latex || "", !segment.text && Boolean(segment.latex) || segment.kind === "math"); doc.appendChild(block); } documentView.appendChild(doc);
        const area = node("textarea"); area.value = saved.editors[index] ?? text; area.maxLength=20000;area.addEventListener("input", () => { saved.editors[index] = area.value; if(c.exam_submission_id)saved.readingDirty=true; });
        editor.appendChild(field(`Editar página ${index + 1}`, area));
        if(saved.examReview?.reading_review?.required){
          area.setAttribute('aria-label',`Trecho da questão nesta página ${index+1}`);
          const unclear=node('input');unclear.type='checkbox';unclear.dataset.unreadablePage=String(index);unclear.checked=segments.some(s=>s.kind==='unknown');
          unclear.addEventListener('change',()=>{saved.readingDirty=true;});
          editor.append(field(`Página ${index+1}: há trecho ilegível ou ambíguo`,unclear));
        }
      }
      editor.append(note(c.exam_submission_id ? "Rascunho não salvo: fica nesta sessão ao trocar de questão. Salvar cria uma nova versão e preserva a leitura anterior." : "Cada salvamento cria uma revisão. Preserve a matemática escrita pelo participante."), actions(btn("Salvar nova revisão", () => saveRevision(c, editor)), btn("Cancelar edição", () => { saved.editing = false; if(c.exam_submission_id){saved.loaded=false;saved.editors={};saved.readingDirty=false;delete saved.editingBase;return renderCorrection();} editor.hidden = true; documentView.hidden = false; }, "secondary")));
      if(!latest)documentView.append(note("Nenhuma transcrição registrada. Digite a leitura, importe a captura disponível ou use o reconhecimento existente."));
    } else documentView.appendChild(note(saved.processing === "recognition" ? "Reconhecendo solução…" : saved.feedback?.state === "FAILED" ? "Falha de reconhecimento. Isso não indica erro na solução do participante." : "Reconhecimento não concluído. A transcrição aparecerá após o reconhecimento automático."));
    if(saved.examReview?.reading_review?.required)editor.prepend(note('Mantenha somente o desenvolvimento desta questão em cada página. Exclua da transcrição as respostas de outras questões; os originais permanecem intactos. Marque o que não conseguir ler.'));
    transcript.append(documentView, editor);
    let transcriptionStatus, metadata;
    const setTab = value => {
      saved.tab = value; solution.dataset.tab=value; layout.dataset.solutionTab=value; original.dataset.layout=value==="original"?"full-page":"bounded"; original.hidden = value === "transcript"; transcript.hidden = value === "original"; toolbar.hidden = c.source_mode==="TEXT" || value === "transcript";
      if(transcriptionStatus) transcriptionStatus.hidden=value!=="transcript" || Boolean(latest);
      if(metadata) metadata.hidden=c.exam_submission_id ? value==="original" : value!=="transcript";
      views.classList.toggle("compare", value === "compare"); views.setAttribute("aria-labelledby", `tab-${value}`);
      for (const button of tabs.children) { button.setAttribute("aria-selected", String(button.dataset.tab === value)); button.tabIndex = button.dataset.tab === value ? 0 : -1; }
      updatePages();
    };
    for (const [value, label] of [["original", "Original"], ["transcript", "Transcrição"], ["compare", "Comparar"]]) {
      const button = btn(label, () => { revealSolution();setTab(value); }, "secondary"); button.id = `tab-${value}`; button.dataset.tab = value; button.setAttribute("role", "tab"); button.setAttribute("aria-controls", "solution-views");
      button.addEventListener("keydown", event => {
        const list = Array.from(tabs.children), i = list.indexOf(button);
        const next = { ArrowRight: (i + 1) % 3, ArrowLeft: (i + 2) % 3, Home: 0, End: 2 }[event.key];
        if (next !== undefined) { event.preventDefault(); revealSolution();setTab(list[next].dataset.tab); list[next].focus(); }
      }); tabs.appendChild(button);
    }
    views.append(original, transcript); setTab(saved.tab);
    const secondary = actions(); secondary.classList.add("transcript-commands");
    if (latest || c.exam_submission_id && pages.length) {
      secondary.append(btn(c.exam_submission_id ? latest ? "Corrigir leitura" : "Digitar transcrição" : "Editar", () => { saved.editing = true; if(c.exam_submission_id && primary)primary.disabled=true; if(saved.examReview?.reading_review?.required)for(const control of actionbar.querySelectorAll('input,button'))control.disabled=true; saved.editingBase ??= latest?.revision_number || 0; editor.hidden = false; documentView.hidden = true; setTab("transcript"); }, "secondary"));
      if(c.source_mode!=="TEXT" && c.data_origin !== "synthetic_demo" && !c.exam_submission_id) secondary.append(btn("Reprocessar", recognize, "secondary"));
    }
    if(c.exam_submission_id && saved.examReview.capture_candidate_available)secondary.append(btn("Importar leitura da captura",()=>importCapture(c),"secondary"));
    for (const button of secondary.children) button.disabled = state.busy || Boolean(saved.examReview?.exam_finalized);
    transcript.prepend(secondary);
    const provenance = node("details", undefined, "transcription-metadata"); provenance.appendChild(node("summary", "Originais e histórico"));
    if(c.source_mode==="IMAGE_SCAN" && !c.exam_submission_id) for(const index of pages) {const link=node("a",`Abrir original preservado · página ${index+1}`,"desktop-original-link");link.href=`/tme/cases/${c.case_id}/originals/${index}`;link.target="_blank";link.rel="noopener";provenance.appendChild(link);}
    if(c.exam_submission_id){
      provenance.append(node("p",saved.fullExam.submission.source==="PDF"?"O visualizador representa as páginas do PDF. Abra o documento original preservado nos links abaixo.":"O visualizador exibe as imagens originais preservadas.","muted"));
      for(const page of saved.examPages){const link=node("a",`Abrir original preservado · página ${page.page_number}`,"desktop-original-link");link.href=`/tme/exam-submissions/${c.exam_submission_id}/assets/${page.original_asset_id}#page=${page.original_page_number}`;link.target="_blank";link.rel="noopener";provenance.append(link);}
    }
    const meta = saved.history?.transcription;
    if (meta && !c.exam_submission_id) provenance.appendChild(node("p", `${meta.provider || meta.recognizer || "Provider não registrado"} · ${meta.recognizer_version || "Versão não registrada"} · ${meta.created_at ? new Date(meta.created_at).toLocaleString("pt-BR") : "Horário não registrado"}`));
    if (c.source_mode === "IMAGE_SCAN" && !c.exam_submission_id) { const adjust = btn("Voltar e ajustar páginas", adjustPages, "secondary"); adjust.disabled = state.busy; provenance.appendChild(adjust); }
    if(c.exam_submission_id)for(const version of saved.examReview.versions){
      const entry=node("details"),label=node("summary",`Versão ${version.version_number} · ${readingOrigin(version.origin)}${version.current?" · corrente":" · preservada"}`);
      entry.append(label,node("p",new Date(version.created_at).toLocaleString("pt-BR"),"muted"));
      const content=node("div",undefined,"document");window.ConfiaRecognitionView.renderMathText(content,version.text);entry.append(content);provenance.append(entry);
    }
    const technical = node("details", undefined, "technical-details"); technical.append(node("summary", "Detalhes técnicos da transcrição"), node("pre", JSON.stringify({ transcription: saved.history, recognition: saved.feedback }, window.ConfIAReport.publicTechnicalValue, 2))); provenance.appendChild(technical);
    transcriptionStatus = node("p", saved.processing === "recognition" ? "Reconhecendo solução…" : latest ? "Transcrição disponível" : saved.feedback?.state === "FAILED" ? "Falha de reconhecimento" : "Reconhecimento não concluído", "transcription-status"); transcriptionStatus.setAttribute("role","status");
    const provider = meta?.provider || meta?.recognizer || meta?.source;
    metadata = node("p", undefined,"transcription-caption");
    const compactCaption=node("span",c.exam_submission_id ? latest ? `Versão ${latest.revision_number} · ${readingOrigin(saved.examReview.current_version.origin)}${saved.editing?" · edição não salva":""}` : "Sem transcrição · originais preservados" : c.data_origin === "synthetic_demo" && latest ? `Transcrição importada · revisão ${latest.revision_number}${latest.status === "ACCEPTED" ? " · aceita" : ""}` : latest?`Transcrição ${c.source_mode==="TEXT"?"textual":"automática"}${provider?` · ${/^mathpix/i.test(provider)?"Mathpix":provider}`:""} · revisão ${latest.revision_number}`:"As páginas originais permanecem preservadas.","caption-compact");
    metadata.append(compactCaption);
    setTab(saved.tab);
    const topline=node("div",undefined,"solution-topline");topline.append(solutionHeading,tabs);
    if(saved.dashboard){
      const solutionBody=node("div",undefined,"solution-body");
      solutionBody.append(transcriptionStatus,metadata,toolbar,views,provenance);
      solution.append(topline,solutionBody);
      if(saved.editing)saved.solutionCollapsed=false;
      revealSolution=Workspace.RetractablePanel({panel:solution,header:solutionHeading,body:solutionBody,saved,key:"solutionCollapsed",label:"solução do participante",defaultCollapsed:documentsCollapsed,onChange:collapsed=>{
        if(collapsed && saved.solutionExpanded){saved.solutionExpanded=false;updateExpanded();}
        if(!collapsed)updatePages();
      }});
    }else solution.append(topline, transcriptionStatus, metadata, toolbar, views, provenance);
    const analysis = node("section", undefined, "analysis-panel"), analysisHeading = node("header", undefined, "pane-header"); analysisHeading.appendChild(node("h2", "Análise ConfIA"));
    const analysisBody = node("div"); analysisBody.id = "analysis-content"; analysisBody.hidden = Boolean(saved.analysisCollapsed);
    const collapse = btn(saved.analysisCollapsed ? "Expandir análise" : "Recolher análise", () => {
      saved.analysisCollapsed = !saved.analysisCollapsed; analysisBody.hidden = saved.analysisCollapsed;
      collapse.textContent = saved.analysisCollapsed ? "Expandir análise" : "Recolher análise"; collapse.setAttribute("aria-expanded", String(!saved.analysisCollapsed));
    }, "secondary"); collapse.setAttribute("aria-controls", "analysis-content"); collapse.setAttribute("aria-expanded", String(!saved.analysisCollapsed));
    analysisHeading.appendChild(collapse); analysis.append(analysisHeading, analysisBody);
    if (saved.processing === "audit") analysisBody.appendChild(loading("Analisando matemática · executando verificações…"));
    if(c.exam_submission_id){
      const onOriginal=e=>{const index=saved.examPages.findIndex(p=>p.exam_page_id===e.exam_page_id);if(index<0)return;saved.page=index;setTab("original");drawer(false);solution.scrollIntoView({block:"start",behavior:"smooth"});};
      if(run){const report=node("div");window.ConfiaWorkspaceReport.renderQuestion(run,report,{onOriginal,simplified:Boolean(c.dynamic_context),onComplete:()=>completeDynamic(c,run),decisionPanel:humanDecisionPanel(c,saved,run),workflowDisabled:state.busy||saved.examReview.exam_finalized,onWorkflow:async action=>{if(state.busy)return;state.busy=true;try{await post("/"+action.route.map(encodeURIComponent).join("/"),action.body||{execution_key:window.crypto.randomUUID()});saved.loaded=false;}catch(e){state.message=e.message;}finally{state.busy=false;}await renderCorrection();}});analysisBody.append(report);}
      const comparison=saved.examReview.audit_comparison;
      const previousAudit=saved.examReview.previous_audit || (saved.audits||[]).find(r=>r.stale);
      const scoreText=(value,max)=>value==null?"não determinada":`${String(value).replace(".",",")} / ${max}`;
      if(comparison){
        const update=node("details");update.append(node("summary",run.status==="FAILED"?"Tentativa após correção da leitura":"Atualizado após correção da leitura"),
          node("p",`Sugestão anterior: ${scoreText(comparison.previous_suggested_score,comparison.previous_max_score)}`),
          node("p",`Sugestão atual: ${scoreText(comparison.current_suggested_score,run.max_score)}`),
          node("p",`Leitura anterior: ${comparison.previous_transcription_version_id} · leitura atual: ${comparison.current_transcription_version_id}`,"muted"));analysisBody.prepend(update);
      }else if(previousAudit && !run)analysisBody.append(note(`Sugestão anterior: ${scoreText(previousAudit.suggested_score,previousAudit.max_score)} · preservada no histórico.`));
      if(run?.status==="FAILED" && saved.examReview.reanalysis_required)analysisBody.prepend(note("Não foi possível concluir a reanálise. A leitura atual e as análises anteriores foram preservadas."));
      if(!run && !saved.processing)analysisBody.append(note("Aguardando análise. Nenhuma pontuação foi calculada para esta leitura."));
      if(!run)analysisBody.append(humanDecisionPanel(c,saved,null));
      const decisions=saved.examReview.human_decisions||[];
      if(decisions.length){const history=node("details");history.append(node("summary",`Histórico de decisões humanas (${decisions.length})`));
        for(const decision of decisions){const entry=node("details");entry.append(node("summary",`${decision.current?"Confirmação corrente":"Decisão histórica"} · Final: ${humanPoints(decision.final_points)} / ${humanPoints(decision.max_points)}`),humanDecisionDetails(decision));history.append(entry);}analysisBody.append(history);}
      const previous=(saved.audits||[]).filter(r=>r!==run);
      if(previous.length){const history=node("details");history.append(node("summary",`Histórico de análises (${previous.length})`));
        for(const old of previous){const entry=node("details"),content=node("div");entry.append(node("summary",`Análise anterior · versão ${old.revision_number} · ${scoreText(old.suggested_score,old.max_score)} · ${old.status==="FAILED"?"Falha técnica":old.review_required?"Revisar":"Concluída"}${old.completed_at?` · ${new Date(old.completed_at).toLocaleString("pt-BR")}`:""}`));window.ConfiaWorkspaceReport.renderQuestion(old,content,{onOriginal,historical:true});entry.append(content);history.append(entry);}analysisBody.append(history);}
    } else if (run) {
      if (run.stale) analysisBody.appendChild(note("Análise de uma revisão anterior. Analise a revisão atual antes de vincular a decisão."));
      if (run.result) {
        const report=node("div");
        window.ConfIAReport.render(run.result, report, { context: "evaluator", auditRun: run, workspace: true, dashboard:saved.dashboard, tmeItemScope:scopedItemId, uiState: saved, independentReview:saved.independentReviews?.[run.audit_run_id]?.[0], reviewError:saved.reviewError, reviewBusy:state.busy, onIndependentReview:()=>reviewDynamic(c,run), reconciliation:saved.reconciliation, dynamicPolicy:saved.dynamicPolicy, reconciliationError:saved.reconciliationError, onReconcile:profile=>reconcileDynamic(c,run,profile) }); analysisBody.appendChild(report); }
      else analysisBody.appendChild(note("Não foi possível concluir a análise. A decisão humana permanece disponível."));
    } else if (!saved.processing) analysisBody.appendChild(note((c.exam_submission_id || c.source_mode==="TEXT") ? "Aguardando análise. Nenhuma pontuação foi calculada para esta leitura." : "Reconheça a solução e analise para consultar critérios, evidências e verificações."));
    if(c.exam_submission_id && saved.examReview.reanalysis_required)analysisBody.prepend(note("Leitura alterada — reanálise necessária. A leitura foi corrigida. Reanalise esta questão para atualizar a sugestão. Análises anteriores permanecem no histórico."));
    const openDrawer = btn("Abrir análise", () => drawer(true), "secondary drawer-trigger"); openDrawer.setAttribute("aria-controls", "analysis-pane");
    const closeDrawer = btn("Fechar análise", () => { drawer(false); openDrawer.focus(); }, "secondary drawer-close");
    const drawer = open => { saved.drawerOpen = open; right.dataset.open = String(open); openDrawer.setAttribute("aria-expanded", String(open)); if (open) { right.scrollIntoView({block:"start",behavior:"smooth"}); closeDrawer.focus(); } };
    right.dataset.open = String(Boolean(saved.drawerOpen)); openDrawer.setAttribute("aria-expanded", String(Boolean(saved.drawerOpen)));
    right.addEventListener("keydown", event => { if (event.key === "Escape") { drawer(false); openDrawer.focus(); } });
    right.append(closeDrawer, analysis);
    const divider = node("div", undefined, "pane-splitter"); layout.append(solution, divider, right); window.ConfiaWorkspaceControls.attachSplitter(layout, divider);
    if(c.dynamic_context && saved.dynamicDecisionHistory?.length){const history=node("details");history.append(node("summary","Histórico de confirmações"));for(const row of saved.dynamicDecisionHistory){const d=row.decision;history.append(node("p",`${row.current?"Confirmação corrente":"Confirmação anterior invalidada"} · Primeira análise: ${d.grader_suggested_points} · Sugestão reconciliada: ${d.suggested_points} · Nota final: ${d.final_points}`));}analysisBody.append(history);}
    const decisionBox = c.exam_submission_id ? node("div") : decisionPanel(c, saved, run?.status === "COMPLETED" && (!run.stale || saved.decision) ? run : null, scopedItemId);
    if(saved.dashboard && !c.exam_submission_id){
      const decisionTitle=decisionBox.children[0];
      const decisionHeading=node("div",undefined,"decision-heading");
      decisionHeading.append(decisionTitle);
      const decisionBody=node("div",undefined,"decision-body");
      decisionBody.append(...Array.from(decisionBox.children).filter(child=>child!==decisionTitle));
      decisionBox.replaceChildren(decisionHeading,decisionBody);
      Workspace.RetractablePanel({panel:decisionBox,header:decisionHeading,body:decisionBody,saved,key:"decisionCollapsed",label:"decisão docente"});
    }
    if(c.exam_submission_id)decisionBox.hidden=true;
    else { right.className += " analysis-with-decision"; right.append(decisionBox); }
    const actionbar = node("div", undefined, "workspace-actions");
    const reading=saved.examReview?.reading_review;
    if(reading?.required && latest){
      const reviewBox=node('section',undefined,'tme-panel');reviewBox.setAttribute('aria-label','Conferência da leitura');
      reviewBox.append(node('h3','Conferência da transcrição'),note(reading.status==='CONFIRMED'?(reading.confirmation?.reviewer_role==='STUDENT'?'Texto e escopo conferidos pelo aluno; não representa conferência docente.':'Texto e escopo conferidos explicitamente pelo professor.'):reading.status==='UNRESOLVED'?'Há trechos ilegíveis, ambíguos ou páginas sem leitura. Corrija a transcrição antes de autorizar a análise.':'Transcrição disponível; ainda não conferida pelo professor.'),note(reading.technically_accepted?'Vinculação técnica registrada; ela não substitui a conferência humana.':'A vinculação técnica será registrada ao iniciar a análise.'));
      if(reading.shared_pages?.length)reviewBox.append(note(`Página(s) ${reading.shared_pages.join(', ')} compartilhada(s): confira se o texto contém somente a resposta desta questão.`));
      if(reading.status==='NEEDS_CONFIRMATION'){
        const check=node('input');check.type='checkbox';check.setAttribute('aria-label','Conferi o texto com os originais e somente os trechos desta questão');
        const confirm=btn('Confirmar leitura desta questão',async()=>{
          if(state.busy||saved.editing||!check.checked)return;state.busy=true;
          try{await post(`/tme/question-attempts/${c.case_id}/transcriptions/${saved.history.transcription.transcription_id}/confirm-reading`,{revision_number:reading.revision_number,revision_sha256:reading.revision_sha256,confirmed:true,question_scope_confirmed:true});saved.loaded=false;state.message='Conferência registrada. A correção pode ser autorizada.';}catch(e){state.message=e.message;}finally{state.busy=false;}
          if(state.current===c)await renderCorrection();
        });confirm.disabled=true;check.addEventListener('change',()=>{confirm.disabled=!check.checked||state.busy||Boolean(saved.editing);});
        check.disabled=state.busy||Boolean(saved.editing)||Boolean(saved.examReview.exam_finalized);
        reviewBox.append(field('Conferi o texto com os originais e somente os trechos desta questão',check),confirm);
      }
      actionbar.append(reviewBox);
    }
    const directPending=Boolean(saved.originalText?.teacher_confirmation_required && latest && !saved.history.acceptances.some(a=>a.revision_number===latest.revision_number && a.acceptance_note===window.ConfIATeacherDirect.confirmation));
    if(directPending){
      const check=node('input');check.type='checkbox';check.setAttribute('aria-label','Conferi a transcrição com o original');
      const confirm=btn('Confirmar transcrição',async()=>{
        if(!check.checked||state.busy||saved.editing)return;
        state.busy=true;
        try{await post(`/tme/cases/${c.case_id}/transcriptions/${saved.history.transcription.transcription_id}/accept`,{revision_number:latest.revision_number,reviewer_identity_verified:false,acceptance_note:window.ConfIATeacherDirect.confirmation});saved.loaded=false;state.message='Transcrição confirmada. Agora execute a correção.';}
        catch(error){state.message=error.message;}finally{state.busy=false;}
        await renderCorrection();
      });confirm.disabled=true;check.disabled=state.busy||Boolean(saved.editing);
      check.addEventListener('change',()=>{confirm.disabled=!check.checked||state.busy||Boolean(saved.editing);});
      actionbar.append(field('Conferi a transcrição com o original; isso não confirma a validade matemática.',check),confirm);
    }
    const progress = saved.processing === "audit" ? "Analisando matemática · executando verificações…" : saved.processing === "recognition" ? "Reconhecendo solução…" : state.message || (run?.status === "FAILED" ? "Não foi possível concluir a análise matemática." : run ? (incomplete(c, run) ? incompleteMessage : "Análise concluída.") : latest ? (c.exam_submission_id || c.source_mode==="TEXT") ? "Transcrição disponível." : "Transcrição automática disponível." : saved.feedback?.state === "FAILED" ? saved.feedback.message : "Aguardando reconhecimento");
    actionbar.appendChild(note(progress));
    actionbar.dataset.quiet=String(!c.exam_submission_id && !state.message && !saved.processing && run?.status==="COMPLETED" && !run.stale && !incomplete(c, run));
    let primary;
    if (!latest && (!c.exam_submission_id || pages.length)) primary = btn(saved.feedback?.state === "FAILED" ? "Tentar novamente" : "Reconhecer", recognize);
    else if(c.exam_submission_id && latest) primary=btn(run?.status==="FAILED"?"Tentar novamente":saved.examReview.reanalysis_required?"Reanalisar questão":run?"Executar nova análise":"Analisar com ConfIA",audit);
    else if (!c.exam_submission_id && (!run || run.stale || run.status === "FAILED" || incomplete(c, run))) primary = btn(run?.status === "FAILED" || incomplete(c, run) ? "Tentar novamente" : "Analisar com ConfIA", audit);
    if (primary) { primary.disabled = state.busy || directPending || Boolean(saved.editing) || Boolean(saved.examReview?.exam_finalized) || Boolean(latest && reading?.required && reading.status!=='CONFIRMED'); actionbar.appendChild(primary); }
    // CONFIA_RETRY_RIGHT_COLUMN_V1: move, do not duplicate, the existing retry action.
    // Shared dashboard for both SPECIALIZED and DYNAMIC, including provider failures.
    if (saved.dashboard && !c.exam_submission_id &&
        primary?.textContent === "Tentar novamente") {
      const retrySlot = node("div", undefined, "decision-retry-actions");
      retrySlot.setAttribute("aria-label", "Repetir análise matemática");
      retrySlot.appendChild(primary);
      decisionBox.appendChild(retrySlot);
    }
    if (saved.processing === "recognition") actionbar.appendChild(loading("Reconhecendo…"));
    const heading = context(c, saved.decision || saved.examReview?.current_human_decision ? 3 : run ? 2 : latest ? 1 : 0); heading.appendChild(openDrawer);
    if(c.exam_submission_id){
      const info=Array.from(heading.children).find(el=>el.className==="case-information");
      info?.append(node("span",`${saved.fullExam.assessment.assessment.title} · Pontuação máxima: ${c.max_score}`));
      const partial=saved.examReview.partial_suggestion;
      if(partial)info?.append(node("span",`Sugestão ConfIA${partial.complete?"":" parcial"}: ${String(partial.suggested_score).replace(".",",")} / ${partial.max_score} · ${partial.analyzed_questions}/${partial.total_questions} questões${partial.awaiting_reanalysis?` · ${partial.awaiting_reanalysis} aguardando reanálise`:""}`));
      const confirmed=saved.examReview.confirmed_total;
      if(confirmed)info?.append(node("span",`Confirmado: ${humanPoints(confirmed.final_score)} / ${humanPoints(confirmed.max_score)} · ${confirmed.confirmed_questions}/${confirmed.total_questions} questões · ${confirmed.remaining_questions} ainda não homologadas`));
      actionbar.append(btn(saved.examReview.exam_finalized?"Ver correção finalizada":"Resumo da correção",()=>{if(state.busy)return;state.current=null;return fullExam.summary(c.exam_submission_id);},"secondary"));
      const examActions=actions(...Array.from(actionbar.children).filter(el=>el.tagName==="BUTTON"));actionbar.append(examActions);for(const button of examActions.children)button.disabled=button.disabled||state.busy;
      if(saved.examReview.exam_finalized)heading.append(note("Prova finalizada. Reabra a correção no resumo para fazer alterações."));
      if(!pages.length)heading.append(note("Associe páginas a esta questão antes de registrar a leitura."));
    }
    const problem = state.problems?.find(p => (p.problem_id || p.id) === c.problem_id);
    const statement = Workspace.ProblemStatement(problem,saved,state.presentations);
    if(saved.dashboard)statement.revealContent=Workspace.RetractablePanel({panel:statement,header:statement.children[0],body:statement.children[1],saved,key:"statementCollapsed",label:"enunciado",defaultCollapsed:documentsCollapsed,onChange:collapsed=>{if(!collapsed)statement.updateStatementLayout();}});
    for (const [heading, name] of [[solutionHeading,"document"],[analysisHeading,"chart"]]) {
      heading.querySelectorAll("h2")[0]?.prepend(window.ConfiaTmeHome.icon(name));
    }
    show(heading, statement, layout, actionbar, ...(c.exam_submission_id?[decisionBox]:[]));
    let sticky;
    const updateClearance=()=>Workspace.reserveDecisionSpace(root,c.exam_submission_id?decisionBox:null,sticky);
    saved.resizeObserver?.disconnect();
    if (window.ResizeObserver) { saved.resizeObserver=new window.ResizeObserver(()=>{updatePages();statement.updateStatementLayout();updateClearance();});saved.resizeObserver.observe(original);saved.resizeObserver.observe(statement.richContent);saved.resizeObserver.observe(decisionBox); }
    updatePages(); statement.updateStatementLayout();
    // Only the pre-audit CTA stays fixed on small screens. Finalization lives
    // exclusively below the analysis in the same column, without a duplicate score.
    if (!saved.decision && !c.exam_submission_id && primary) {
      sticky = node("div", undefined, "correction-action-bar"); sticky.setAttribute("aria-label","Ação da correção");
      const action = btn(primary.textContent,()=>primary.click()); action.disabled=primary.disabled;
      sticky.append(node("span",saved.processing ? "Processando…" : latest ? "Transcrição disponível" : "Solução preservada"),action);
      for(const control of sticky.querySelectorAll("button")) control.disabled=control.disabled||state.busy;
      root.appendChild(sticky);saved.resizeObserver?.observe(sticky);
    }
    updateClearance();
  }
  const readingOrigin=value=>({human:"Humana",capture:"Automática · captura importada",automatic:"Automática",digital_ink:"Escrita digital"})[value]||value;
  async function openExamQuestion(c, detail) {
    const generation=state.generation;
    state.current=c;
    await loadWorkspaceContext();if(generation!==state.generation)return;
    state.message="";
    const saved=local(c);saved.fullExam=detail;saved.loaded=false;
    await renderCorrection();
  }
  async function importCapture(c){
    if(state.busy)return;state.busy=true;
    const saved=local(c);
    try{await post(`/tme/cases/${c.case_id}/transcriptions`,{origin:"capture",expected_mapping_version:saved.examReview.mapping_version});
      saved.loaded=false;saved.tab="transcript";state.message="Leitura importada como versão 1. Confira com o original.";
    }catch(e){state.message=e.message;}finally{state.busy=false;}
    if(state.current===c)await renderCorrection();
  }
  async function saveQuestionReading(c,editor){
    const saved=local(c),latest=saved.history?.revisions.at(-1),base=saved.editingBase??latest?.revision_number??0;
    const areas=Array.from(editor.querySelectorAll("textarea"));
    const segments=[];
    areas.forEach((area,index)=>{
      const old=latest?.segments.filter(s=>s.page_index===index).sort((a,b)=>a.order-b.order)||[];
      const unclear=Array.from(editor.querySelectorAll('input')).find(x=>x.dataset.unreadablePage===String(index))?.checked;
      const text=area.value.trim()||(unclear?'[Trecho ilegível]':'');if(!text)return;
      const previous=old.map(s=>s.text||s.latex||"").join("\n\n");
      if(text===previous && (!saved.examReview?.reading_review?.required || Boolean(unclear)===old.some(s=>s.kind==='unknown')))segments.push(...old);
      else segments.push({segment_id:`review-page:${index}`,page_index:index,order:0,kind:unclear?"unknown":"text",text});
    });
    if(!segments.length){state.message="Informe a leitura de pelo menos uma página.";return renderCorrection();}
    if(latest && base===latest.revision_number && JSON.stringify(segments)===JSON.stringify(latest.segments)){
      saved.editing=false;saved.readingDirty=false;saved.editors={};delete saved.editingBase;state.message="A leitura não mudou. Nenhuma versão adicional foi criada.";return renderCorrection();
    }
    state.busy=true;for(const control of editor.querySelectorAll("button,textarea"))control.disabled=true;
    try{
      if(base===0)await post(`/tme/cases/${c.case_id}/transcriptions`,{origin:"manual",expected_mapping_version:saved.examReview.mapping_version,segments});
      else await post(`/tme/cases/${c.case_id}/transcriptions/${saved.history.transcription.transcription_id}/revisions`,{based_on_revision_number:base,change_type:"reading_correction",status:"NEEDS_REVIEW",segments});
      saved.loaded=false;saved.editing=false;saved.readingDirty=false;saved.editors={};delete saved.editingBase;
      state.message="Nova versão salva. A leitura anterior e os originais foram preservados.";
    }catch(e){state.message="Não foi possível salvar. Seu rascunho foi mantido; confira se outra revisão foi salva antes de tentar novamente.";}
    finally{state.busy=false;}
    if(state.current===c)await renderCorrection();
  }
  window.addEventListener("beforeunload",event=>{
    if([...state.cache.values()].some(s=>s.readingDirty)){event.preventDefault();event.returnValue="";}
  });
  async function saveRevision(c, editor) {
    if (state.busy) return;
    if(c.exam_submission_id)return saveQuestionReading(c,editor);
    const saved = local(c), history = saved.history, latest = history.revisions.at(-1);
    const areas = Array.from(editor.querySelectorAll("textarea")), pages = [...new Set(latest.segments.map(s => s.page_index))].sort((a,b) => a-b);
    if (areas.some(area => !area.value.trim())) { state.message = "Todas as páginas precisam de transcrição."; return renderCorrection(); }
    state.busy = true;
    try {
      await post(`/tme/cases/${c.case_id}/transcriptions/${history.transcription.transcription_id}/revisions`, {
        based_on_revision_number: latest.revision_number, reviewer_identity_verified: false, change_type: "reading_correction", status: "NEEDS_REVIEW",
        segments: pages.map((index, i) => ({ segment_id: `tme-page:${index}`, page_index: index, order: 0, kind: "text", text: areas[i].value.trim() })) });
      saved.loaded = false; saved.editing = false; saved.editors = {}; state.message = "Nova revisão salva. A leitura anterior foi preservada.";
    } catch (_) { state.message = "Não foi possível salvar a revisão. Seu texto foi preservado; tente novamente."; }
    finally { state.busy = false; }
    if (state.current === c) await renderCorrection();
  }
  async function audit() {
    if (state.busy) return;
    const c = state.current, saved = local(c), history = saved.history, latest = history?.revisions.at(-1);
    if (!latest || c.exam_submission_id && saved.editing) return;
    const reanalysis=Boolean(c.exam_submission_id && saved.examReview.reanalysis_required);
    state.busy = true; saved.processing = "audit"; await renderCorrection();
    try {
      const accepted = await ensureAcceptance(c, history, latest);
      const request={transcription_id:history.transcription.transcription_id,revision_number:latest.revision_number,acceptance_id:accepted.acceptance_id};
      {
        const version=`${history.transcription.transcription_id}:${latest.revision_number}`;
        if(saved.auditRequestVersion!==version){delete saved.auditRequestKey;saved.auditRequestVersion=version;}
        saved.auditRequestKey ||= window.crypto.randomUUID();request.execution_key=saved.auditRequestKey;
      }
      const run = await post(`/tme/cases/${c.case_id}/audits`, request);
      let pipelineError="",dynamicReady=false;
      if(c.dynamic_context && window.ConfIADynamicCorrection){
        try{
          const completed=await window.ConfIADynamicCorrection.complete({caseId:c.case_id,run,api,post});
          saved.reconciliation=completed?.stale?null:completed?.reconciliation;
          dynamicReady=Boolean(completed&&!completed.stale&&completed.reconciliation?.reconciled_suggested_score!=null&&!completed.reconciliation?.technical_uncertainty);
          if(!dynamicReady)pipelineError=incompleteMessage;
        }
        catch(error){pipelineError="Grader preservado. A revisão ou reconciliação não pôde ser concluída; retome no relatório. Nenhuma nota final foi confirmada.";}
      }
      delete saved.auditRequestKey;
      if(c.exam_submission_id || c.dynamic_context) saved.loaded=false;
      saved.audits = [run, ...(saved.audits || []).filter(r => r.audit_run_id !== run.audit_run_id)]; state.message = run.stale ? "A leitura mudou durante a análise. O resultado foi preservado no histórico; reanalise a versão atual." : run.status === "COMPLETED" ? (incomplete(c, run)&&!dynamicReady ? incompleteMessage : "Análise concluída.") : reanalysis ? "Não foi possível concluir a reanálise." : "Não foi possível concluir a análise matemática.";
      if(pipelineError)state.message=pipelineError;
    } catch (_) { if(c.exam_submission_id||c.dynamic_context)saved.loaded=false;state.message = reanalysis ? "Não foi possível concluir a reanálise. Confira a versão atual e tente novamente." : "Não foi possível concluir a análise matemática. A solução permanece preservada; tente novamente."; }
    finally { state.busy = false; saved.processing = null; }
    if (state.current === c && state.view === "workspace") await renderCorrection();
  }
  async function ensureAcceptance(c, history, latest) {
    if(local(c).examReview?.reading_review?.required && local(c).examReview.reading_review.status!=='CONFIRMED')throw new Error('Confirme explicitamente a leitura desta questão antes da correção.');
    let accepted = history.acceptances.find(a => a.revision_number === latest.revision_number);
    if (!accepted && local(c).originalText?.teacher_confirmation_required)throw new Error("Confirme explicitamente a transcrição antes de corrigir.");
    if (!accepted) {
      const receipt = await post(`/tme/cases/${c.case_id}/transcriptions/${history.transcription.transcription_id}/accept`, { revision_number: latest.revision_number, reviewer_identity_verified: false, acceptance_note: "Vinculação automática da revisão para análise ou decisão a pedido do avaliador; sem conferência humana obrigatória." });
      accepted = receipt.acceptance; history.acceptances.push(accepted);
    } return accepted;
  }
  async function nextCorrection(c) {
    if (state.busy) return;
    const summary = await api("/tme/home-summary?period=all");
    const next = summary.priority_cases.find(item => item.case_id !== c.case_id);
    if (next) return openCase(next.case_id);
    await cases(); root.prepend(note("Não há outra correção pendente na fila."));
  }
  const humanPoints=v=>v==null?"Não determinada":Number(v).toLocaleString("pt-BR",{maximumFractionDigits:2});
  function humanDecisionDetails(d){
    const box=node("div"),delta=Number(d.adjustment_delta),fmt=humanPoints;
    box.append(node("p",`ConfIA: ${fmt(d.suggested_points)} / ${fmt(d.max_points)}`),node("p",`Nota final: ${fmt(d.final_points)} / ${fmt(d.max_points)}`),
      node("p",d.adjudication?"Decisão humana por critério · sem certificação formal":delta?`Ajuste: ${delta>0?"+":""}${fmt(d.adjustment_delta)}`:"Sugestão aceita"),node("p",d.override_reason||"Sem ajuste de pontuação."),
      node("p",`Confirmada por ${d.decided_by_user_id} · ${new Date(d.decided_at).toLocaleString("pt-BR")}`));
    if(d.adjudication)for(const item of d.adjudication.criteria)box.append(node("p",`${item.criterion_id}: ${fmt(item.final_points)} — ${item.justification}`),node("p",item.dependency_justification||""));
    if(d.review_required_snapshot)box.append(note("Homologação realizada com alertas de revisão do ConfIA."));
    const technical=node("details");technical.append(node("summary","Vínculos da decisão"),node("pre",JSON.stringify(d,window.ConfIAReport.publicTechnicalValue,2)));box.append(technical);return box;
  }
  function adjudicationForm(items,rec,saved,onSubmit){
    if(saved.adjudicationKey!==rec.reconciliation_id){saved.adjudicationKey=rec.reconciliation_id;saved.adjudicationDraft={};}
    const draft=saved.adjudicationDraft, form=node("form"), rows=[], reason=node("textarea"),error=note("");
    form.setAttribute("aria-label","Adjudicação humana por critério");error.setAttribute("role","alert");
    form.append(node("h3","Adjudicação humana"),note("A nota automática permanece indeterminada. Confira os pareceres, a solução e a rubrica; decida cada critério explicitamente. Zero deve ser digitado. Esta decisão não é certificação Lean."));
    for(const item of items){
      const id=item.rubric_item_id||item.criterion_id, label=item.label||item.description||id, row=draft[id]||={};
      const score=node("input"),why=node("textarea");
      score.type="number";score.min="0";score.max=String(item.max_points);score.step="0.01";score.required=true;score.value=row.points??"";
      why.maxLength=2000;why.required=true;why.value=row.justification||"";
      score.addEventListener("input",()=>{row.points=score.value;});why.addEventListener("input",()=>{row.justification=why.value;});
      form.append(field(`${label} · pontos (máximo ${item.max_points})`,score),node("p",item.teacher_guidance||item.rubric_notes||""),field(`${label} · justificativa`,why));
      let dependency=null;
      if(item.dependencies?.length){dependency=node("textarea");dependency.required=true;dependency.maxLength=2000;dependency.value=row.dependency_justification||"";dependency.addEventListener("input",()=>{row.dependency_justification=dependency.value;});form.append(field(`${label} · aplicação das dependências (${item.dependencies.join(", ")})`,dependency));}
      const allowed=item.credit_levels?.length?[0,Number(item.max_points),...item.credit_levels.map(l=>Number(l.points))]:null;
      if(allowed)form.append(node("p",`Créditos autorizados: ${allowed.join(", ")}.`));
      rows.push({id,score,why,dependency,max:Number(item.max_points),allowed});
    }
    reason.required=true;reason.maxLength=2000;reason.value=draft.reason||"";reason.addEventListener("input",()=>{draft.reason=reason.value;});
    form.append(field("Justificativa da adjudicação humana",reason));
    const submit=btn("Confirmar adjudicação humana",async()=>{
      if(state.busy)return;
      if(!rows.length){error.textContent="Rubrica aprovada indisponível. Recarregue a questão.";return;}
      for(const r of rows){const n=Number(r.score.value);if(!r.score.value.trim()||!Number.isFinite(n)||n<0||n>r.max||(r.allowed&&!r.allowed.includes(n))||Math.abs(n*100-Math.round(n*100))>1e-7||!r.why.value.trim()||(r.dependency&&!r.dependency.value.trim())){error.textContent="Decida todos os critérios dentro dos limites e justifique as decisões e dependências.";return;}}
      if(!reason.value.trim()){error.textContent="Informe a justificativa da adjudicação.";return;}
      return onSubmit({final_points:(rows.reduce((total,r)=>total+Math.round(Number(r.score.value)*100),0)/100).toFixed(2),override_reason:reason.value.trim(),
        adjudication:{rubric_sha256:rec.context.rubric_sha256,criteria:rows.map(r=>({criterion_id:r.id,final_points:r.score.value,justification:r.why.value.trim(),dependency_justification:r.dependency?.value.trim()||null}))}});
    });
    form.addEventListener("submit",event=>{event.preventDefault();submit.click();});form.append(submit,error);
    for(const control of form.querySelectorAll("button,input,textarea"))control.disabled=state.busy||Boolean(saved.editing);
    return form;
  }
  function humanDecisionPanel(c,saved,run){
    const box=node("section");box.setAttribute("aria-label","Homologação da questão");
    const current=saved.examReview.current_human_decision;
    const finalized=saved.examReview.exam_finalized;
    if(current){
      const delta=Number(current.adjustment_delta),success=note("✓ Confirmada");success.classList.add("decision-success");
      box.append(success,node("strong",`Nota final: ${humanPoints(current.final_points)} / ${humanPoints(current.max_points)}`),node("p",current.adjudication?"Decisão humana por critério · sem certificação formal":delta?`Ajuste: ${delta>0?"+":""}${humanPoints(current.adjustment_delta)}`:"Sugestão aceita"));
      const detail=node("details");detail.append(node("summary","Ver decisão"),humanDecisionDetails(current));box.append(detail);
      if(!finalized)box.append(btn("Reabrir questão",()=>humanAction(c,{human_decision_id:current.human_decision_id},true),"secondary"));
    }else if(run?.engine_mode==="DYNAMIC" && !run.stale && run.status==="COMPLETED" && run.reconciliation && run.suggested_score==null){
      box.append(adjudicationForm(run.rubric_items,run.reconciliation,saved,values=>humanAction(c,{...values,
        audit_run_id:run.audit_run_id,transcription_version_id:run.transcription_version_id,reconciliation_id:run.reconciliation_id,
        expected_last_decision_id:saved.examReview.last_human_decision_id||null,decision_type:"ADJUST_SCORE"})));
    }else if(!run || run.stale || run.status!=="COMPLETED" || run.suggested_score==null || run.suggestion_ready===false){
      box.append(note("Uma análise atual com pontuação disponível é necessária antes da homologação."));
    }else{
      if(saved.humanDraftRun!==run.audit_run_id){saved.humanDraftRun=run.audit_run_id;saved.humanDraft={};saved.humanAdjust=false;}
      saved.humanDraft ||= {};
      if(run.review_required)box.append(note("O ConfIA pede revisão. Confira os alertas antes de homologar conscientemente."));
      const selection={...(run.reconciliation_id?{reconciliation_id:run.reconciliation_id}:{}),audit_run_id:run.audit_run_id,transcription_version_id:run.transcription_version_id,expected_last_decision_id:saved.examReview.last_human_decision_id||null};
      box.append(actions(btn("Aceitar sugestão",()=>humanAction(c,{...selection,decision_type:"ACCEPT_SUGGESTION"})),
        btn("Ajustar nota",()=>{saved.humanAdjust=true;renderCorrection();},"secondary")));
      if(saved.humanAdjust){
        const form=node("div"),score=node("input"),reason=node("textarea"),error=note("");
        score.type="number";score.min="0";score.max=String(c.max_score);score.step="0.01";score.value=saved.humanDraft.score??String(run.suggested_score);
        reason.maxLength=2000;reason.value=saved.humanDraft.reason||"";
        score.addEventListener("input",()=>{saved.humanDraft.score=score.value;});reason.addEventListener("input",()=>{saved.humanDraft.reason=reason.value;});
        form.append(field("Nota final da questão",score),field("Motivo do ajuste",reason),error,actions(btn("Confirmar ajuste",()=>{
          const value=Number(score.value);
          if(score.value.trim()===""||!Number.isFinite(value)||value<0||value>Number(c.max_score)||Math.abs(value*100-Math.round(value*100))>1e-7){error.textContent=`Informe uma nota entre 0 e ${c.max_score}, com até duas casas decimais.`;return;}
          if(value!==Number(run.suggested_score)&&!reason.value.trim()){error.textContent="Informe o motivo do ajuste.";return;}
          return humanAction(c,{...selection,decision_type:"ADJUST_SCORE",final_points:score.value,override_reason:reason.value.trim()||null});
        }),btn("Cancelar ajuste",()=>{saved.humanAdjust=false;renderCorrection();},"secondary")));box.append(form);
      }
    }
    if(saved.processing==="decision")box.append(note("Registrando decisão…"));
    for(const control of box.querySelectorAll("button,input,textarea"))control.disabled=state.busy||Boolean(saved.editing)||Boolean(finalized);
    return box;
  }
  async function humanAction(c,body,reopen=false){
    const saved=local(c);if(state.busy||saved.editing||saved.examReview?.exam_finalized)return;
    const serialized=JSON.stringify({body,reopen});
    if(saved.humanRequestBody!==serialized){saved.humanRequestBody=serialized;saved.humanRequestKey=window.crypto.randomUUID();}
    state.busy=true;saved.processing="decision";await renderCorrection();
    try{
      await post(`/tme/cases/${c.case_id}/${reopen?"reopen":"decision"}`,{...body,execution_key:saved.humanRequestKey});
      delete saved.humanRequestKey;delete saved.humanRequestBody;saved.humanAdjust=false;saved.humanDraft={};
      state.message=reopen?"Questão reaberta. A decisão anterior permanece no histórico.":"Questão confirmada. Sugestão ConfIA e decisão humana preservadas.";
    }catch(error){
      state.message=error.status===409?"A análise, leitura ou decisão mudou. Confira os dados atuais antes de homologar.":"Não foi possível registrar a decisão. Confira os valores e tente novamente.";
      if(error.status===409){delete saved.humanRequestBody;delete saved.humanRequestKey;saved.humanAdjust=false;}
    }finally{state.busy=false;saved.processing=null;saved.loaded=false;}
    if(state.current===c&&state.view==="workspace")await renderCorrection();
  }
  function decisionPanel(c, saved, run, scopedItemId=null) {
    const reconciliation=c.dynamic_context?saved.reconciliation:null;
    if(reconciliation && run)run={...run,result:{...run.result,score:reconciliation.reconciled_suggested_score==null?null:Number(reconciliation.reconciled_suggested_score),max_score:Number(reconciliation.max_score)}};
    const scopedItem=scopedItemId&&!c.dynamic_context?
      (run?.result?.assessment?.items||[]).find(item=>item.item_id===scopedItemId):null;
    const scopedScore=scopedItem?.status==="decided" && scopedItem.points_awarded!=null
      ?Number(scopedItem.points_awarded):null;

    const box = node("section", undefined, "decision-bar"); box.setAttribute("aria-label", "Decisão do avaliador"); box.id="evaluator-decision";
    const decisionHeading=node("h2","Decisão docente"); decisionHeading.prepend(window.ConfiaTmeHome.icon("user")); box.appendChild(decisionHeading);
    // The analysis report already shows the ConfIA suggestion. Keep only
    // the evaluator's decision controls here to avoid duplicate scoring UI.
    if (saved.decision) {
      const success=note("Correção registrada");success.classList.add("decision-success");
      const recorded=node("div",undefined,"decision-recorded-score");
      recorded.append(node("span","Pontuação final do avaliador:"),node("strong",`${saved.decision.final_points} / ${saved.decision.max_points}`));
      if(saved.decision.tme_item_id)recorded.prepend(node("small",`Item (${saved.decision.tme_item_id})`));
      const confirmation=window.ConfiaTmeHome.icon("check");confirmation.classList.add("decision-confirmation");recorded.append(confirmation);
      box.append(success,recorded,node("span", "Finalizada", "status"));
      if(saved.decision.adjudication)box.append(humanDecisionDetails(saved.decision));
      const detail = node("details", undefined, "decision-recorded-observation"); detail.open=true; detail.append(node("summary", "Observação registrada"), node("p", saved.decision.feedback || "Sem comentário.")); box.append(detail,actions(btn("Corrigir próxima",()=>nextCorrection(c).catch(showError)),btn("Voltar para fila",()=>navigate("cases"),"secondary")));return box;
    }
    if(c.dynamic_context && reconciliation && reconciliation.reconciled_suggested_score==null && !saved.reconciliationError && run?.status==="COMPLETED" && !run.stale){
      const manual=node('details',undefined,'manual-adjudication');manual.append(node('summary','Abrir revisão docente por critério — nota não determinada'));
      manual.append(adjudicationForm((saved.approvedRubric?.criteria||[]).map(d=>({...d,label:d.title,rubric_notes:d.notes})),reconciliation,saved,async values=>{
        state.busy=true;
        try{saved.decision=await post(`/tme/cases/${c.case_id}/decision`,{...values,audit_run_id:run.audit_run_id,reconciliation_id:reconciliation.reconciliation_id,max_points:reconciliation.max_score});saved.loaded=false;}
        catch(error){state.message=error.message;}finally{state.busy=false;}
        await renderCorrection();
      }));box.append(note('O ConfIA não determinou uma pontuação automática. A revisão docente por critério permanece disponível.'),manual);return box;
    }
    if(c.dynamic_context && (!reconciliation || saved.reconciliationError || run?.stale)){
      box.append(note("Conclua a revisão independente e a reconciliação corrente antes de homologar a sugestão."));return box;
    }
    if(scopedItemId)box.append(note(`Decisão exclusiva do item (${scopedItemId}); a nota total da questão permanece independente. ${scopedItem?.needs_review?"Conferência humana recomendada.":""}`));
    const unresolvedSpecialized=!c.dynamic_context && run?.result?.schema_version==="tme-audit-result.v1"
      && (scopedItemId?scopedScore===null:run.result.score==null);
    if(unresolvedSpecialized)box.append(note(
      "Não há sugestão automática definitiva neste escopo. Para concluir, o professor deve informar a pontuação final e justificar a adjudicação. Os pontos confirmados não são automaticamente a nota final."
    ));
    const form = node("form"), controls = {}, scoreRow = node("div", undefined, "decision-score-row"), extras = node("details", undefined, "decision-observation"); extras.open = Boolean(saved.observationOpen);
    const observationFields = node("div", undefined, "observation-fields");
    extras.append(node("summary", "Adicionar observação"), observationFields); extras.addEventListener("toggle", () => { saved.observationOpen = extras.open; });
    const expected = () => scopedItemId
      ?(scopedScore==null ? null : scopedScore)
      :run?.result?.score == null || !Number(run?.result?.max_score)
        ?null:Math.round((run.result.score / run.result.max_score * Number(controls.max.value) + Number.EPSILON) * 100) / 100;
    const reveal = () => { extras.open=true; saved.observationOpen=true; };
    // Mirrors audit_snapshot's existing eligibility; technical failures never
    // create a compulsory override reason that the server does not require.
    const result=run?.result;
    const suggestionEligible=result && result.rubric_assessment?.assessment_status!=="indeterminate" && !(result.rubric_assessment?.items||[]).some(item=>item.verification_status==="technical_error") && !(result.microclaims||[]).some(item=>item.verification_status==="technical_error") && result.pedagogical_report?.verification_status!=="technical_error";
    const validateReason = () => {
      const value=expected();
      const differs=suggestionEligible && value!==null && controls.final.value!=="" && Number(controls.final.value)!==value;
      const manualTME=Boolean(unresolvedSpecialized&&value===null&&controls.final.value!=="");
      controls.reason.required=differs||manualTME;
      if(differs||manualTME)reveal();
    };
    for (const [name, label] of [["max", "Pontuação máxima"], ["final", "Pontuação final"], ["feedback", "Justificativa / devolutiva"], ["reason", "Motivo para divergir da sugestão"]]) {
      const input = node(["max", "final"].includes(name) ? "input" : "textarea"); controls[name] = input; input.name = name; if(name==="final") input.placeholder="—";
      if (["max", "final"].includes(name)) { input.type = "number"; input.min = name === "max" ? "0.01" : "0"; input.max = "1000"; input.step = "0.01"; input.required = true; }
      else input.maxLength=name==="reason"?2000:10000;
      input.value = saved.draft[name] ?? (name === "max" ? String(scopedItem?.max_points??run?.result?.max_score??10) : "");
      input.addEventListener("input", () => { saved.draft[name] = input.value; validateReason(); });
      (name === "final" ? scoreRow : observationFields).appendChild(field(label, input));
    }
    if(reconciliation){controls.max.readOnly=true;controls.max.value=String(reconciliation.max_score);}
    if(scopedItem){controls.max.readOnly=true;controls.max.value=String(scopedItem.max_points);}
    validateReason();
    const use = btn("Usar sugestão", () => { if (expected() != null) { controls.final.value = String(expected()); saved.draft.final = controls.final.value; validateReason(); controls.final.focus(); } }, "secondary"); use.disabled = state.busy || expected()===null;
    const adjust = btn("Ajustar", () => { reveal(); controls.final.focus(); box.scrollIntoView({block:"center",behavior:"smooth"}); }, "secondary ghost"); saved.adjustDecision=()=>adjust.click();
    // Grade and shortcuts form one responsive line; only the visual
    // grouping changes. Decision validation and server payload stay intact.
    const scoreButtons = node("div", undefined, "decision-score-buttons");
    scoreButtons.append(use, adjust); scoreRow.append(scoreButtons);
    const error = note(""); error.classList.add("decision-error");
    const submit = btn("Finalizar correção", async () => {
      if (state.busy) return;
      if (!controls.max.checkValidity()) { reveal(); controls.max.reportValidity(); return; }
      if (!controls.final.reportValidity()) return;
      if (Number(controls.final.value) > Number(controls.max.value)) { error.textContent = "A pontuação final não pode superar a máxima."; return; }
      validateReason();
      if (controls.reason.required && !controls.reason.value.trim()) { reveal(); controls.reason.focus(); controls.reason.scrollIntoView({block:"center"}); error.textContent=unresolvedSpecialized?"Justifique a pontuação definida pelo professor para este escopo indeterminado.":"Informe o motivo para divergir da sugestão ConfIA."; return; }
      if (!saved.history?.revisions.length) { error.textContent="Reconheça a solução para vincular a decisão à transcrição preservada."; return; }
      state.busy = true; submit.disabled = true; use.disabled = true; adjust.disabled=true;
      try {
        await ensureAcceptance(c,saved.history,saved.history.revisions.at(-1));
        saved.decision = await post(`/tme/cases/${c.case_id}/decision`, { audit_run_id: run?.audit_run_id || null, ...(reconciliation?{reconciliation_id:reconciliation.reconciliation_id}:{}), ...(scopedItemId?{tme_item_id:scopedItemId}:{}), max_points: Number(controls.max.value), final_points: Number(controls.final.value), feedback: controls.feedback.value, override_reason: controls.reason.value.trim() || null });
        saved.draft = {}; state.message = "Correção registrada."; if(!c.dynamic_context)c.status="DECIDED";else saved.loaded=false;
      } catch (_) { reveal(); error.textContent = "Não foi possível registrar a decisão. Confira a justificativa e tente novamente."; }
      finally { state.busy = false; submit.disabled = false; use.disabled = expected()===null; adjust.disabled=false; }
      if (saved.decision && state.current === c && state.view === "workspace") await renderCorrection();
    }, run ? "" : "secondary"); submit.disabled = state.busy; adjust.disabled=state.busy;
    saved.submitDecision=()=>{box.scrollIntoView({block:"center",behavior:"smooth"});return submit.click();};
    form.addEventListener("submit", event => { event.preventDefault(); submit.click(); }); form.append(scoreRow, extras, submit, error); box.appendChild(form); return box;
  }
  fullExam=window.ConfiaFullExam?.create({node,btn,api,post,show,openExam,openQuestion:openExamQuestion,legacy:newLegacyCase,setBusy:value=>{state.busy=value;}});
  if(document.body)document.body.dataset.tmeShell="modern";
  Home.HomeHeader();
  const bottomNav = document.querySelector("#home-bottom-nav");
  if (bottomNav) Home.MobileBottomNav(bottomNav, navigate);
  for (const item of document.querySelectorAll("#workspace-nav [data-view]")) item.addEventListener("click", () => navigate(item.dataset.view));
  window.addEventListener("message", event => {
    if (event.origin !== window.location.origin || event.data?.type !== "confia-notebook-context") return;
    if (event.data.context?.tmeRecognitionFinished && event.source === state.captureWindow && state.current?.source_mode === "DIGITAL_INK") {
      local(state.current).loaded = false;
      openCase(state.current.case_id).catch(showError);
    }
  });
  const toggle = document.querySelector("#sidebar-toggle"), sidebar = document.querySelector("#sidebar");
  const setSidebar = collapsed => {
    toggle.setAttribute("aria-expanded", String(!collapsed)); toggle.setAttribute("aria-label", collapsed ? "Expandir menu" : "Recolher menu"); toggle.textContent = collapsed ? "›" : "‹";
    sidebar.classList.toggle("collapsed", collapsed);
    try { window.localStorage.setItem("confia.correction.sidebar-collapsed", String(collapsed)); } catch (_) { /* Optional preference. */ }
  };
  toggle?.addEventListener("click", () => setSidebar(toggle.getAttribute("aria-expanded") === "true"));
  try { if (window.localStorage.getItem("confia.correction.sidebar-collapsed") === "true") setSidebar(true); } catch (_) { /* Default expanded. */ }
  (async () => {
    const label = document.querySelector("#session-label"), detail = document.querySelector("#session-detail"), logout = document.querySelector("#logout");
    try {
      const user = await api("/auth/me"); label.textContent = user.display_name || user.login; const homeSession = document.querySelector("#home-session"); if (homeSession) homeSession.textContent = user.display_name || user.login || "Avaliador ConfIA"; detail.textContent = "Sessão autenticada · Avaliador"; logout.hidden = false;
      logout.addEventListener("click", async () => { const response = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" }); if (response.ok) window.location.assign("/"); else detail.textContent = "Não foi possível encerrar a sessão."; });
    } catch (error) {
      const message = error.status === 404 ? "Demonstração local · atividades institucionais exigem sessão autenticada."
        : error.status === 401 ? "Sessão ausente ou expirada. Acesse a entrada do ConfIA para autenticar-se."
        : error.status === 403 ? "Este perfil não tem acesso à área do professor."
        : "Não foi possível consultar a sessão. Tente novamente mais tarde.";
      if (detail) detail.textContent = message;
      const homeSession = document.querySelector("#home-session"); if (homeSession) homeSession.textContent = message;
      const notice = document.querySelector("#platform-session-status");
      if (notice) { notice.textContent = message; notice.hidden = error.status === 404; }
    }
  })();
  currentURL="/tme"+(window.location.search||"");
  returnTo=window.history?.state?.origin||returnTo;
  window.history?.replaceState?.({tme:true,origin:returnTo},"",currentURL);
  restoreRoute();
})();
