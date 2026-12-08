"""Opt-in native namespace; no web-cookie fallback and no generic HTTP proxy."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import ValidationError
from .models import AuthUser, LoginRequest, Role
from .mobile_store import MobileSessionStore

PREFIX = '/mobile-api/v1'
ORIGIN = 'https://localhost'
POLICY = Path(__file__).resolve().parents[3] / 'mobile/teacher/native-routes.json'

def mobile_enabled():
    return os.environ.get('CONFIA_MOBILE_SESSION_ENABLED', '0') == '1'

def store():
    from .dependencies import auth_store
    return MobileSessionStore(auth_store().root / 'mobile')

@dataclass(frozen=True)
class MobilePrincipal:
    user: AuthUser
    expires_at: int

def create_mobile_api(web_app):
    from .dependencies import auth_enabled, auth_store
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @api.middleware('http')
    async def boundary(request: Request, call_next):
        if not mobile_enabled() or not auth_enabled():
            return JSONResponse({'detail':'Recurso móvel desativado.'}, status_code=404, headers={'Cache-Control':'no-store'})
        try:
            if 'cookie' in request.headers:
                raise HTTPException(400, 'Cookies não são aceitos na API móvel.')
            if request.headers.get('origin') != ORIGIN or request.headers.get('x-confia-client') != 'android':
                raise HTTPException(403, 'Origem móvel não autorizada.')
            relative = request.url.path.removeprefix(PREFIX)
            # No percent-encoded path separators, traversal or alternative spellings.
            raw = request.scope.get('raw_path', b'').split(b'?',1)[0]
            if b'%' in raw or '\\' in request.url.path or '//' in request.url.path or any(p in ('.','..') for p in request.url.path.split('/')):
                raise HTTPException(400, 'Caminho inválido.')
            if relative == '/auth/login' and request.method == 'POST':
                if 'authorization' in request.headers or 'x-confia-csrf' in request.headers:
                    raise HTTPException(400, 'Login não aceita sessão prévia.')
            else:
                header = request.headers.get('authorization', '')
                if not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43}', header):
                    raise HTTPException(401, 'Autenticação móvel necessária.')
                token = header[7:]; record = store().lookup(token)
                if not record: raise HTTPException(401, 'Sessão móvel inválida ou expirada.')
                user = auth_store().get_user(record['user_id'])
                if not user or not user.active:
                    store().revoke(token)
                    raise HTTPException(401, 'Sessão móvel inválida ou expirada.')
                if user.role != Role.TEACHER:
                    store().revoke(token)
                    raise HTTPException(403, 'Acesso exclusivo do professor.')
                if request.method not in {'GET', 'HEAD', 'OPTIONS'} and not store().valid_csrf(record, request.headers.get('x-confia-csrf')):
                    raise HTTPException(403, 'Prova CSRF móvel inválida.')
                request.scope['_confia_mobile_principal'] = MobilePrincipal(user, record['expires_at'])
                request.state.mobile_token = token
            response = await call_next(request)
        except HTTPException as error:
            response = JSONResponse({'detail':error.detail}, status_code=error.status_code, headers=error.headers)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @api.post('/auth/login')
    async def login(request: Request):
        if request.headers.get('content-type','').split(';')[0].strip() != 'application/json':
            raise HTTPException(415, 'Use application/json.')
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 4096: raise HTTPException(401, 'Credenciais inválidas.')
        try: credentials = LoginRequest.model_validate_json(bytes(data))
        except (ValueError, ValidationError): raise HTTPException(401, 'Credenciais inválidas.') from None
        store().login_attempt(credentials.login, request.client.host if request.client else 'unknown')
        user = auth_store().authenticate(credentials.login, credentials.password)
        if user is None: raise HTTPException(401, 'Credenciais inválidas.')
        if user.role != Role.TEACHER: raise HTTPException(403, 'Acesso exclusivo do professor.')
        return {**store().issue(user.user_id), 'user':user.model_dump(mode='json')}

    @api.get('/auth/me')
    def me(request: Request):
        principal = request.scope['_confia_mobile_principal']
        return {'user':principal.user.model_dump(mode='json'), 'expires_at':principal.expires_at}

    @api.post('/auth/logout', status_code=204)
    def logout(request: Request):
        store().revoke(request.state.mobile_token)
        return Response(status_code=204)

    # Reuse each existing APIRoute, including dependencies, validation and ownership.
    # No dispatch by user-supplied URL, no forwarding over HTTP, no engine copies.
    available = {(method, route.path):route for route in web_app.routes if isinstance(route, APIRoute)
                 for method in route.methods}
    for entry in json.loads(POLICY.read_text()):
        key = (entry['method'], entry['path'])
        if key not in available: raise RuntimeError('Mobile route not found: ' + str(key))
        api.router.routes.append(available[key])
    return api
