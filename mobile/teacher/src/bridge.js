/* Adapter loaded only in mobile compositions of the consolidated documents. */
(function () {
  'use strict';
  const api = window.ConfiaMobile;
  if (api.native) document.documentElement.style.visibility = 'hidden';
  const nativeFetch = window.fetch.bind(window);
  function expired() {
    document.body.hidden = true;
    location.replace(api.page('/mobile/?reason=expired#login'));
  }
  window.fetch = async function (input, options) {
    const target = new URL(typeof input === 'string' ? input : input.url, location.href);
    if (target.origin !== location.origin || target.pathname.startsWith('/static/') || target.pathname.startsWith('/_capacitor_file_')) return nativeFetch(input, options);
    const response = await api.request(target.pathname + target.search, options);
    if (response.status === 401) {expired(); return new Promise(() => {});}
    return response;
  };
  function mapped(value) {
    const url = new URL(value, location.href);
    if (url.origin !== location.origin) return null;
    if (url.pathname === '/tme') return api.page('/mobile/workspace' + url.search + url.hash);
    if (url.pathname === '/' && url.hash.startsWith('#teacher/')) {
      return api.page(url.hash === '#teacher/home' ? '/mobile/' : '/mobile/institutional' + url.hash);
    }
    if (url.hash === '#teacher/home' || url.hash === '#platform/home') return api.page('/mobile/');
    return null;
  }
  for (const method of ['pushState', 'replaceState']) {
    const original = history[method].bind(history);
    history[method] = (state, unused, url) => original(state, unused, url ? mapped(url) || url : url);
  }
  async function logout(button) {
    button.disabled = true;
    if (api.native) document.documentElement.style.visibility = 'hidden';
    try {const result = await api.json('/auth/logout', {method: 'POST'}); location.replace(api.page('/mobile/' + (api.native && !result?.remoteConfirmed ? '?reason=logout-unconfirmed' : '') + '#login'));}
    catch (error) {if (error.status === 401) expired(); else {button.disabled = false; notice(error.message);}}
  }
  function notice(message) {
    let node = document.querySelector('#mobile-context-notice');
    if (!node) {node = document.createElement('p'); node.id = 'mobile-context-notice'; node.className = 'mobile-context-notice'; node.setAttribute('role', 'status'); document.querySelector('main').prepend(node);}
    node.textContent = message;
  }
  document.addEventListener('click', event => {
    const logoutButton = event.target.closest('#logout, #auth-logout, #teacher-modern-logout');
    if (logoutButton) {event.preventDefault(); event.stopImmediatePropagation(); logout(logoutButton); return;}
    const button = event.target.closest('.home-bottom-nav button');
    if (button && api.routes[button.dataset.view]) {
      if (window.ConfIATeacher?.canLeave() === false) return;
      event.preventDefault(); event.stopImmediatePropagation(); api.navigate(button.dataset.view); return;
    }
    const anchor = event.target.closest('a[href]');
    if (!anchor || event.ctrlKey || event.metaKey || event.shiftKey || anchor.hasAttribute('data-correction-view')) return;
    const destination = mapped(anchor.getAttribute('href'));
    if (destination && destination !== location.pathname + location.search + location.hash) {
      if (window.ConfIATeacher?.canLeave() === false) {event.preventDefault(); event.stopImmediatePropagation(); return;}
      event.preventDefault(); event.stopImmediatePropagation(); location.assign(destination);
    }
  }, true);
  document.addEventListener('DOMContentLoaded', () => {
    if (location.pathname === api.page('/mobile/institutional')) {
      if (!/^#teacher\/(exams|submissions|students|transcriptions|analysis)$/.test(location.hash)) location.hash = '#teacher/exams';
      api.json('/institutional/me/context').then(context => {
        if (!context.schools?.length || !context.classrooms?.length) notice('Sua conta ainda não possui escola ou turma vinculada. Solicite o vínculo à instituição para acessar atividades e soluções da turma.');
      }).catch(error => {if (error.status === 401) expired(); else notice(error.message);});
    }
    // Native viewport changes can obscure fixed controls. No keyboard emulator is claimed.
    if (window.visualViewport) window.visualViewport.addEventListener('resize', () => {
      document.body.classList.toggle('mobile-keyboard', innerHeight - visualViewport.height > 150);
    });
  });
  async function checkSession() {
    if (api.native) document.documentElement.style.visibility = 'hidden';
    try {const user = await api.json('/auth/me'); if (user.role !== 'TEACHER') location.replace(api.page('/mobile/#login')); else document.documentElement.style.visibility = '';}
    catch (error) {if (error.status === 401) expired(); else if (api.native) location.replace(api.page('/mobile/?reason=verify#login')); else notice(error.message);}
  }
  if (api.native) {
    document.addEventListener('DOMContentLoaded', () => {
      checkSession();
      const replaceFiles = () => {
        for (const img of document.querySelectorAll('img[src]')) {
          const value = img.getAttribute('src');
          if (!/^\/(tme\/cases|tme\/exam-submissions|submissions)\//.test(value) || img.dataset.mobileFile === value) continue;
          img.dataset.mobileFile = value; img.removeAttribute('src');
          api.fileUrl(value).then(url => {if (img.isConnected) img.src = url;}).catch(error => {if (error.status === 401) expired();});
        }
      };
      new MutationObserver(replaceFiles).observe(document.body, {subtree:true,childList:true,attributes:true,attributeFilter:['src']});
      replaceFiles();
    });
    window.addEventListener('pagehide', () => {document.documentElement.style.visibility = 'hidden';});
  }
  document.addEventListener('visibilitychange', () => {if (api.native && document.hidden) document.documentElement.style.visibility = 'hidden'; else if (!document.hidden) checkSession();});
  window.addEventListener('pageshow', event => {if (event.persisted) {if (api.native) location.reload(); else checkSession();}});
})();
