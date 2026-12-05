/* Institutional navigation; student responses converge on the UI-02 workspace. */
(function institutionalShell() {
  "use strict";
  const profiles = {
    student: { area: "student-area", label: "Aluno", views: {
      home: ["Início", "Escolha entre estudo com feedback e atividades enviadas ao professor."],
      tutoria: ["TutorIA", "Aprendizagem assistida em matemática. Estude no seu ritmo, explore conteúdos, resolva questões e receba orientações para avançar em matemática."],
      "tutoria/content": ["Conteúdos · TutorIA", "Explore temas, explicações e exemplos de matemática."],
      "tutoria/questions": ["Banco de questões · TutorIA", "Encontre sua próxima questão no catálogo ConfIA."],
      "tutoria/practice": ["Prática · TutorIA", "Registre seu raciocínio no Caderno de Resolução ConfIA."],
      "tutoria/feedback": ["Feedback pedagógico · TutorIA", "Observe suas estratégias e planeje uma nova tentativa."],
      "tutoria/trails": ["Trilhas · TutorIA", "Conheça percursos de aprendizagem por tema."],
      "tutoria/progress": ["Meu progresso · TutorIA", "Uma visão do acompanhamento da aprendizagem."],
      "tutoria/attempts": ["Minhas atividades · TutorIA", "Retome suas tentativas de prática."],
      study: ["Estudo autônomo", "Receba orientações matemáticas progressivas, sem nota."],
      exams: ["Exames", "Acesse atividades disponibilizadas para sua turma."],
      resolve: ["TutorIA", "Escolha uma questão e resolva no Caderno de Resolução ConfIA."],
      feedback: ["Feedback", "Consulte a análise atual da resolução nesta sessão."],
      submissions: ["Minhas submissões", "Consulte as soluções enviadas ao professor."],
    } },
    teacher: { area: "teacher-area", label: "Professor", views: {
      home: ["Início", "Acompanhe cada solução: recebimento, transcrição, Análise ConfIA e avaliação docente."],
      students: ["Alunos", "Alunos matriculados na turma selecionada."],
      exams: ["Exames", "Crie avaliações e acompanhe as entregas da turma."],
      submissions: ["Soluções recebidas", "Manuscritos recebidos pelo ConfIA. Abra uma solução para visualizar o original."],
      transcriptions: ["Transcrições", "Selecione uma solução recebida para comparar a transcrição com o manuscrito original."],
      analysis: ["Correção / Análise ConfIA", "Consulte a Análise ConfIA e registre a decisão sobre cada solução recebida."],
      text: ["Demonstração textual local", "Análise de textos locais e exemplos. Este fluxo não corresponde aos manuscritos persistidos."],
    } },
    management: { area: "management-area", label: "Gestão", views: {
      home: ["Gestão institucional", "Consulte escolas, turmas e indicadores agregados."],
      overview: ["Indicadores", "Dados agregados do escopo institucional autorizado."],
    } },
  };
  const title = document.querySelector("#page-title");
  const menus = document.querySelectorAll("[data-profile-menu]");
  const links = document.querySelectorAll("[data-shell-link]");
  const authMode = document.body?.classList?.contains("auth-enabled") || false;
  const demoRoles = document.body?.classList?.contains("confia-local-multi-role") || false;
  let authenticatedProfile = null;
  let authenticatedUser = null;
  let current = { profile: "student", view: "home" };
  let navigating = false;

  function approvedTeacherHome() {
    if (!authMode || demoRoles || authenticatedProfile !== "teacher") return false;
    location.replace("/tme?view=home");
    return true;
  }

  function visible(id, show) { document.querySelector(`#${id}`).hidden = !show; }
  function refreshStudent() {
    const student = current.profile === "student";
    const workspace = window.ConfIAWorkspace;
    visible("student-feedback", student && (current.view === "feedback" || (["resolve", "tutoria/practice"].includes(current.view) && workspace?.mode === "practice" && Boolean(studentAnalysis))));
    visible("student-session-envios", student && current.view === "submissions");
    if (student && current.view === "feedback" && !studentAnalysis) renderStudentStudyEmptyState();
    workspace?.display();
  }

  function render(profile, view, focus) {
    const config = profiles[profile];
    if (current.profile === "student" && current.view.startsWith("tutoria") && !(profile === "student" && view.startsWith("tutoria"))) setStatus("Pronto", "idle");
    current = { profile, view };
    document.querySelector(`#${config.area}`).dataset.view = view;
    document.querySelector("#active-profile").textContent = authMode ? `${authenticatedUser.display_name} / ${config.label}` : `Perfil de demonstração: ${config.label}`;
    document.querySelector("#profile-navigation").setAttribute("aria-label", `Navegação ${profile === "management" ? "da" : "do"} ${config.label}`);
    document.querySelector("#page-eyebrow").textContent = `Área ${profile === "management" ? "da" : "do"} ${config.label}`;
    title.textContent = config.views[view][0];
    document.querySelector("#page-description").textContent = config.views[view][1];
    for (const menu of menus) menu.hidden = menu.dataset.profileMenu !== profile;
    for (const link of links) {
      if ((link.getAttribute("href") === `#${profile}/${view}` || (profile === "student" && view.startsWith("tutoria/") && link.getAttribute("href") === "#student/tutoria")) && link.closest("#profile-navigation")) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    visible("tutoria-root", profile === "student" && (view === "tutoria" || view.startsWith("tutoria/")));
    if (profile === "student") window.ConfIAWorkspace?.enter(view);
    window.ConfIATutoria?.show(profile === "student" ? view : "");
    window.ConfIASelfStudy?.show(profile === "student" ? view : "");
    visible("student-home", profile === "student" && view === "home");
    visible("student-exams", profile === "student" && view === "exams" && !window.ConfIAWorkspace?.examSelected);
    visible("student-workspace", profile === "student" && (view === "resolve" || view === "tutoria/practice" || (view === "exams" && window.ConfIAWorkspace?.examSelected)));
    if (profile === "student" && view === "submissions") window.ConfIAWorkspace?.loadSubmissions();
    refreshStudent();
    visible("teacher-home", profile === "teacher" && view === "home");
    visible("teacher-exams", profile === "teacher" && view === "exams");
    if (profile === "teacher" && view === "exams") window.ConfIAAssessments?.load();
    document.querySelector(".teacher-submission-modes").hidden = profile !== "teacher" || view === "home" || view === "exams";
    if (profile === "teacher" && view !== "home" && view !== "exams") {
      if (view === "text") window.ConfIATeacher.showText();
      else window.ConfIATeacher.showView(view);
    } else {
      visible("manuscript-inbox", false);
      visible("teacher-text-prototype", false);
    }
    visible("management-home", profile === "management" && view === "home");
    visible("management-overview", profile === "management" && ["home", "overview"].includes(view));
    if (profile === "management" && ["home", "overview"].includes(view)) window.ConfIAManagement?.load();
    window.ConfIATeacherPresentation?.show(profile, view);
    window.ConfIAPlatformPresentation?.show(profile, view);
    document.title = `ConfIA — ${config.views[view][0]}`;
    window.ConfIATutoriaAssistant?.sync();
    if (focus) (view === "home" ? document.querySelector(`#${profile}-home h1`) || title : title).focus();
  }

  // The platform entry is a neutral presentation route, never a granted role.
  function platformHome({focus = true, historyMode = "push"} = {}) {
    if (authMode && !authenticatedProfile) return false;
    if (window.ConfIATeacher?.canLeave() === false) {
      history.replaceState(null, "", `#${current.profile}/${current.view}`);
      document.querySelector("#manuscript-message").focus();
      return false;
    }
    if (approvedTeacherHome()) return true;
    current = {profile: "platform", view: "home"};
    for (const profile of Object.values(profiles)) visible(profile.area, false);
    refreshStudent();
    window.ConfIATutoria?.show("");
    window.ConfIATeacherPresentation?.show("platform", "home");
    window.ConfIAPlatformPresentation.show("platform", "home");
    window.ConfIATutoriaAssistant?.sync();
    document.title = "ConfIA — Matemática com confiança";
    if (location.hash !== "#platform/home") history[historyMode === "replace" ? "replaceState" : "pushState"](null, "", "#platform/home");
    if (focus) document.querySelector("#platform-home h1")?.focus();
    return true;
  }
  function demoSwitch(profile, view="home") {
    if (!demoRoles || !profiles[profile]) return false;
    fetch("/auth/local-demo/switch", {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({profile})
    }).then(response => {
      if (!response.ok) throw new Error("Não foi possível trocar o perfil de demonstração.");
      location.assign("/#"+profile+"/"+(view||"home"));
    }).catch(() => {
      const status = document.querySelector("#service-status");
      if (status) status.textContent = "Não foi possível trocar o perfil. Recarregue a página.";
    });
    return true;
  }
  function navigate(profile, view, { focus = true, historyMode = "push" } = {}) {
    if (profile === "platform" && view === "home" && window.ConfIAPlatformPresentation) return platformHome({focus, historyMode});
    if (authMode && !authenticatedProfile) return false;
    if (authMode && profile !== authenticatedProfile) {
      if (demoRoles && profiles[profile]) return demoSwitch(profile, view);
      profile = authenticatedProfile; view = "home";
    }
    if (authMode && profile === "student" && view === "resolve") view = "tutoria/practice";
    if (authMode && profile === "student" && view === "feedback") view = "tutoria/feedback";
    // Old bookmarks return to the overview; the assistant has no dedicated page.
    if (profile === "student" && view === "tutoria/chat") view = "tutoria";
    if (!profiles[profile]?.views[view]) { profile = "student"; view = "home"; }
    if (authMode && profile !== authenticatedProfile) {
      if (demoRoles && profiles[profile]) return demoSwitch(profile, view);
      profile = authenticatedProfile; view = "home";
    }
    // UI-P0 protects unsaved transcription edits across every shell destination.
    navigating = true;
    const allowed = activateArea(profiles[profile].area);
    navigating = false;
    if (!allowed) {
      history.replaceState(null, "", `#${current.profile}/${current.view}`);
      document.querySelector("#manuscript-message").focus();
      return false;
    }
    if (profile === "teacher" && view === "home" && approvedTeacherHome()) return true;
    render(profile, view, focus);
    const hash = `#${profile}/${view}`;
    if (location.hash !== hash) history[historyMode === "replace" ? "replaceState" : "pushState"](null, "", hash);
    return true;
  }

  window.ConfIAShell = {
    get current() { return { ...current }; },
    refreshStudent, navigate,
    activateProfile(area) {
      if (navigating) return;
      const profile = Object.keys(profiles).find(key => profiles[key].area === area) || "student";
      if (authMode && profile !== authenticatedProfile) {
        if (demoRoles) demoSwitch(profile, "home");
        return;
      }
      if (profile === "teacher" && authMode && !demoRoles) return navigate(profile, "home");
      render(profile, "home", true);
      history.pushState(null, "", `#${profile}/home`);
    },
  };
  // Cross-page teacher links preserve the existing unsaved-edit guard.
  for (const link of document.querySelectorAll("[data-teacher-workspace]")) link.addEventListener("click", event => {
    if ((authMode && authenticatedProfile !== "teacher") || window.ConfIATeacher?.canLeave() === false) event.preventDefault();
  });
  for (const link of links) link.addEventListener("click", event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const [profile, ...parts] = link.getAttribute("href").slice(1).split("/");
    navigate(profile, parts.join("/"));
  });
  document.querySelector("#show-manuscripts").addEventListener("click", () => {
    if (!document.querySelector("#manuscript-inbox").hidden) navigate("teacher", "submissions");
  });
  document.querySelector("#show-text-prototype").addEventListener("click", () => {
    if (!document.querySelector("#teacher-text-prototype").hidden) navigate("teacher", "text");
  });
  window.addEventListener("hashchange", () => {
    if (location.hash === "#app-root") return; // Native skip link keeps its normal focus behavior.
    const [profile, ...parts] = location.hash.slice(1).split("/");
    navigate(profile, parts.join("/"), { historyMode: "replace" });
  });
  function initialNavigation() {
    const [hashProfile, ...parts] = location.hash.slice(1).split("/");
    const hashView = parts.join("/");
    const fromCapture = new URLSearchParams(location.search).get("area") === "teacher";
    if ((!location.hash || location.hash === "#platform/home") && !fromCapture && window.ConfIAPlatformPresentation) { platformHome({focus:false, historyMode:"replace"}); return; }
    const initialView = authMode && authenticatedProfile === "management" ? "overview" : "home";
    navigate(hashProfile || (authMode ? authenticatedProfile : (fromCapture ? "teacher" : "student")),
      hashView || (!authMode && fromCapture ? "submissions" : initialView),
      { focus: false, historyMode: "replace" });
  }
  if (authMode) {
    fetch("/auth/me", { credentials: "same-origin", cache: "no-store" }).then(async response => {
      if (!response.ok) { location.replace("/"); return; }
      authenticatedUser = await response.json();
      authenticatedProfile = {
        STUDENT: "student", TEACHER: "teacher", SCHOOL_MANAGER: "management", NETWORK_MANAGER: "management",
      }[authenticatedUser.role];
      if (!authenticatedProfile) { location.replace("/"); return; }
      // Keep the old shell hidden while returning a teacher to the approved home.
      // Explicit internal teacher routes and the local multi-role demo stay intact.
      if (["", "#", "#platform/home", "#teacher/home"].includes(location.hash) && approvedTeacherHome()) return;
      window.ConfIAAuthProfile = authenticatedProfile;
      window.ConfIAAuthUser = authenticatedUser;
      if (authenticatedProfile !== "management" && typeof initializeProblemCatalog === "function") {
        initializeProblemCatalog();
      }
      const sessionBadge = document.querySelector(".header-context .badge");
      if (sessionBadge) sessionBadge.textContent = demoRoles ? "Demonstração local" : "Sessão institucional";
      if (authenticatedProfile === "student") document.querySelector("#student-home-name").textContent = authenticatedUser.display_name;
      document.querySelector(".brand").setAttribute("href", `#${authenticatedProfile}/home`);
      if (!demoRoles) {
        document.querySelector("#demo-profile-label").remove();
        document.querySelector(".profile-switch").remove();
        document.querySelector(".sidebar-note").remove();
        for (const menu of menus) {
          if (menu.dataset.profileMenu !== authenticatedProfile) menu.remove();
        }
        for (const link of links) {
          const route = /^#(student|teacher|management)\//.exec(link.getAttribute("href") || "");
          if (route && route[1] !== authenticatedProfile) link.remove();
        }
      }
      const label = profiles[authenticatedProfile].label;
      document.querySelector("#auth-identity").textContent = `${authenticatedUser.display_name} / ${label}`;
      document.querySelector("#auth-identity").hidden = false;
      document.querySelector("#auth-logout").hidden = demoRoles;
      document.querySelector("#auth-logout").addEventListener("click", async () => {
        const result = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
        if (result.ok) location.replace("/");
      });
      document.body.classList.remove("auth-loading");
      if (authenticatedProfile === "teacher") window.ConfIATeacher?.initInstitutional(authenticatedUser);
      if (authenticatedProfile === "student") fetch("/institutional/me/context", { credentials: "same-origin", cache: "no-store" })
        .then(response => response.ok ? response.json() : null).then(context => {
          const label = document.querySelector("#student-institutional-context");
          label.textContent = context?.schools?.length && context?.classrooms?.length
            ? `Escola: ${context.schools[0].name} · Turma: ${context.classrooms[0].name}`
            : "Escola e turma indisponíveis nesta sessão.";
          window.ConfIATutoria?.updateContext();
        }).catch(() => { document.querySelector("#student-institutional-context").textContent = "Escola e turma indisponíveis nesta sessão."; window.ConfIATutoria?.updateContext(); });
      initialNavigation();
    }).catch(() => { location.replace("/"); });
  } else {
    const contextLabel = document.querySelector("#student-institutional-context");
    if (contextLabel) contextLabel.textContent = "Demonstração local · escola e turma exigem sessão autenticada.";
    initialNavigation();
  }
})();
