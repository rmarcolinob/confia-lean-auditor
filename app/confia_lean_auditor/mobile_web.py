"""Opt-in mobile composition. Importing main.py alone preserves the desktop app."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from contextlib import asynccontextmanager
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from confia_lean_auditor.main import app as web_app, STATIC_DIR
from confia_lean_auditor.auth.dependencies import optional_user, same_origin
from confia_lean_auditor.auth.models import Role
from confia_lean_auditor.mobile_documents import compose

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'mobile/teacher/src'
web_app.mount('/mobile/assets', StaticFiles(directory=WEB), name='mobile-assets')

def config():
    base = os.environ.get('CONFIA_MOBILE_API_BASE_URL', '')
    parsed = urlsplit(base)
    production = os.environ.get('CONFIA_ENV') == 'production'
    if base and (parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username
                 or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/')):
        raise RuntimeError('Backend deve ser uma origem HTTP(S), sem caminho ou credenciais.')
    if production and base and parsed.scheme != 'https':
        raise RuntimeError('Backend de produção exige HTTPS.')
    return {'apiBaseUrl': base.rstrip('/'), 'environment': 'production' if production else 'development',
            'transport': 'same-origin-session', 'nativeSessionReady': False}

def response_html(html, status_code=200):
    return HTMLResponse(html, status_code=status_code, headers={'Cache-Control': 'no-store'})

def teacher_gate(request):
    user = optional_user(request)
    if user is None:
        return RedirectResponse('/mobile/?reason=expired#login', status_code=303)
    if user.role != Role.TEACHER:
        return response_html('<!doctype html><html lang="pt-BR"><meta name="viewport" content="width=device-width">'
            '<title>Acesso restrito — ConfIA</title><h1>Acesso exclusivo do professor</h1>'
            '<p>Esta conta não tem autorização docente.</p><a href="/mobile/#login">Voltar ao acesso</a></html>', 403)
    return None

@web_app.get('/mobile/config.js', include_in_schema=False)
def mobile_config():
    return Response('window.ConfiaMobileConfig=' + json.dumps(config()) + ';', media_type='application/javascript',
                    headers={'Cache-Control': 'no-store'})

@web_app.get('/mobile/', include_in_schema=False)
def mobile_entry():
    return response_html((WEB / 'index.html').read_text())

@web_app.get('/mobile/workspace', include_in_schema=False)
def mobile_workspace(request: Request):
    denied = teacher_gate(request)
    if denied is not None: return denied
    return response_html(compose(STATIC_DIR / 'tme/index.html'))

@web_app.get('/mobile/institutional', include_in_schema=False)
def mobile_institutional(request: Request):
    denied = teacher_gate(request)
    if denied is not None: return denied
    return response_html(compose(STATIC_DIR / 'index.html', institutional=True))

if os.environ.get('CONFIA_MOBILE_LOCAL') == '1':
    @web_app.get('/mobile/runtime', include_in_schema=False)
    def local_runtime():
        return {'pid': os.getpid(), 'root': str(ROOT), 'port': 8891, 'paid_ai': False, 'mobile_session_enabled': os.environ.get('CONFIA_MOBILE_SESSION_ENABLED', '0') == '1'}

    @web_app.middleware('http')
    async def development_inference_guard(request: Request, call_next):
        # Guard applies to this local process only; no engine or auth contract changes.
        user = optional_user(request) if request.method not in ('GET', 'HEAD', 'OPTIONS') else None
        if user is not None and user.role == Role.TEACHER and same_origin(request) and (
            request.url.path == '/audit' or re.search(
                r'/(recognize|recognition-preview|audits|preparations|corrections|rubric-suggestion|independent-reviews|reconciliations)(/|$)',
                request.url.path)):
            return JSONResponse({'detail': 'Inferência desabilitada neste ambiente local. Nenhuma correção foi executada.'},
                                status_code=503, headers={'Cache-Control': 'no-store'})
        return await call_next(request)

# Separate ASGI namespace: the web app and its cookie/Origin middleware stay intact.
from confia_lean_auditor.auth.mobile_transport import create_mobile_api
@asynccontextmanager
async def mobile_lifespan(_app):
    async with web_app.router.lifespan_context(web_app):
        yield

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=mobile_lifespan)
app.mount('/mobile-api/v1', create_mobile_api(web_app))
app.mount('/', web_app)
