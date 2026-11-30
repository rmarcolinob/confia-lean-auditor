/* Prova completa no desenho da demonstração V1: envio do PDF, processamento, revisão com
 * uma aba por questão, resumo de finalização e resultados. Fala com a API real
 * (/tme/exams e /tme/cases); nenhum dado desta tela é fixo. */
(function (root) {
  "use strict";
  const Home = root.ConfiaTmeHome, Views = root.ConfiaTmeViews, Workspace = root.ConfiaCorrectionWorkspace;
  const S = { exam: null, q: 0, tab: "transcript", zoom: 1, open: {}, editing: null, adjusting: null, reanalysing: false,
    cases: new Map(), problems: null, registry: [], statements: {}, capabilities: null, generation: 0 };
  let ctx = null, saveEl = null, solutionHost = null, analysisHost = null;

  const MESSAGES = {
    REASON_REQUIRED: "Informe o motivo para divergir da sugestão ConfIA.",
    POINTS_REQUIRED: "Informe a nota da questão.",
    ANALYSIS_STALE: "A análise é de uma transcrição anterior. Analise de novo antes de confirmar.",
    TRANSCRIPTION_NOT_ACCEPTED: "Confira a transcrição antes de confirmar.",
    REVIEW_CONFLICT: "A revisão mudou em outra sessão. A questão foi recarregada.",
    REVIEW_CONFIRMED: "Reabra a questão antes de alterar a revisão.",
    QUESTIONS_NOT_CONFIRMED: "Confirme todas as questões antes de finalizar a prova.",
    EXAM_FINALIZED: "A prova já foi finalizada.",
    EXAM_NOT_READY: "A prova ainda está em processamento.",
  };
  const STATE = { READY: ["pronta", "Pronta"], NEEDS_REVIEW: ["revisar", "Revisar"], REVIEWED: ["revisada", "Revisada"],
    CONFIRMED: ["confirmada", "Confirmada"], WAITING: ["revisar", "Aguardando"] };
  const GLYPH = { supported: "✓", refuted: "×", indeterminate: "?", missing: "–" };
  const STATUS = { supported: "Atendido", refuted: "Afirmação refutada", indeterminate: "Revisão necessária",
    missing: "Não identificado automaticamente" };
  const REASONS = ["Justificativa suficiente na solução", "Método alternativo válido", "Crédito parcial pelo raciocínio"];
  const ACCEPTANCE_NOTE = "Vinculação automática da revisão para análise ou decisão a pedido do avaliador; sem conferência humana obrigatória.";
  const MAX_PDF_BYTES = 50 * 1024 * 1024;

  // ---------- utilitários ----------
  function h(spec, attrs, ...kids) {
    const [tag, ...cls] = spec.split("."), n = document.createElement(tag || "div");
    if (cls.length) n.className = cls.join(" ");
    if (attrs instanceof Node || typeof attrs === "string" || Array.isArray(attrs)) { kids.unshift(attrs); attrs = null; }
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (k === "d") n.dataset.d = v;
      else if (k in n && k !== "list") n[k] = v; else n.setAttribute(k, v);
    }
    n.append(...kids.flat(Infinity).filter(k => k != null && k !== false));
    return n;
  }
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const fmt = v => v == null ? "—" : String(Number(v)).replace(".", ",");
  const num = v => v == null ? null : Number(v);
  const number = problemId => Number(/[QP](\d+)$/.exec(problemId || "")?.[1] || 0);
  const label = problemId => number(problemId) ? `Questão ${number(problemId)}` : problemId;
  const examTitle = problemId => {
    const m = /^(ITA|TME)(\d{4})(?:F(\d+))?/.exec(problemId || "");
    return m ? `${m[1] === "TME" ? "TME²" : m[1]} ${m[2]} — ${m[3] || (m[1] === "TME" ? 2 : 1)}ª fase` : "Prova";
  };
  const when = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : `${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} às ${d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`; };

  async function request(path, method = "GET", body) {
    let response;
    try {
      response = await fetch(path, { method, credentials: "same-origin", cache: "no-store",
        headers: body === undefined ? {} : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body) });
    } catch (_) { throw new Error("Sem conexão com o servidor. Verifique a rede e tente de novo."); }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      // Erro do servidor (5xx): nunca mostra o texto que veio na resposta.
      const detail = response.status >= 500 ? null : data?.detail;
      const text = response.status === 401 ? "A sessão terminou. Entre de novo para continuar."
        : MESSAGES[data?.error_code] || (typeof detail === "string" ? detail : null) || "Não foi possível concluir a ação. Tente novamente.";
      const error = new Error(text); error.status = response.status; error.code = data?.error_code; throw error;
    }
    return data;
  }
  async function enabled() {
    if (S.capabilities === null) { try { S.capabilities = await request("/tme/capabilities"); } catch (_) { S.capabilities = {}; } }
    return Boolean(S.capabilities.exam_flow && S.capabilities.exam_upload);
  }
  function toast(text, kind = "ok") {
    let host = document.querySelector("#demo-toasts");
    if (!host) { host = h("div", { id: "demo-toasts" }); host.setAttribute("aria-live", "polite"); document.body.append(host); }
    const t = h("div.demo-toast", h("span.demo-toast-dot"), text); t.dataset.kind = kind;
    host.append(t);
    setTimeout(() => t.classList.add("out"), kind === "error" ? 5200 : 2600); setTimeout(() => t.remove(), kind === "error" ? 5600 : 3000);
  }
  async function saving(promise) {
    if (saveEl) { saveEl.textContent = "Salvando…"; saveEl.dataset.s = "on"; }
    try { return await promise; }
    finally { if (saveEl) { saveEl.textContent = "Alterações salvas"; saveEl.dataset.s = "ok"; } }
  }
  const math = (spec, text) => { const n = h(spec); root.ConfiaRecognitionView.renderMathText(n, text); return n; };
  async function loadSupport() {
    if (S.problems) return;
    const [problems, registry] = await Promise.all([request("/tme/problems"),
      request("/static/problem-presentations/registry.json").catch(() => [])]);
    S.problems = problems; S.registry = Array.isArray(registry) ? registry : [];
  }
  function show(view, ...kids) {
    ctx.show(view, ...kids);
    const app = document.querySelector("#app");
    if (view === "workspace") app.dataset.examReview = "1"; else delete app.dataset.examReview;
  }

  // ---------- Nova correção: prova completa em PDF ----------
  async function newExam(context) {
    ctx = context;
    const box = Views.Page("Nova correção", "Envie o PDF com a prova completa. O ConfIA separa as questões e corrige todas de uma vez.");
    box.append(Views.Loading()); show("new", box);
    try { await loadSupport(); } catch (failure) { box.replaceChildren(box.heading, Views.ErrorState(failure.message, () => newExam(context))); return; }
    if (!ctx.isCurrent()) return;
    const tme = S.problems.filter(p => /^TME/.test(p.problem_id || p.id));
    const total = tme.reduce((sum, p) => sum + Number(p.max_score || 0), 0);
    const exams = [{ title: examTitle(tme[0]?.problem_id || tme[0]?.id), detail: `Prova completa · ${tme.length} problemas · ${total} pontos` }];
    let file = null, sending = false;
    const code = h("input", { type: "text", id: "exam-code", placeholder: "Ex.: PROVA-2026-0001", autocomplete: "off", maxLength: 80, oninput: validate });
    const value = h("span.demo-select-value", h("strong", exams[0].title), h("small", exams[0].detail));
    const list = h("ul.demo-options", { role: "listbox", hidden: true }, exams.map(e => h("li", { role: "option", "aria-selected": "true",
      onclick: () => { list.hidden = true; select.setAttribute("aria-expanded", "false"); } }, h("strong", e.title), h("small", e.detail))));
    const select = h("button.demo-select", { type: "button", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": `Prova: ${exams[0].title}`,
      onclick: () => { list.hidden = !list.hidden; select.setAttribute("aria-expanded", String(!list.hidden)); } }, value, Home.icon("chevron"));
    const input = h("input.sr-only", { type: "file", id: "exam-file", accept: "application/pdf,.pdf", "aria-label": "PDF da prova inteira",
      onchange: () => { if (input.files[0]) choose(input.files[0]); } });
    const zone = h("div.demo-drop", h("span.demo-drop-icon", Home.icon("document")), h("strong", "Arraste o PDF da prova para cá"),
      h("span", "Um único arquivo com todas as páginas digitalizadas, até 50 MB"),
      h("button.tme-button.secondary", { type: "button", onclick: () => input.click() }, "Selecionar PDF"), input);
    const card = h("div.demo-file", { hidden: true });
    const send = h("button.tme-button", { type: "button", disabled: true, onclick: upload }, "Enviar para correção");
    const error = h("p.field-error", { role: "alert" });
    function choose(picked) {
      error.textContent = "";
      if (picked.type !== "application/pdf" && !/\.pdf$/i.test(picked.name)) { error.textContent = "Escolha um arquivo PDF."; input.value = ""; return; }
      if (picked.size > MAX_PDF_BYTES) { error.textContent = "O PDF passa de 50 MB. Envie um arquivo menor."; input.value = ""; return; }
      if (!picked.size) { error.textContent = "O arquivo está vazio."; input.value = ""; return; }
      file = picked; zone.hidden = true; card.hidden = false;
      card.replaceChildren(h("span.demo-pdf", "PDF"), h("div", h("strong", picked.name), h("small", `${(picked.size / 1048576).toFixed(1).replace(".", ",")} MB · pronto para envio`)),
        h("button.tme-button.secondary", { type: "button", onclick: () => { if (sending) return; file = null; input.value = ""; zone.hidden = false; card.hidden = true; validate(); } }, "Trocar"));
      if (!code.value.trim()) code.value = picked.name.replace(/\.pdf$/i, "").toUpperCase().replace(/[^A-Z0-9._-]+/g, "-").slice(0, 80);
      validate();
    }
    function validate() { send.disabled = sending || !(code.value.trim() && file); }
    async function upload() {
      if (sending || !file || !code.value.trim()) return;   // clique duplo: um só envio
      sending = true; validate(); error.textContent = ""; send.textContent = "Enviando…";
      const bar = h("div.demo-upload", h("span"), h("small", "Enviando PDF…")); card.after(bar);
      const fill = bar.querySelector("span"); let done = false;
      (async () => { for (let i = 1; i <= 18 && !done; i++) { fill.style.width = `${i * 5}%`; await sleep(70); } })();
      try {
        const exam = await root.ConfiaExamUpload.upload(code.value.trim(), file);
        done = true; fill.style.width = "100%";
        sending = false; await ctx.navigate("processing", { exam_id: exam.exam_id });
      } catch (failure) {
        done = true; bar.remove(); sending = false; send.textContent = "Enviar para correção"; validate();
        error.textContent = failure.message || "Não foi possível enviar o PDF. Tente novamente.";
      }
    }
    zone.addEventListener("dragover", e => { e.preventDefault(); zone.classList.add("over"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("over"));
    zone.addEventListener("drop", e => { e.preventDefault(); zone.classList.remove("over"); if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0]); });
    box.replaceChildren(box.heading, h("form.tme-new-form.demo-new", { onsubmit: e => e.preventDefault(), noValidate: true },
      h("div.demo-fields", h("label", "Código da prova", code), h("div.demo-field", h("span.demo-label", "Prova"), h("div.demo-select-wrap", select, list))),
      h("p.muted", "Use um código pseudônimo; não informe o nome do participante."),
      h("h2", "Arquivo da prova"), zone, card, error, h("div.actions", send)),
      h("p.demo-alt", h("button.demo-mini.ghost", { type: "button", onclick: () => ctx.legacyNew() }, "Corrigir uma questão avulsa, por foto ou caderno digital")));
  }

  // ---------- Processamento ----------
  const CHIP = { NO_PAGES: "Sem páginas", RECEIVED: "Na fila", TRANSCRIBED: "Transcrita", ANALYZED: "Analisada", ANALYSIS_FAILED: "Revisar" };
  async function processing(context, examId) {
    ctx = context;
    const box = Views.Page("Processando a prova", "Pode sair desta tela: a correção continua e fica disponível na fila.");
    const steps = h("ol.demo-steps", { "aria-label": "Etapas do processamento" }), pages = h("div.demo-thumbs"),
      chips = h("div.demo-qchips", { role: "list", "aria-label": "Questões montadas" }), ready = h("div.demo-ready", { hidden: true, role: "status" });
    box.append(h("div.demo-proc", h("section.tme-panel", h("h2", "Etapas"), steps, chips), h("section.tme-panel", h("h2", "Páginas identificadas"), pages)), ready);
    show("new", box);   // mesma moldura de "Nova correção": o cabeçalho continua na tela
    const path = `/tme/exams/${encodeURIComponent(examId)}`;
    for (;;) {
      let s;
      try { s = await request(`${path}/processing`); }
      catch (failure) { if (ctx.isCurrent()) box.replaceChildren(box.heading, Views.ErrorState(failure.message, () => processing(context, examId))); return; }
      if (!ctx.isCurrent()) return;
      // Atribuição manual de páginas e falha têm tela própria.
      if (s.status === "PAGE_REVIEW" || s.status === "FAILED") return ctx.legacyProcessing(examId);
      const stages = s.stages.filter(t => t.key !== "done");
      // Criadas uma vez: recriar a lista a cada consulta reiniciava a animação do spinner.
      if (!steps.children.length) steps.append(...stages.map(t => { const li = h("li", h("span.demo-step-mark"), t.label); li.dataset.state = "todo"; return li; }));
      [...steps.children].forEach((li, i) => {
        const state = stages[i]?.state === "done" ? "done" : stages[i]?.state === "now" ? "now" : "";
        if (li.className !== state) { li.className = state; li.dataset.state = state || "todo"; }
        if (state === "now") li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      });
      while (pages.children.length < (s.page_count || 0)) {
        const n = pages.children.length + 1;
        pages.append(h("figure.demo-thumb", h("img", { alt: `Página ${n}`, loading: "lazy" }), h("figcaption", String(n)), h("div.demo-tags")));
      }
      for (const page of s.pages) {
        const fig = pages.children[page.page_index]; if (!fig) continue;
        const img = fig.querySelector("img"); if (!img.getAttribute("src")) img.src = page.image_url;
        const tags = fig.querySelector(".demo-tags");
        if (page.problem_id && !tags.children.length) { tags.append(h("span", `Q${number(page.problem_id)}`)); fig.classList.add("found"); }
      }
      const states = new Map(s.questions.map(q => [q.problem_id, q.state])), reading = s.stages.findIndex(t => t.key === "ocr");
      const started = s.stages.slice(reading).some(t => t.state !== "todo");
      if (chips.children.length !== s.problems.length) chips.replaceChildren(...s.problems.map(p => h("div.demo-qchip", { role: "listitem" }, h("strong", p.label), h("span", "Aguardando"))));
      s.problems.forEach((p, i) => {
        const text = CHIP[states.get(p.problem_id)] || (started ? "Na fila" : "Aguardando"), chip = chips.children[i];
        if (chip.dataset.state !== text) { chip.querySelector("span").textContent = text; chip.dataset.state = text; }
      });
      if (s.status !== "PROCESSING") break;
      await sleep(1200);
      if (!ctx.isCurrent()) return;
    }
    let exam;
    try { exam = await request(path); } catch (failure) { toast(failure.message, "error"); return; }
    if (!ctx.isCurrent()) return;
    const attention = exam.questions.filter(q => q.review_state === "NEEDS_REVIEW").length;
    const total = exam.suggested_total == null ? "sugestão incompleta" : `Sugestão ConfIA: ${fmt(exam.suggested_total)} / ${fmt(exam.max_total)}`;
    ready.hidden = false;
    ready.replaceChildren(Home.icon("check"), h("div", h("strong", exam.status === "FINALIZED" ? "Prova finalizada" : "Prova pronta para revisão"),
      h("span", `${total} · ${attention ? `${attention} de ${exam.question_count} questões pedem sua atenção` : "nenhuma questão com pendência"}`)),
      h("button.tme-button", { type: "button", onclick: () => ctx.navigate(exam.status === "FINALIZED" ? "results" : "review", { exam_id: exam.exam_id }) },
        exam.status === "FINALIZED" ? "Ver resultado" : "Revisar prova"));
  }

  // ---------- Revisão: dados ----------
  const question = () => S.exam.questions[S.q];
  const locked = q => S.exam.status === "FINALIZED" || q.review_state === "CONFIRMED";
  async function loadExam(examId) { S.exam = await request(`/tme/exams/${encodeURIComponent(examId)}`); return S.exam; }
  async function loadCase(q, force = false) {
    if (!force && S.cases.has(q.case_id)) return S.cases.get(q.case_id);
    const base = `/tme/cases/${q.case_id}`, data = { manifest: null, history: null, audits: [] };
    if (!q.no_answer) {
      const [manifest, summaries, audits] = await Promise.all([request(`${base}/scan-manifest`).catch(() => null),
        request(`${base}/transcriptions`).catch(() => []), request(`${base}/audits`).catch(() => [])]);
      data.manifest = manifest; data.audits = audits;
      data.history = summaries.length ? await request(`${base}/transcriptions/${summaries[0].transcription.transcription_id}`).catch(() => null) : null;
    }
    S.cases.set(q.case_id, data); return data;
  }
  const caseData = q => S.cases.get(q.case_id) || { manifest: null, history: null, audits: [] };
  const auditResult = q => { const runs = caseData(q).audits; return (runs.find(r => r.audit_run_id === q.audit_run_id) || {}).result || null; };
  const pagesOf = q => (caseData(q).manifest?.pages || []).map(p => {
    const sheet = /^exam-page:(\d+)$/.exec(p.page_id || "");
    return { index: p.index, sheet: sheet ? Number(sheet[1]) + 1 : p.index + 1, src: `/tme/cases/${q.case_id}/originals/${p.index}` };
  });
  // Texto da leitura por página: os segmentos de uma página viram um bloco, como no editor por página.
  function reading(q) {
    const latest = caseData(q).history?.revisions.at(-1); if (!latest) return null;
    const pages = new Map();
    for (const seg of latest.segments.slice().sort((a, b) => a.page_index - b.page_index || a.order - b.order)) {
      pages.set(seg.page_index, [...(pages.get(seg.page_index) || []), seg.text || ""]);
    }
    return { revision: latest.revision_number, pages: [...pages].map(([index, texts]) => ({ index, lines: texts.join("\n").split("\n") })) };
  }
  // Itens da pauta: critérios livres somam; num grupo de caminhos alternativos vale um só, o de mais pontos.
  function rubric(q) {
    const rows = auditResult(q)?.rubric_assessment?.items || [], order = new Map(rows.map((r, i) => [r, i])), items = new Map();
    for (const r of rows) if (r.item) items.set(r.item, [...(items.get(r.item) || []), r]);
    const sum = (list, key) => list.reduce((s, r) => s + Number(r[key] || 0), 0);
    return [...items].map(([id, list]) => {
      const shown = list.filter(r => !r.group), groups = new Map();
      let max = sum(shown, "max_points");
      for (const r of list.filter(r => r.group)) {
        const paths = groups.get(r.group) || groups.set(r.group, new Map()).get(r.group);
        paths.set(r.path, [...(paths.get(r.path) || []), r]);
      }
      for (const paths of groups.values()) {
        const all = [...paths.values()];
        max += Math.max(...all.map(p => sum(p, "max_points")));
        shown.push(...all.reduce((best, p) => sum(p, "points") > sum(best, "points") ? p : best));
      }
      shown.sort((a, b) => order.get(a) - order.get(b));
      return { id, max, points: sum(list, "points"), criteria: shown };
    });
  }
  const adjustmentOf = (q, itemId) => (q.review?.item_adjustments || []).find(a => a.item_id === itemId) || null;
  const needsReview = (q, itemId) => (auditResult(q)?.items_needing_review || []).includes(itemId) && !adjustmentOf(q, itemId);

  async function saveReview(q, changes) {
    const review = q.review || {};
    const draft = await request(`/tme/cases/${q.case_id}/review`, "PUT", {
      version: review.version || 0, item_adjustments: review.item_adjustments || [], final_points: review.final_points ?? null,
      feedback: review.feedback || "", override_reason: review.override_reason || null, ...changes });
    q.review = draft.review || { ...review, ...changes, version: (review.version || 0) + 1 };
    return q.review;
  }
  async function refresh(force = true) {
    const current = question().case_id;
    await loadExam(S.exam.exam_id);
    S.q = Math.max(0, S.exam.questions.findIndex(q => q.case_id === current));
    if (force) await loadCase(question(), true);
  }
  async function guarded(operation) {
    try { await saving(operation()); return true; }
    catch (failure) {
      toast(failure.message, "error");
      if (failure.code === "REVIEW_CONFLICT") { await refresh().catch(() => null); render(); }
      return false;
    }
  }

  // ---------- Revisão: tela ----------
  function header() {
    const exam = S.exam;
    saveEl = h("span.demo-save", "Alterações salvas");
    const nav = h("nav.demo-tabs", { "aria-label": "Questões da prova" }, exam.questions.map((x, i) => {
      const [state, word] = STATE[x.review_state] || STATE.WAITING, score = x.current_points == null ? "sem nota" : `${fmt(x.current_points)} / ${fmt(x.max_points)}`;
      const b = h("button", { type: "button", onclick: () => goTo(i), "aria-label": `${label(x.problem_id)} · ${score} · ${word}` },
        h("strong", label(x.problem_id)), h("span", score), h("i.demo-dot"), h("em", word));
      b.dataset.state = state; if (i === S.q) b.setAttribute("aria-current", "step"); return b;
    }));
    const pagesText = exam.page_count ? `${exam.page_count} páginas · ` : "";
    return h("header.demo-head", h("div.demo-head-line",
      h("button.secondary.workspace-back", { type: "button", "aria-label": "Voltar para a fila", onclick: () => ctx.navigate("cases") }, Home.icon("back")),
      h("h1", `Prova ${exam.exam_code}`), h("span.demo-pill", examTitle(exam.questions[0]?.problem_id)),
      h("span.demo-head-meta", `${pagesText}${exam.confirmed_count} de ${exam.question_count} questões confirmadas`), saveEl,
      h("div.demo-total", h("small", "Nota da prova"), h("strong", exam.current_total == null ? "—" : `${fmt(exam.current_total)} / ${fmt(exam.max_total)}`))), nav);
  }
  function statement(q) {
    const saved = S.statements[q.problem_id] ||= {};
    const problem = S.problems.find(p => (p.problem_id || p.id) === q.problem_id);
    return problem ? Workspace.ProblemStatement(problem, saved, S.registry) : h("section.problem-statement", h("h2", "Enunciado"), h("p.muted", "Enunciado indisponível."));
  }
  function originalView(q) {
    const pages = pagesOf(q);
    if (!pages.length) return h("div.demo-pages", h("p.muted", q.no_answer ? "Nenhuma página da prova foi atribuída a esta questão." : "Original indisponível."));
    return h("div.demo-pages", { style: `--zoom:${S.zoom}` }, pages.map(p => h("div.demo-page", h("img", { src: p.src, alt: `Página ${p.sheet} do manuscrito` }))));
  }
  function transcriptView(q) {
    const doc = h("div.demo-doc"), read = reading(q), editable = !locked(q) && !S.reanalysing;
    if (!read) { doc.append(h("p.muted", q.no_answer ? "Nenhuma página da prova foi atribuída a esta questão." : "Transcrição indisponível.")); return doc; }
    const sheets = pagesOf(q);
    read.pages.forEach((page, pi) => {
      if (read.pages.length > 1) doc.append(h("p.demo-page-mark", `Página ${sheets.find(s => s.index === page.index)?.sheet ?? page.index + 1}`));
      page.lines.forEach((line, li) => {
        if (!line.trim()) return;
        const key = `${pi}:${li}`, marker = /^\s*[[(]([a-d])[\])]\s*$/i.exec(line);
        if (S.editing === key && editable) {
          const field = h("input", { type: "text", value: line, spellcheck: false, "aria-label": "Leitura da linha", maxLength: 2000 });
          const save = () => correctReading(q, pi, li, field.value);
          field.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); save(); } if (e.key === "Escape") { S.editing = null; renderSolution(); } });
          doc.append(h("div.demo-line.editing", field, h("div.demo-line-actions",
            h("button.tme-button.secondary", { type: "button", onclick: () => { S.editing = null; renderSolution(); } }, "Cancelar"),
            h("button.tme-button", { type: "button", onclick: save }, "Salvar e reanalisar"))));
          requestAnimationFrame(() => { field.focus(); field.setSelectionRange(field.value.length, field.value.length); });
          return;
        }
        const row = marker ? h("h3", `(${marker[1].toLowerCase()})`) : math("div.demo-line", line);
        if (editable) {
          row.classList.add("editable");
          row.append(h("button.demo-mini", { type: "button", onclick: () => { S.editing = key; renderSolution(); } }, "Corrigir leitura"));
        }
        doc.append(row);
      });
    });
    if (read.revision > 1) doc.append(h("p.demo-page-mark", `Leitura corrigida pelo avaliador · revisão ${read.revision}`));
    return doc;
  }
  function renderSolution() {
    if (!solutionHost) return;
    const q = question(), body = h("div.demo-viewer"); body.dataset.tab = S.tab;
    if (S.tab !== "transcript") body.append(originalView(q));
    if (S.tab !== "original") body.append(transcriptView(q));
    const tabs = h("div.solution-tabs", { role: "tablist" }, [["original", "Original"], ["transcript", "Transcrição"], ["compare", "Comparar"]].map(([id, text]) => {
      const b = h("button.secondary", { type: "button", role: "tab", onclick: () => { S.tab = id; S.editing = null; renderSolution(); } }, text);
      b.setAttribute("aria-selected", String(S.tab === id)); return b;
    }));
    const sheets = pagesOf(q).map(p => p.sheet);
    const tools = h("div.demo-tools", { hidden: S.tab === "transcript" || !sheets.length },
      h("button.secondary", { type: "button", "aria-label": "Reduzir", onclick: () => { S.zoom = Math.max(1, S.zoom - .25); renderSolution(); } }, "−"),
      h("span", `${Math.round(S.zoom * 100)}%`),
      h("button.secondary", { type: "button", "aria-label": "Ampliar", onclick: () => { S.zoom = Math.min(2, S.zoom + .25); renderSolution(); } }, "+"),
      h("small", `${sheets.length > 1 ? "Páginas" : "Página"} ${sheets.join(" e ")}${S.exam.page_count ? ` de ${S.exam.page_count}` : ""}`));
    solutionHost.replaceChildren(h("header.pane-header.demo-solution-head", h("h2", "Solução do participante"), tabs, tools), body);
  }
  function criterion(q, row, itemId) {
    const status = row.mathematical_status === "supported" ? "supported" : row.mathematical_status === "refuted" ? "refuted"
      : (row.needs_review || needsReview(q, itemId)) ? "indeterminate" : "missing";
    const box = h("div.criterion-evidence.demo-crit"); box.dataset.mathematicalStatus = status;
    box.append(h("p.demo-crit-title", h("span.demo-glyph", GLYPH[status]), h("span", (row.description || "Critério").replace(/^\s*\([a-d]\)\s*/i, "")), h("b", `${fmt(row.points)} / ${fmt(row.max_points)}`)));
    box.append(h("p.demo-crit-state", STATUS[status]));
    if (row.evidence && status !== "missing") box.append(h("blockquote.evidence-quote", String(row.evidence).trim()));
    if (row.verification_status === "verified_by_lean") box.append(h("p.formal-status", "Verificação formal com Lean: confirmada"));
    return box;
  }
  function adjuster(q, item) {
    const adjusted = adjustmentOf(q, item.id), current = num(adjusted?.points) ?? item.points;
    let value = current;
    const display = h("strong", `${fmt(value)} / ${fmt(item.max)}`);
    const reason = h("textarea", { rows: 2, placeholder: "Motivo do ajuste", maxLength: 300, "aria-label": "Motivo do ajuste" });
    const apply = h("button.tme-button", { type: "button", disabled: true, onclick: async () => {
      apply.disabled = true; apply.textContent = "Aplicando…";
      const others = (q.review?.item_adjustments || []).filter(a => a.item_id !== item.id);
      const ok = await guarded(() => saveReview(q, { item_adjustments: [...others, { item_id: item.id, points: String(value), reason: reason.value.trim() }] }));
      if (ok) { S.open[`${q.case_id}.${item.id}`] = true; S.adjusting = null; await refresh(false); render(); toast(`Item (${item.id}) ajustado para ${fmt(value)} pontos.`); }
      else { apply.textContent = "Aplicar ajuste"; sync(); }
    } }, "Aplicar ajuste");
    const sync = () => { display.textContent = `${fmt(value)} / ${fmt(item.max)}`; apply.disabled = value === current || !reason.value.trim(); };
    reason.addEventListener("input", sync);
    return h("div.demo-adjust",
      h("div.demo-stepper", h("button.secondary", { type: "button", "aria-label": "Tirar um ponto", onclick: () => { value = Math.max(0, value - 1); sync(); } }, "−"), display,
        h("button.secondary", { type: "button", "aria-label": "Dar um ponto", onclick: () => { value = Math.min(item.max, value + 1); sync(); } }, "+")),
      h("div.demo-chips", REASONS.map(text => h("button.secondary", { type: "button", onclick: () => { reason.value = text; sync(); } }, text))), reason,
      h("div.demo-line-actions", h("button.tme-button.secondary", { type: "button", onclick: () => { S.adjusting = null; renderAnalysis(); } }, "Cancelar"), apply));
  }
  function itemRow(q, item) {
    const key = `${q.case_id}.${item.id}`, adjusted = adjustmentOf(q, item.id), attention = needsReview(q, item.id);
    const points = num(adjusted?.points) ?? item.points;
    const open = S.open[key] ?? (attention || S.adjusting === key || item.criteria.some(c => c.mathematical_status === "refuted"));
    const row = h("details.audit-criterion.demo-item", { open, ontoggle: () => { S.open[key] = row.open; } });
    row.dataset.atencao = String(attention);
    row.append(h("summary", h("span", `Item (${item.id})`), attention ? h("span.demo-tag", "Revisar") : adjusted ? h("span.demo-tag.ok", "Ajustado") : null,
      h("b", `${fmt(points)} / ${fmt(item.max)}`)));
    item.criteria.forEach(c => row.append(criterion(q, c, item.id)));
    if (adjusted) row.append(h("p.demo-reason", `Ajuste do avaliador: ${adjusted.reason}`));
    if (!locked(q)) {
      row.append(S.adjusting === key ? adjuster(q, item)
        : h("button.demo-mini", { type: "button", onclick: () => { S.adjusting = key; S.open[key] = true; renderAnalysis(); } }, adjusted ? "Alterar o ajuste deste item" : "Ajustar pontos deste item"));
    }
    return row;
  }
  // Sem itens de pauta ou sem sugestão: o avaliador informa a nota da questão.
  function manualGrade(q) {
    const review = q.review || {};
    const points = h("input", { type: "number", min: "0", max: String(q.max_points ?? 1000), step: "0.5", value: review.final_points ?? "", "aria-label": "Nota da questão", disabled: locked(q) });
    const reason = h("textarea", { rows: 2, placeholder: "Motivo da nota", maxLength: 2000, "aria-label": "Motivo da nota", disabled: locked(q) }); reason.value = review.override_reason || "";
    const apply = h("button.tme-button", { type: "button", disabled: locked(q), onclick: async () => {
      if (points.value === "" || Number(points.value) < 0 || Number(points.value) > Number(q.max_points ?? 1000)) { toast(`Informe uma nota de 0 a ${fmt(q.max_points)}.`, "error"); return; }
      // O motivo só é obrigatório quando a nota diverge de uma sugestão que existe.
      if (q.suggested_points != null && Number(points.value) !== Number(q.suggested_points) && !reason.value.trim()) { toast(MESSAGES.REASON_REQUIRED, "error"); return; }
      apply.disabled = true;
      if (await guarded(() => saveReview(q, { final_points: points.value, override_reason: reason.value.trim() || null }))) { toast(`${label(q.problem_id)}: nota ${fmt(points.value)}.`); await refresh(false); render(); }
      else apply.disabled = false;
    } }, "Aplicar nota");
    return h("div.demo-adjust", h("label.demo-manual", h("span", `Nota da questão (0 a ${fmt(q.max_points)})`), points), reason, apply);
  }
  function renderAnalysis() {
    if (!analysisHost) return;
    const q = question(), items = rubric(q), provisional = q.pending.length > 0;
    const body = h("div.demo-analysis-body", S.reanalysing
      ? h("div.processing-state.demo-reanalysis", h("p.message", "Reanalisando a questão com a nova leitura…"), h("div.skeleton-lines", h("span"), h("span"), h("span")))
      : [h("section.review-outcome", h("span.quiet-label", "Sugestão ConfIA"),
          h("p.review-score", q.suggested_points == null ? "Não determinada" : `${fmt(q.suggested_points)} / ${fmt(q.max_points)}`),
          h("p.review-verdict", q.no_answer ? "Questão sem páginas na prova" : provisional ? "Sugestão provisória — revisão necessária" : "Análise concluída")),
        q.pending.map(text => h("p.demo-alert", Home.icon("alert"), text)),
        items.length ? h("section.dense-criteria", h("h3", "Critérios da pauta"), items.map(i => itemRow(q, i))) : null,
        (!items.length || q.suggested_points == null || q.review?.final_points != null) ? h("section.dense-criteria", h("h3", "Nota do avaliador"), manualGrade(q)) : null]);
    analysisHost.replaceChildren(h("section.analysis-panel", h("header.pane-header", h("h2", "ANÁLISE CONFIA")), body));
  }
  async function correctReading(q, pageIndex, lineIndex, text) {
    const value = text.trim(), read = reading(q), data = caseData(q);
    if (!value) { toast("A linha não pode ficar vazia.", "error"); return; }
    if (read.pages[pageIndex].lines[lineIndex] === value) { S.editing = null; renderSolution(); return; }
    read.pages[pageIndex].lines[lineIndex] = value;
    const before = q.suggested_points, base = `/tme/cases/${q.case_id}`, tid = data.history.transcription.transcription_id;
    S.editing = null; S.reanalysing = true; renderSolution(); renderAnalysis();
    let failed = null;
    try {
      await saving((async () => {
        await request(`${base}/transcriptions/${tid}/revisions`, "POST", { based_on_revision_number: read.revision, reviewer_identity_verified: false,
          change_type: "reading_correction", status: "NEEDS_REVIEW",
          segments: read.pages.map(p => ({ segment_id: `tme-page:${p.index}`, page_index: p.index, order: 0, kind: "text", text: p.lines.join("\n").trim() })) });
        const newest = (await request(`${base}/transcriptions/${tid}`)).revisions.at(-1);
        const receipt = await request(`${base}/transcriptions/${tid}/accept`, "POST", { revision_number: newest.revision_number, reviewer_identity_verified: false, acceptance_note: ACCEPTANCE_NOTE });
        const run = await request(`${base}/audits`, "POST", { transcription_id: tid, revision_number: newest.revision_number, acceptance_id: receipt.acceptance.acceptance_id });
        if (run.status !== "COMPLETED") throw new Error("A leitura foi salva, mas a análise não terminou. Tente analisar de novo.");
      })());
    } catch (failure) { failed = failure; }
    S.reanalysing = false;
    await refresh().catch(() => null); render();
    if (failed) toast(failed.message, "error");
    else toast(`${label(q.problem_id)} reanalisada: sugestão de ${fmt(before)} para ${fmt(question().suggested_points)}.`);
  }
  function decisionBar() {
    const q = question(), exam = S.exam, done = q.review_state === "CONFIRMED", finalized = exam.status === "FINALIZED";
    const next = exam.questions.find((x, i) => i > S.q && x.review_state !== "CONFIRMED") || exam.questions.find((x, i) => i !== S.q && x.review_state !== "CONFIRMED");
    const confirm = h("button.tme-button", { type: "button", disabled: done || finalized, onclick: async () => {
      confirm.disabled = true; confirm.textContent = "Confirmando…";
      const ok = await guarded(async () => {
        const data = caseData(q), latest = data.history?.revisions.at(-1);
        if (latest && !data.history.acceptances.some(a => a.revision_number === latest.revision_number)) {
          const receipt = await request(`/tme/cases/${q.case_id}/transcriptions/${data.history.transcription.transcription_id}/accept`, "POST",
            { revision_number: latest.revision_number, reviewer_identity_verified: false, acceptance_note: ACCEPTANCE_NOTE });
          data.history.acceptances.push(receipt.acceptance);
        }
        const review = await saveReview(q, {});
        await request(`/tme/cases/${q.case_id}/review/confirm`, "POST", { version: review.version });
      });
      if (!ok) { await refresh(false).catch(() => null); render(); return; }
      await refresh(false);
      toast(`${label(q.problem_id)} confirmada com ${fmt(question().current_points)} pontos.`);
      if (next) goTo(exam.questions.findIndex(x => x.case_id === next.case_id)); else { render(); openFinalize(); }
    } }, done ? "Questão confirmada" : next ? "Confirmar e avançar" : "Confirmar e revisar a prova");
    const reopen = done && !finalized ? h("button.demo-mini", { type: "button", onclick: async () => {
      if (await guarded(() => request(`/tme/cases/${q.case_id}/review/reopen`, "POST", { version: q.review.version }))) { await refresh(false); render(); toast(`${label(q.problem_id)} reaberta.`); }
    } }, "Reabrir questão") : null;
    const all = exam.confirmed_count === exam.question_count && exam.question_count > 0;
    const finalize = h("button.tme-button.secondary", { type: "button", disabled: finalized, "aria-disabled": String(!all),
      onclick: () => all ? openFinalize() : toast(MESSAGES.QUESTIONS_NOT_CONFIRMED, "error") }, "Finalizar correção");
    return h("section.demo-decision", { "aria-label": "Decisão da questão" },
      h("div", h("small", `${label(q.problem_id)} · sugestão`), h("strong", q.suggested_points == null ? "—" : `${fmt(q.suggested_points)} / ${fmt(q.max_points)}`)),
      h("div", h("small", "Sua nota"), h("strong", q.current_points == null ? "—" : `${fmt(q.current_points)} / ${fmt(q.max_points)}`)),
      h("span.demo-spacer"), reopen, finalize, confirm);
  }
  function render() {
    const q = question();
    ctx.route("review", { exam_id: S.exam.exam_id, q: String(S.q + 1) });
    solutionHost = h("section.solution-panel.card.demo-solution", { id: "solution-pane" }); analysisHost = h("aside.analysis-column", { id: "analysis-pane" });
    const layout = h("div.correction-workspace.demo-layout", solutionHost, h("div.pane-splitter"), analysisHost);
    const text = statement(q), bar = decisionBar();
    show("workspace", header(), h("div.demo-main", text, layout, bar));
    renderSolution(); renderAnalysis(); text.updateStatementLayout?.();
    const fit = () => { const top = layout.getBoundingClientRect().top + window.scrollY; layout.style.setProperty("--panes", `${Math.max(360, window.innerHeight - top - bar.offsetHeight - 22)}px`); };
    fit(); requestAnimationFrame(fit);
  }
  async function goTo(index) {
    const generation = ++S.generation;
    S.q = index; S.editing = null; S.adjusting = null; S.zoom = 1;
    if (!S.cases.has(question().case_id)) await loadCase(question()).catch(() => null);
    if (generation === S.generation && ctx.isCurrent()) render();
  }
  async function review(context, examId, wanted) {
    ctx = context;
    show("workspace", h("div.demo-main", Views.Loading()));
    try {
      await Promise.all([loadSupport(), loadExam(examId)]);
      if (!ctx.isCurrent()) return;
      if (S.exam.status === "FINALIZED") return ctx.navigate("results", { exam_id: examId });
      if (S.exam.status !== "OPEN") return ctx.navigate("processing", { exam_id: examId });
      S.cases.clear(); S.open = {}; S.editing = null; S.adjusting = null; S.reanalysing = false; S.tab = "transcript";
      // Carrega tudo de uma vez: trocar de aba não espera a rede.
      await Promise.all(S.exam.questions.map(q => loadCase(q).catch(() => null)));
    } catch (failure) {
      if (ctx.isCurrent()) show("workspace", h("div.demo-main", Views.ErrorState(failure.message, () => review(context, examId, wanted))));
      return;
    }
    if (!ctx.isCurrent()) return;
    const asked = Number(wanted) - 1, firstOpen = S.exam.questions.findIndex(q => q.review_state !== "CONFIRMED");
    S.q = asked >= 0 && asked < S.exam.questions.length ? asked : Math.max(0, firstOpen);
    render();
  }

  // ---------- Finalização e resultados ----------
  function openFinalize() {
    const exam = S.exam;
    const rows = exam.questions.map(q => {
      const start = q.first_suggested_points ?? q.suggested_points;
      const diff = q.current_points != null && start != null ? Number(q.current_points) - Number(start) : 0;
      return h("tr", h("td", label(q.problem_id)), h("td.num", fmt(start)), h("td.num", h("strong", fmt(q.current_points))),
        h("td.num", diff ? h("span.demo-diff", `${diff > 0 ? "+" : ""}${fmt(diff)}`) : "—"));
    });
    const total = exam.current_total != null && exam.initial_suggested_total != null ? Number(exam.current_total) - Number(exam.initial_suggested_total) : 0;
    const error = h("p.field-error", { role: "alert" });
    const cancel = h("button.tme-button.secondary", { type: "button", onclick: () => modal.remove() }, "Continuar revisando");
    const confirm = h("button.tme-button", { type: "button", onclick: async () => {
      confirm.disabled = true; cancel.disabled = true; confirm.textContent = "Registrando correção…"; error.textContent = "";
      try {
        await request(`/tme/exams/${encodeURIComponent(exam.exam_id)}/finalize`, "POST", {});
        modal.remove(); await ctx.navigate("results", { exam_id: exam.exam_id, fresh: "1" });
      } catch (failure) { error.textContent = failure.message; confirm.disabled = false; cancel.disabled = false; confirm.textContent = "Finalizar correção"; }
    } }, "Finalizar correção");
    const modal = h("div.demo-modal", h("section", { role: "dialog", "aria-modal": "true", "aria-label": "Finalizar correção" },
      h("h2", "Finalizar a correção desta prova?"), h("p", "A nota final é a sua decisão. O ConfIA guarda a sugestão original e cada ajuste feito."),
      h("table", h("thead", h("tr", h("th", "Questão"), h("th.num", "Sugestão"), h("th.num", "Final"), h("th.num", "Ajuste"))), h("tbody", rows),
        h("tfoot", h("tr", h("td", "Total da prova"), h("td.num", fmt(exam.initial_suggested_total)), h("td.num", h("strong", `${fmt(exam.current_total)} / ${fmt(exam.max_total)}`)),
          h("td.num", total ? `${total > 0 ? "+" : ""}${fmt(total)}` : "—")))),
      error, h("div.actions", cancel, confirm)));
    modal.addEventListener("keydown", e => { if (e.key === "Escape" && !cancel.disabled) modal.remove(); });
    document.body.append(modal); confirm.focus();
  }
  function changes(exam) {
    const list = [];
    for (const q of exam.questions) {
      if (q.reading_changed) list.push({ where: label(q.problem_id), text: "Leitura corrigida e questão reanalisada", from: q.first_suggested_points, to: q.suggested_points });
    }
    for (const a of exam.adjustments) {
      list.push({ where: a.item_id ? `${label(a.problem_id)}, item (${a.item_id})` : label(a.problem_id), text: a.reason || "Nota ajustada pelo avaliador", from: a.from, to: a.to });
    }
    return list;
  }
  function resultCard(exam, fresh) {
    const log = changes(exam), base = exam.initial_suggested_total;
    const bars = exam.questions.map(q => {
      const max = Number(q.max_points) || 1, start = Number(q.first_suggested_points ?? q.suggested_points ?? 0), end = Number(q.current_points ?? 0);
      return h("div.demo-bar", h("strong", label(q.problem_id)),
        h("div.demo-track", h("span.fin", { style: `width:${Math.min(100, end / max * 100)}%` }), h("span.sug", { style: `width:${Math.min(100, Math.min(start, end) / max * 100)}%` })),
        h("b", `${fmt(q.current_points)} / ${fmt(q.max_points)}`));
    });
    return h("section.tme-panel.demo-result",
      h("header", h("div", h("small", fresh ? "Correção finalizada agora" : `Correção finalizada em ${when(exam.finalized_at)}`), h("h2", `Prova ${exam.exam_code}`),
          h("span.muted", `${examTitle(exam.questions[0]?.problem_id)} · ${exam.question_count} questões${exam.page_count ? ` · ${exam.page_count} páginas` : ""}`)),
        h("div.demo-score", h("strong", fmt(exam.current_total)), h("span", `/ ${fmt(exam.max_total)}`), h("small", `Sugestão ConfIA: ${fmt(base)}`))),
      h("p.demo-legend", h("i.sug"), "Sugestão ConfIA", h("i.fin"), "Acréscimo do avaliador"), h("div.demo-bars", bars),
      h("h3", log.length ? `Ajustes do avaliador (${log.length})` : "Sem ajustes do avaliador"),
      log.length ? h("ul.demo-log", log.map(a => h("li", h("strong", a.where), h("span", a.text), h("b", a.from == null ? fmt(a.to) : `${fmt(a.from)} → ${fmt(a.to)}`)))) : null);
  }
  async function results(context, examId, fresh) {
    ctx = context;
    const box = Views.Page("Resultados", "Provas corrigidas e o que mudou entre a sugestão do ConfIA e a nota final.");
    const body = h("div.tme-page-content", Views.Loading()); box.append(body); show("results", box);
    let summary, finalized, exam = null;
    try {
      [summary, finalized] = await Promise.all([request("/tme/home-summary?period=all"), request("/tme/exams/finalized")]);
      const chosen = examId || finalized[0]?.exam_id;
      if (chosen) exam = await request(`/tme/exams/${encodeURIComponent(chosen)}`);
    } catch (failure) { if (ctx.isCurrent()) body.replaceChildren(Views.ErrorState(failure.message, () => results(context, examId, fresh))); return; }
    if (!ctx.isCurrent()) return;
    const blocks = [Home.OverviewMetrics(summary.counts, "all", null)];
    if (exam && exam.status === "FINALIZED") blocks.push(resultCard(exam, fresh));
    else if (exam) blocks.push(h("section.tme-panel", h("h2", `Prova ${exam.exam_code}`), h("p.muted", "Esta prova ainda não foi finalizada."),
      h("div.actions", h("button.tme-button", { type: "button", onclick: () => ctx.navigate("review", { exam_id: exam.exam_id }) }, "Continuar a revisão"))));
    const others = finalized.filter(x => x.exam_id !== exam?.exam_id);
    blocks.push(h("section.tme-panel.demo-history", h("h2", exam ? "Provas finalizadas anteriormente" : "Provas finalizadas"),
      others.length ? h("table", h("tbody", others.map(x => h("tr.demo-history-row", { tabIndex: 0, role: "button", "aria-label": `Abrir o resultado da prova ${x.exam_code}`,
        onclick: () => ctx.navigate("results", { exam_id: x.exam_id }), onkeydown: e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ctx.navigate("results", { exam_id: x.exam_id }); } } },
        h("td", h("strong", x.exam_code)), h("td", `${x.question_count} questões`), h("td.num", `Sugestão ${fmt(x.initial_suggested_total)}`), h("td.num", h("strong", `${fmt(x.current_total)} / ${fmt(x.max_total)}`))))))
        : h("p.muted", exam ? "Nenhuma outra prova finalizada." : "Nenhuma prova finalizada ainda. As provas aparecem aqui depois da finalização.")));
    body.replaceChildren(...blocks);
    if (fresh) toast("Correção finalizada e registrada.");
  }

  root.ConfiaExamReview = { enabled, newExam, processing, review, results, rubric: q => rubric(q) };
})(typeof window !== "undefined" ? window : globalThis);
