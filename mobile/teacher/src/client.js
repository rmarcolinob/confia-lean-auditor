/* Transport boundary: the existing cookie/CSRF contract is kept intact. */
(function (root) {
  'use strict';
  const config = root.ConfiaMobileConfig || {};
  const rawFetch = root.fetch.bind(root);
  const native = Boolean(config.nativeSessionEnabled && root.Capacitor?.isNativePlatform?.() && root.Capacitor?.getPlatform?.() === 'android');
  const plugin = native ? root.Capacitor?.Plugins?.ConfiaSession : null;
  let transportGeneration = 0;
  const files = new Set();
  function clearFiles() { for (const url of files) URL.revokeObjectURL(url); files.clear(); }
  async function nativeRequest(path, options) {
    if (!plugin) throw new ApiError('Transporte Android indisponível.', 0);
    const method = options.method || 'GET';
    if (path === '/auth/logout' && method === 'POST') {
      ++transportGeneration; clearFiles();
      let result;
      try { result = await plugin.logout(); }
      catch { result = {remoteConfirmed: false}; }
      return new Response(JSON.stringify(result), {status: 200, headers: {'Content-Type':'application/json'}});
    }
    if (path === '/auth/login') ++transportGeneration;
    const current = transportGeneration;
    const result = path === '/auth/login' && method === 'POST'
      ? await plugin.login(JSON.parse(options.body))
      : await plugin.request({path, method, body: options.body ?? null});
    if (current !== transportGeneration) throw new ApiError('Solicitação cancelada.', 499);
    if (result.status === 401 || (result.status === 403 && path === '/auth/me')) {++transportGeneration; clearFiles();}
    if (result.file) {
      const response = await rawFetch(root.Capacitor.convertFileSrc(result.file), {cache:'no-store'});
      const blob = await response.blob();
      if (current !== transportGeneration) throw new ApiError('Solicitação cancelada.', 499);
      return new Response(blob, {status:result.status, headers:{'Content-Type':result.contentType}});
    }
    return new Response(result.status === 204 ? null : result.body, {status:result.status, headers:{'Content-Type':'application/json'}});
  }
  async function fileUrl(path) {
    const current = transportGeneration;
    const result = await request(path); if (!result.ok) throw new ApiError('Arquivo indisponível.', result.status);
    const blob = await result.blob();
    if (current !== transportGeneration) throw new ApiError('Solicitação cancelada.', 499);
    const url = URL.createObjectURL(blob); files.add(url); return url;
  }
  class ApiError extends Error { constructor(message, status) { super(message); this.status = status; } }
  function url(path) {
    const base = new URL(config.apiBaseUrl || root.location.origin);
    if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password) throw new ApiError('Endereço do servidor inválido.', 0);
    // Cross-origin/native sessions require an approved backend contract first.
    if (base.origin !== root.location.origin) throw new ApiError('Este ambiente exige aplicativo e API na mesma origem. A sessão nativa ainda não está habilitada.', 0);
    return new URL(path, base).href;
  }
  async function request(path, options = {}) {
    if (native) {try {return await nativeRequest(path, options);} catch(error) {if (error instanceof ApiError) throw error; throw new ApiError(error.message || 'Não foi possível conectar ao servidor.', 0);}}
    const abort = new AbortController();
    const timer = setTimeout(() => abort.abort(), 15000);
    try {
      return await rawFetch(url(path), {...options, credentials: 'same-origin', cache: 'no-store', signal: options.signal || abort.signal});
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError('Não foi possível conectar ao servidor. Verifique sua conexão e tente novamente.', 0);
    } finally { clearTimeout(timer); }
  }
  async function json(path, options) {
    const response = await request(path, options);
    const data = await response.json().catch(() => null);
    if (!response.ok) throw new ApiError(typeof data?.detail === 'string' ? data.detail : 'Não foi possível concluir a solicitação.', response.status);
    return data;
  }
  const routes = {
    home: '/mobile/', specialized: '/mobile/workspace?view=new&mode=specialized',
    dynamic: '/mobile/workspace?view=new&mode=dynamic', activities: '/mobile/institutional#teacher/exams',
    cases: '/mobile/workspace?view=queue', results: '/mobile/workspace?view=results', exams: '/mobile/workspace?view=exams',
    received: '/mobile/institutional#teacher/submissions', new: '/mobile/workspace?view=new'
  };
  // Only page paths differ in the Android asset bundle; HTTP keeps its routes.
  function page(value) {
    const target = new URL(value, root.location.href);
    if (target.origin !== root.location.origin) return value;
    target.pathname = (config.pages || {})[target.pathname] || target.pathname;
    return target.pathname + target.search + target.hash;
  }
  function navigate(view, params = {}) {
    const destination = new URL(view === 'new' && params.mode ? routes[params.mode] : routes[view] || routes.home, root.location.origin);
    if (params.exam && ['cases', 'exams'].includes(view)) destination.searchParams.set('exam', params.exam);
    root.location.assign(page(destination.pathname + destination.search + destination.hash));
  }
  root.ConfiaMobile = {request, json, routes, navigate, page, ApiError, native, fileUrl};
})(window);
