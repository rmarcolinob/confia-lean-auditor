/* Prova completa (F6c): abas por questão com estado, revisão por questão e finalização única.
 * Liga só quando o servidor sinaliza `exam_flow` em /tme/capabilities; sem o sinal, o
 * workspace mantém o fluxo por questão. O estado de cada questão vem do servidor. */
(function (root) {
  "use strict";
  const n = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
  const button = (label, action, cls = "primary") => { const e = n("button", label, cls); e.type = "button"; e.addEventListener("click", action); return e; };
  const store = { capabilities: null, exams: new Map() };
  const LABELS = {
    WAITING: ["Aguardando", "aguardando"], READY: ["Pronta", "pronta"], NEEDS_REVIEW: ["Revisar", "revisar"],
    REVIEWED: ["Revisada", "revisada"], CONFIRMED: ["Confirmada", "confirmada"],
  };
  const MESSAGES = {
    REASON_REQUIRED: "Informe o motivo para divergir da sugestão ConfIA.",
    POINTS_REQUIRED: "Informe a nota da questão.",
    ANALYSIS_STALE: "A análise é de uma transcrição anterior. Analise de novo antes de confirmar.",
    TRANSCRIPTION_NOT_ACCEPTED: "Confira a transcrição antes de confirmar.",
    REVIEW_CONFLICT: "A revisão mudou em outra sessão. Abra a questão de novo.",
    REVIEW_CONFIRMED: "Reabra a questão antes de alterar a revisão.",
    QUESTIONS_NOT_CONFIRMED: "Confirme todas as questões antes de finalizar a prova.",
    EXAM_FINALIZED: "A prova já foi finalizada.",
  };
  const fmt = value => value == null ? "—" : String(Number(value)).replace(".", ",");
  const number = problemId => problemId.match(/[QP](\d+)$/)?.[1];
  const questionLabel = problemId => number(problemId) ? `Questão ${number(problemId)}` : problemId;

  async function request(path, method = "GET", body) {
    let response;
    try {
      response = await fetch(path, {
        method, credentials: "same-origin", cache: "no-store",
        headers: body === undefined ? {} : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch (_) {
      throw new Error("Sem conexão com o servidor. Verifique a rede e tente de novo.");
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      // Erro do servidor (5xx): nunca mostra o texto que veio na resposta.
      const detail = response.status >= 500 ? null : data?.detail;
      const error = new Error(MESSAGES[data?.error_code] || detail || "Não foi possível concluir a ação. Tente novamente.");
      error.status = response.status; error.code = data?.error_code; throw error;
    }
    return data;
  }

  async function enabled() {
    if (store.capabilities === null) {
      try { store.capabilities = await request("/tme/capabilities"); } catch (_) { store.capabilities = {}; }
    }
    return Boolean(store.capabilities.exam_flow);
  }

  async function load(examId) {
    const exam = await request(`/tme/exams/${encodeURIComponent(examId)}`);
    store.exams.set(examId, exam); return exam;
  }

  const examOf = c => (c?.exam_id ? store.exams.get(c.exam_id) : null);
  const activeFor = c => Boolean(store.capabilities?.exam_flow && examOf(c));
  const questionOf = c => examOf(c)?.questions.find(q => q.case_id === c.case_id);

  function Tabs(c, open, busy) {
    const exam = examOf(c), nav = n("nav", null, "exam-tabs");
    nav.setAttribute("aria-label", "Questões da prova");
    for (const q of exam.questions) {
      const [word, key] = LABELS[q.review_state] || LABELS.WAITING, current = q.case_id === c.case_id;
      const label = questionLabel(q.problem_id), score = `${fmt(q.current_points)} / ${fmt(q.max_points)}`;
      const tab = button("", () => open(q.case_id), "exam-tab secondary");
      tab.dataset.state = key; tab.setAttribute("aria-current", current ? "step" : "false"); tab.disabled = busy;
      tab.setAttribute("aria-label", `${label} · ${q.current_points == null ? "sem nota" : score} · ${word}`);
      tab.append(n("strong", label), n("span", score), n("i", null, "exam-dot"), n("em", word));
      nav.append(tab);
    }
    return nav;
  }

  function nextOpen(exam, caseId) {
    const order = exam.questions, start = order.findIndex(q => q.case_id === caseId);
    for (let step = 1; step <= order.length; step++) {
      const q = order[(start + step) % order.length];
      if (q.review_state !== "CONFIRMED") return q;
    }
    return null;
  }

  function ExamFooter(exam, ctx) {
    const footer = n("div", null, "exam-footer");
    const all = exam.confirmed_count === exam.question_count && exam.question_count > 0;
    footer.append(n("span", `${exam.confirmed_count} de ${exam.question_count} questões confirmadas`, "exam-progress"),
      n("strong", `Nota da prova: ${fmt(exam.current_total)} / ${fmt(exam.max_total)}`, "exam-total"));
    const error = n("p", "", "decision-error exam-error"); error.setAttribute("role", "status");
    const finalize = button("Finalizar prova", async () => {
      if (!all) { error.textContent = MESSAGES.QUESTIONS_NOT_CONFIRMED; return; }
      finalize.disabled = true; ctx.setBusy(true);
      try { await request(`/tme/exams/${encodeURIComponent(exam.exam_id)}/finalize`, "POST", {}); await load(exam.exam_id); }
      catch (failure) { error.textContent = failure.message; }
      finally { ctx.setBusy(false); finalize.disabled = false; }
      await ctx.rerender();
    }, all ? "primary" : "secondary");
    finalize.setAttribute("aria-disabled", String(!all));
    footer.append(finalize, error);
    return footer;
  }

  function Summary(exam) {
    const box = n("section", null, "decision-bar exam-summary"); box.setAttribute("aria-label", "Resumo da prova");
    box.append(n("h2", "Prova finalizada"), n("strong", `Nota da prova: ${fmt(exam.current_total)} / ${fmt(exam.max_total)}`, "exam-total"));
    const list = n("ul", null, "exam-summary-list");
    for (const q of exam.questions) {
      const item = n("li");
      item.append(n("strong", questionLabel(q.problem_id)),
        n("span", `Sugestão ConfIA: ${fmt(q.suggested_points)} / ${fmt(q.max_points)}`),
        n("span", `Nota final: ${fmt(q.current_points)} / ${fmt(q.max_points)}`));
      list.append(item);
    }
    box.append(list);
    if (exam.adjustments.length) {
      const adjustments = n("details", null, "exam-adjustments"); adjustments.open = true;
      adjustments.append(n("summary", `Ajustes do avaliador (${exam.adjustments.length})`));
      for (const a of exam.adjustments) {
        const where = a.item_id ? `${questionLabel(a.problem_id)}, item (${a.item_id})` : questionLabel(a.problem_id);
        adjustments.append(n("p", `${where}: ${a.from != null ? `${fmt(a.from)} → ` : ""}${fmt(a.to)}${a.reason ? ` · ${a.reason}` : ""}`));
      }
      box.append(adjustments);
    }
    box.append(n("p", "As decisões foram registradas. A prova não aceita novas alterações.", "muted"));
    return box;
  }

  function ReviewPanel(c, saved, run, ctx) {
    const exam = examOf(c), q = questionOf(c);
    if (exam.status === "FINALIZED") return Summary(exam);
    const box = n("section", null, "decision-bar review-bar"); box.setAttribute("aria-label", "Revisão da questão"); box.id = "evaluator-decision";
    const [word, key] = LABELS[q.review_state] || LABELS.WAITING;
    const info = n("div", null, "review-info"), head = n("div", null, "review-head"); head.dataset.state = key;
    head.append(n("h2", `Revisão · ${questionLabel(q.problem_id)}`), n("i", null, "exam-dot"), n("span", word, "review-state"));
    info.append(head, n("p", `Sugestão ConfIA: ${q.suggested_points == null ? "Não determinada" : `${fmt(q.suggested_points)} / ${fmt(q.max_points)}`}`, "review-suggestion"));
    if (q.pending.length) {
      const pending = n("ul", null, "review-pending"); pending.setAttribute("aria-label", "Pendências desta questão");
      for (const item of q.pending) pending.append(n("li", item));
      info.append(pending);
    }
    box.append(info);
    const review = q.review || {}, confirmed = q.review_state === "CONFIRMED";
    // A versão acompanha o rascunho gravado nesta tela: uma confirmação recusada (ex.: sem
    // motivo) já gravou o rascunho, e a próxima tentativa parte da versão nova.
    let version = review.version || 0;
    const form = n("form", null, "review-form");
    const field = (label, control) => { const wrap = n("label", null, "review-field"); wrap.append(n("span", label), control); return wrap; };
    const points = n("input"); points.type = "number"; points.min = "0"; points.max = String(q.max_points ?? 1000); points.step = "0.01";
    points.value = review.final_points ?? (q.current_points ?? ""); points.disabled = confirmed;
    const reason = n("textarea"); reason.maxLength = 2000; reason.value = review.override_reason || ""; reason.disabled = confirmed;
    const feedback = n("textarea"); feedback.maxLength = 10000; feedback.value = review.feedback || ""; feedback.disabled = confirmed;
    form.append(field("Nota da questão", points), field("Motivo para divergir da sugestão", reason), field("Devolutiva", feedback));
    const error = n("p", "", "decision-error review-error"); error.setAttribute("role", "alert");
    const act = async (operation) => {
      ctx.setBusy(true); error.textContent = "";
      try { await operation(); await load(exam.exam_id); return true; }
      catch (failure) {
        error.textContent = failure.message;
        if (failure.code === "REVIEW_CONFLICT") { await load(exam.exam_id).catch(() => null); await ctx.rerender(); }
        return false;
      }
      finally { ctx.setBusy(false); }
    };
    if (confirmed) {
      form.append(n("p", "Questão confirmada. Reabra para alterar até a prova ser finalizada.", "review-confirmed"),
        button("Reabrir questão", async () => {
          if (await act(() => request(`/tme/cases/${c.case_id}/review/reopen`, "POST", { version: review.version }))) await ctx.rerender();
        }, "secondary"));
    } else {
      form.append(button("Confirmar questão", async () => {
        const typed = points.value === "" ? null : points.value;
        const final = typed !== null && q.suggested_points != null && Number(typed) === Number(q.suggested_points) ? null : typed;
        const ok = await act(async () => {
          if (saved.history?.revisions?.length) await ctx.ensureAcceptance();
          const draft = await request(`/tme/cases/${c.case_id}/review`, "PUT", {
            version, item_adjustments: review.item_adjustments || [], final_points: final,
            feedback: feedback.value, override_reason: reason.value.trim() || null,
          });
          version = draft.review.version;
          await request(`/tme/cases/${c.case_id}/review/confirm`, "POST", { version });
        });
        if (!ok) return;
        const next = nextOpen(examOf(c), c.case_id);
        if (next) await ctx.open(next.case_id); else await ctx.rerender();
      }));
    }
    form.addEventListener("submit", event => event.preventDefault());
    box.append(form, error, ExamFooter(exam, ctx));
    return box;
  }

  root.ConfiaExamFlow = { enabled, load, examOf, activeFor, Tabs, ReviewPanel, Summary };
})(typeof window !== "undefined" ? window : globalThis);
