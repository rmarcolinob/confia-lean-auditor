"""Real auth and API tests; temporary stores, no engine or paid provider calls."""
import base64
import io
import json
from pathlib import Path
import secrets
import time
import pytest
from fastapi.testclient import TestClient
from PIL import Image

@pytest.fixture
def setup(monkeypatch, tmp_path):
    from scripts.mobile.server import ROOT, STORES
    for name in STORES:
        monkeypatch.setenv('CONFIA_' + name + '_DIR', str(tmp_path / name.lower()))
    for key, value in {'CONFIA_LEAN_AUDITOR_ROOT': str(ROOT), 'CONFIA_ENV': 'development',
        'CONFIA_AUTH_ENABLED': '1', 'CONFIA_COOKIE_SECURE': '0', 'CONFIA_TME_DEMO_NO_AUTH': '0',
        'CONFIA_MOBILE_LOCAL': '1', 'CONFIA_DYNAMIC_DEMO_ENABLED': '0',
        'CONFIA_MOBILE_API_BASE_URL': 'http://testserver'}.items(): monkeypatch.setenv(key, value)
    from confia_lean_auditor.mobile_web import app
    from confia_lean_auditor.auth.dependencies import auth_store
    from confia_lean_auditor.auth.models import Role
    password = secrets.token_urlsafe(20)
    users = {}
    for name, role in [('teacher', Role.TEACHER), ('other', Role.TEACHER), ('student', Role.STUDENT), ('manager', Role.SCHOOL_MANAGER)]:
        users[name] = auth_store().create_user(login=name, display_name=name, role=role, password=password, tenant_id=name)
    with TestClient(app, headers={'Origin': 'http://testserver'}) as client:
        yield client, users, password

def login(client, password, name='teacher'):
    response = client.post('/auth/login', json={'login': name, 'password': password})
    assert response.status_code == 200
    return response

def test_session_cookie_login_logout(setup):
    c, users, password = setup
    assert c.get('/auth/me').status_code == 401
    response = login(c, password)
    cookie = response.headers['set-cookie']
    assert 'HttpOnly' in cookie and 'SameSite=lax' in cookie and 'Max-Age=28800' in cookie
    assert c.get('/auth/me').json()['user_id'] == users['teacher'].user_id
    token = c.cookies.get('confia_session')
    assert c.get('/mobile/workspace?view=new&mode=specialized').status_code == 200
    assert c.get('/mobile/workspace?view=new&mode=dynamic').status_code == 200
    assert c.post('/auth/logout').status_code == 204
    c.cookies.set('confia_session', token)
    assert c.get('/auth/me').status_code == 401

@pytest.mark.parametrize('role', ['student', 'manager'])
def test_non_teacher_denied_by_server(setup, role):
    c, _, password = setup; login(c, password, role)
    for route in ['/mobile/workspace', '/mobile/institutional', '/tme/home-summary', '/tme/cases', '/dynamic/problems']:
        assert c.get(route).status_code == 403, route

def test_invalid_and_expired_session(setup):
    c, users, _ = setup
    assert c.post('/auth/login', json={'login':'teacher','password':'invalid'}).status_code == 401
    from confia_lean_auditor.auth.dependencies import auth_store
    c.cookies.set('confia_session', auth_store().create_session(users['teacher'].user_id, lifetime=-1))
    assert c.get('/auth/me').status_code == 401
    r = c.get('/mobile/workspace', follow_redirects=False)
    assert r.status_code == 303 and r.headers['location'] == '/mobile/?reason=expired#login'

@pytest.mark.parametrize('origin', ['http://other.invalid', 'capacitor://localhost', 'https://localhost', 'http://testserver:8890', 'null'])
def test_csrf_and_native_origins_remain_denied(setup, origin):
    c, _, password = setup
    r = c.post('/auth/login', headers={'Origin':origin}, json={'login':'teacher','password':password})
    assert r.status_code == 403 and 'set-cookie' not in r.headers
    r = c.options('/auth/login', headers={'Origin':origin,'Access-Control-Request-Method':'POST'})
    assert 'access-control-allow-origin' not in r.headers

def test_missing_origin_rejected(setup):
    c, _, password = setup; c.headers.pop('origin')
    assert c.post('/auth/login', json={'login':'teacher','password':password}).status_code == 403

def test_protected_original_real_upload_and_ownership(setup):
    c, _, password = setup; login(c, password)
    image = io.BytesIO(); Image.new('RGB', (20, 20), 'white').save(image, format='PNG')
    r = c.post('/tme/direct-solutions', json={'problem_id':'TME2026P1','external_candidate_ref':'mobile-test',
        'solution':'Registro de teste de transporte, sem avaliação.',
        'original':{'media_type':'image/png','content_base64':base64.b64encode(image.getvalue()).decode()}})
    assert r.status_code == 201, r.text
    case_id = r.json()['case_id']
    path = f'/tme/cases/{case_id}/original-document'
    document = c.get(path)
    assert document.status_code == 200 and document.content == image.getvalue()
    login(c, password, 'other'); assert c.get(path).status_code == 403
    c.cookies.clear(); assert c.get(path).status_code == 401

def test_desktop_html_unchanged_and_real_empty_home(setup):
    c, _, password = setup
    from confia_lean_auditor.main import STATIC_DIR
    assert c.get('/').content == (STATIC_DIR/'login.html').read_bytes()
    login(c,password)
    assert c.get('/tme').content == (STATIC_DIR/'tme/index.html').read_bytes()
    desktop = c.get('/').text
    assert '/mobile/assets/' not in desktop and 'data-mobile=' not in desktop
    summary = c.get('/tme/home-summary').json()
    assert summary['counts'] == dict(pending=0,in_progress=0,inconclusive=0,finalized=0)
    assert summary['priority_cases'] == [] and summary['exam_progress'] == []
    assert c.get('/mobile/institutional').headers['cache-control'] == 'no-store'

def test_no_paid_inference(setup):
    c, _, password = setup; login(c,password)
    for route in ['/audit','/dynamic/problems/example/preparations','/tme/cases/example/recognize']:
        assert c.post(route,json={}).status_code == 503

def test_production_config_and_cookie_fail_closed(setup, monkeypatch):
    from confia_lean_auditor.mobile_web import config
    from confia_lean_auditor.auth.router import cookie_secure
    monkeypatch.setenv('CONFIA_ENV','production')
    with pytest.raises(RuntimeError): config()
    with pytest.raises(RuntimeError): cookie_secure()
    monkeypatch.setenv('CONFIA_COOKIE_SECURE','1')
    monkeypatch.setenv('CONFIA_MOBILE_API_BASE_URL','https://example.invalid')
    assert config()['apiBaseUrl'] == 'https://example.invalid' and cookie_secure()

def test_external_network_guard():
    from scripts.mobile.server import deny_external_connections
    with pytest.raises(PermissionError): deny_external_connections('socket.connect', (None, ('api.openai.com',443)))
    with pytest.raises(PermissionError): deny_external_connections('socket.connect', (None, ('8.8.8.8',443)))
    deny_external_connections('socket.connect', (None, ('127.0.0.1',8891)))
