(function () {
  'use strict';
  const api = window.ConfiaMobile, Home = window.ConfiaTmeHome;
  const $ = selector => document.querySelector(selector);
  $('#mobile-welcome-illustration').append(Home.HeroIllustration());
  $('#mobile-logout').prepend(Home.icon('log-out'));
  let user = null, period = 'today', generation = 0;
  const actions = [
    ['activities', 'Atividades, listas e provas', 'Preparar e acompanhar as atividades', 'clipboard'],
    ['cases', 'Correções e revisões', 'Acompanhar a fila de soluções', 'check'],
    ['results', 'Resultados e devolutivas', 'Consultar as correções realizadas', 'chart'],
    ['received', 'Soluções da turma', 'Envios, transcrições e decisão docente', 'user']
  ];
  function screen(name) {
    for (const id of ['status', 'welcome', 'login', 'home']) $('#mobile-' + id).hidden = id !== name;
    $('#mobile-profile').hidden = $('#mobile-bottom-nav').hidden = name !== 'home';
    document.body.dataset.mobileScreen = name;
  }
  function expired() {
    user = null; ++generation;
    $('#mobile-home').replaceChildren(); $('#mobile-identity').textContent = '';
    history.replaceState(null, '', api.page('/mobile/#login'));
    screen('login'); $('#login-message').textContent = 'Sua sessão expirou. Entre novamente para continuar.';
  }
  function renderHome(state, summary) {
    const node = Home.TmeHome({state, summary, period, actions,
      navigate: api.navigate, open: id => location.assign(api.page('/mobile/workspace?case_id=' + encodeURIComponent(id))),
      changePeriod(value) {period = value; refresh();}, retry: refresh});
    $('#mobile-home').replaceChildren(node);
  }
  async function refresh() {
    const current = ++generation; renderHome('loading');
    try {
      const summary = await api.json('/tme/home-summary?period=' + encodeURIComponent(period));
      if (!summary.counts || !Array.isArray(summary.priority_cases) || !Array.isArray(summary.exam_progress)) throw Error('invalid_summary');
      if (current === generation) renderHome('success', summary);
    } catch (error) {
      if (current !== generation) return;
      if (error.status === 401) expired(); else renderHome('error');
    }
  }
  function enter(value) {
    user = value; screen('home'); $('#mobile-identity').textContent = value.display_name;
    history.replaceState(null, '', api.page('/mobile/')); Home.MobileBottomNav($('#mobile-bottom-nav'), api.navigate);
    $('#mobile-bottom-nav [data-view="home"]').setAttribute('aria-current', 'page');
    $('#mobile-avatar').replaceChildren(Home.icon('user')); refresh();
  }
  function loginView() { if (!user) {screen(location.hash === '#login' ? 'login' : 'welcome'); if (location.search.includes('logout-unconfirmed')) $('#login-message').textContent = 'Acesso local encerrado. A revogação no servidor não foi confirmada.';} }
  window.addEventListener('hashchange', loginView);
  $('#login-form').addEventListener('submit', async event => {
    event.preventDefault(); const button = event.currentTarget.querySelector('button');
    button.disabled = true; button.textContent = 'Entrando…'; $('#login-message').textContent = '';
    try {
      const value = await api.json('/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({login: $('#login').value.trim(), password: $('#password').value})});
      $('#password').value = '';
      if (value.role !== 'TEACHER') {
        await api.json('/auth/logout', {method: 'POST'});
        throw new api.ApiError('Esta conta não tem autorização docente. Use sua conta de professor.', 403);
      }
      enter(value);
    } catch (error) {
      $('#password').value = '';
      $('#login-message').textContent = error.status === 401 ? 'Login ou senha inválidos. Confira e tente novamente.' : error.message;
    } finally { button.disabled = false; button.textContent = 'Entrar'; }
  });
  $('#mobile-logout').addEventListener('click', async () => {
    const button = $('#mobile-logout'); button.disabled = true;
    const current = ++generation;
    if (api.native) {user = null; $('#mobile-home').replaceChildren(); $('#mobile-identity').textContent = ''; screen('status');}
    try {
      const result = await api.json('/auth/logout', {method: 'POST'});
      if (current !== generation) return;
      user = null; ++generation; $('#mobile-home').replaceChildren(); $('#mobile-identity').textContent = '';
      history.replaceState(null, '', api.page('/mobile/#login')); screen('login'); $('#login-message').textContent = api.native && !result?.remoteConfirmed ? 'Acesso local encerrado. A revogação no servidor não foi confirmada.' : 'Sessão encerrada.';
    } catch (error) {
      if (error.status === 401) expired(); else { $('#mobile-identity').textContent = error.message; }
    } finally { button.disabled = false; }
  });
  async function checkSession(initial = false) {
    const current = generation;
    if (api.native) screen('status');
    try {
      const value = await api.json('/auth/me');
      if (current !== generation) return;
      if (value.role !== 'TEACHER') {
        user = null; ++generation; $('#mobile-home').replaceChildren(); $('#mobile-identity').textContent = '';
        screen('login'); $('#login-message').textContent = 'Acesso exclusivo do professor. Entre com uma conta docente.'; return;
      }
      if (initial || !user) enter(value); else if (api.native) screen('home');
    } catch (error) {
      if (current !== generation || error.status === 499) return;
      if (error.status === 401) {
        if (user || location.search.includes('reason=expired')) expired(); else loginView();
      } else {
        screen('status'); const message = document.createElement('p'); message.textContent = error.message;
        const retry = document.createElement('button'); retry.textContent = 'Tentar novamente'; retry.onclick = () => checkSession(true);
        $('#mobile-status').replaceChildren(message, retry);
      }
    }
  }
  document.addEventListener('visibilitychange', () => {if (api.native && document.hidden) screen('status'); else if (!document.hidden && user) checkSession();});
  window.addEventListener('pageshow', event => {if (event.persisted) checkSession(true);});
  setInterval(() => {if (user && !document.hidden) checkSession();}, 60000);
  if (window.visualViewport) window.visualViewport.addEventListener('resize', () => {
    document.body.classList.toggle('mobile-keyboard', window.innerHeight - window.visualViewport.height > 150);
  });
  if (api.native) window.addEventListener('pagehide', () => {$('#mobile-home').replaceChildren(); user = null; ++generation; screen('status');});
  checkSession(true);
})();
