/* Prova completa em PDF (F6d): envio, acompanhamento do processamento e atribuição de páginas.
 * Liga só quando o servidor sinaliza `exam_upload` em /tme/capabilities. Todo o estado vem do
 * servidor; esta tela só mostra e envia as escolhas do avaliador. */
(function (root) {
  "use strict";
  const n = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
  const button = (label, action, cls = "primary") => { const e = n("button", label, cls); e.type = "button"; e.addEventListener("click", action); return e; };
  const POLL_MS = 2000;
  const MESSAGES = {
    PDF_INVALID: "Não foi possível abrir este arquivo como PDF.",
    PDF_REQUIRED: "Escolha um arquivo PDF.",
    EXAM_CODE_INVALID: "Use só letras, números e . _ : / - no código da prova.",
    EXAM_CODE_IN_USE: "Já existe uma prova com este código. Use outro código ou abra a prova existente.",
    PAGE_ASSIGNMENT_INCOMPLETE: "Escolha a questão de cada página.",
    PAGE_ASSIGNMENT_INVALID: "Há uma página com questão inválida.",
    EXAM_NOT_EDITABLE: "A prova não aceita mudanças nas páginas agora.",
    EXAM_ALREADY_BUILT: "As correções desta prova já foram montadas.",
  };
  const STATE_WORDS = { NO_PAGES: "Sem resposta", RECEIVED: "Páginas recebidas", TRANSCRIBED: "Transcrita",
    ANALYZED: "Pré-análise pronta", ANALYSIS_FAILED: "Pré-análise falhou" };
  let capabilities = null;

  async function request(path, { method = "GET", body, type } = {}) {
    const headers = body === undefined ? {} : { "Content-Type": type || "application/json" };
    const payload = body === undefined || type ? body : JSON.stringify(body);
    let response;
    try {
      response = await fetch(path, { method, credentials: "same-origin", cache: "no-store", headers, body: payload });
    } catch (_) {
      throw new Error("Sem conexão com o servidor. Verifique a rede e tente de novo.");
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      // Erro do servidor (5xx): nunca mostra o texto que veio na resposta.
      const detail = response.status >= 500 ? null : data?.detail;
      const message = response.status === 401 ? "A sessão não está disponível. Acesse novamente para continuar."
        : MESSAGES[data?.error_code] || detail || "Não foi possível concluir esta etapa. Tente novamente.";
      const error = new Error(message); error.status = response.status; error.code = data?.error_code; throw error;
    }
    return data;
  }

  async function enabled() {
    if (capabilities === null) {
      try { capabilities = await request("/tme/capabilities"); } catch (_) { capabilities = {}; }
    }
    return Boolean(capabilities.exam_upload);
  }

  const upload = (code, file) => file.arrayBuffer().then(bytes =>
    request(`/tme/exams?exam_code=${encodeURIComponent(code)}`, { method: "POST", body: bytes, type: "application/pdf" }));
  const pending = () => request("/tme/exams");
  const questionLabel = id => `Questão ${id.match(/P(\d+)$/)?.[1] || id}`;

  /* Aviso de provas ainda em processamento (início e fila). */
  function PendingNotice(items, open) {
    const box = n("section", null, "exam-pending"); box.setAttribute("aria-label", "Provas em PDF em processamento");
    box.append(n("h2", items.length === 1 ? "Prova em processamento" : "Provas em processamento"));
    const list = n("ul");
    for (const item of items) {
      const word = item.status === "PAGE_REVIEW" ? "Atribua as páginas" : item.status === "FAILED" ? "Falhou" : "Processando";
      const li = n("li"), link = button(`Prova ${item.exam_code}`, () => open(item.exam_id), "home-text-button");
      li.dataset.status = item.status; li.append(link, n("span", `${word} · ${item.page_count} ${item.page_count === 1 ? "página" : "páginas"}`));
      list.append(li);
    }
    box.append(list);
    return box;
  }

  function Stages(view) {
    const list = n("ol", null, "exam-stages"); list.setAttribute("aria-label", "Etapas do processamento");
    for (const stage of view.stages) {
      const item = n("li", stage.label); item.dataset.state = stage.state;
      if (stage.state === "now" || stage.state === "blocked") item.setAttribute("aria-current", "step");
      list.append(item);
    }
    return list;
  }

  function Questions(view) {
    if (!view.questions.length) return null;
    const list = n("ul", null, "exam-built"); list.setAttribute("aria-label", "Questões montadas");
    for (const q of view.questions) {
      const item = n("li"); item.dataset.state = q.state;
      item.append(n("strong", questionLabel(q.problem_id)), n("span", STATE_WORDS[q.state] || q.state));
      list.append(item);
    }
    return list;
  }

  /* Atribuição: cada página com a sua questão; o padrão é o que a regra detectou ou a página anterior. */
  function Assignment(view, submit) {
    const form = n("form", null, "exam-assign"); form.setAttribute("aria-label", "Atribuir páginas às questões");
    form.append(n("p", `Escolha a questão de cada página. Cada questão aceita até ${view.max_pages_per_question} páginas; questão sem página fica como "sem resposta".`, "muted"));
    const grid = n("div", null, "exam-page-grid"), selects = [];
    let previous = "";
    for (const page of view.pages) {
      const figure = n("figure", null, "exam-page"), img = n("img"), caption = n("figcaption");
      img.src = page.image_url; img.alt = `Página ${page.page_index + 1} da prova`; img.loading = "lazy"; img.width = page.width; img.height = page.height;
      const select = n("select"); select.required = true; select.dataset.page = String(page.page_index);
      select.setAttribute("aria-label", `Questão da página ${page.page_index + 1}`);
      const blank = n("option", "Escolha a questão"); blank.value = ""; select.append(blank);
      for (const p of view.problems) { const option = n("option", p.label); option.value = p.problem_id; select.append(option); }
      select.value = page.problem_id || page.detected_problem_id || previous;
      previous = select.value || previous;
      const hint = page.ocr_status === "FAILED" ? "Leitura falhou" : page.detected_problem_id ? `Cabeçalho: ${questionLabel(page.detected_problem_id)}` : "Sem cabeçalho";
      caption.append(n("strong", `Página ${page.page_index + 1}`), n("span", hint, "muted"), select);
      figure.dataset.ocr = page.ocr_status; figure.append(img, caption); grid.append(figure); selects.push(select);
    }
    const error = n("p", "", "field-error"); error.setAttribute("role", "alert");
    const send = button("Continuar com estas páginas", async () => {
      if (!form.reportValidity()) return;
      send.disabled = true; error.textContent = "";
      try { await submit(selects.map(s => ({ page_index: Number(s.dataset.page), problem_id: s.value }))); }
      catch (failure) { error.textContent = failure.message; send.disabled = false; }
    });
    form.addEventListener("submit", event => { event.preventDefault(); send.click(); });
    form.append(grid, n("div", null, "actions"), error); form.querySelector(".actions").append(send);
    return form;
  }

  function Thumbnails(view) {
    if (!view.pages.length) return null;
    const grid = n("div", null, "exam-page-grid compact"); grid.setAttribute("aria-label", "Páginas da prova");
    for (const page of view.pages) {
      const figure = n("figure", null, "exam-page"), img = n("img"), caption = n("figcaption");
      img.src = page.image_url; img.alt = `Página ${page.page_index + 1} da prova`; img.loading = "lazy"; img.width = page.width; img.height = page.height;
      caption.append(n("strong", `Página ${page.page_index + 1}`), n("span", page.problem_id ? questionLabel(page.problem_id) : "—", "muted"));
      figure.append(img, caption); grid.append(figure);
    }
    return grid;
  }

  /* Tela de processamento: consulta o servidor a cada 2 s enquanto a prova processa. */
  function Processing({ examId, page, isCurrent, openCase, navigate }) {
    const box = page("Prova enviada em PDF", "Acompanhe o processamento. Esta tela atualiza sozinha."), content = n("div", null, "exam-processing");
    const status = n("p", "Carregando…", "message"); status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
    box.append(status, content);
    let timer = null, lastKey = "";
    const render = view => {
      box.heading.querySelector("h1").textContent = `Prova ${view.exam_code}`;
      const key = JSON.stringify([view.status, view.stage, view.pages.map(p => [p.problem_id, p.ocr_status]), view.questions.map(q => q.state)]);
      if (key === lastKey) return;
      lastKey = key;
      const parts = [Stages(view)];
      if (view.status === "PROCESSING") {
        status.textContent = `Processando ${view.page_count} ${view.page_count === 1 ? "página" : "páginas"}…`;
        parts.push(Questions(view), Thumbnails(view));
      } else if (view.status === "OPEN" || view.status === "FINALIZED") {
        status.textContent = view.status === "OPEN" ? "Prova pronta para revisão." : "Prova finalizada.";
        const first = view.questions.find(q => q.state !== "NO_PAGES") || view.questions[0];
        const actions = n("div", null, "actions");
        if (first) actions.append(button(view.status === "OPEN" ? "Revisar a prova" : "Ver a prova", () => openCase(first.case_id)));
        parts.push(actions, Questions(view), Thumbnails(view));
      } else if (view.status === "PAGE_REVIEW" || (view.status === "FAILED" && view.pages.length)) {
        status.textContent = view.failure_message || "Atribua cada página a uma questão.";
        parts.push(Assignment(view, async assignments => {
          await request(`/tme/exams/${encodeURIComponent(view.exam_id)}/pages`, { method: "PUT", body: { assignments } });
          lastKey = ""; await poll();
        }));
      } else {
        status.textContent = view.failure_message || "O processamento da prova falhou.";
        const actions = n("div", null, "actions");
        actions.append(button("Enviar o PDF de novo", () => navigate("new"), "secondary"));
        parts.push(actions);
      }
      content.replaceChildren(...parts.filter(Boolean));
    };
    const poll = async () => {
      clearTimeout(timer);
      if (!isCurrent()) return;
      try {
        const view = await request(`/tme/exams/${encodeURIComponent(examId)}/processing`);
        if (!isCurrent()) return;
        render(view);
        if (view.status === "PROCESSING") timer = setTimeout(poll, POLL_MS);
      } catch (failure) {
        if (!isCurrent()) return;
        status.textContent = failure.status === 404 ? "Prova não encontrada." : failure.message;
        if (failure.status !== 404 && failure.status !== 403) timer = setTimeout(poll, POLL_MS * 2);
      }
    };
    poll();
    return box;
  }

  root.ConfiaExamUpload = { enabled, upload, pending, PendingNotice, Processing };
})(typeof window !== "undefined" ? window : globalThis);
