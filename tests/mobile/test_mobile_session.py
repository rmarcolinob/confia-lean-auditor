"""PYTEST_DONT_REWRITE. Real mobile API, temporary stores, controlled clock; no Android runtime claim."""
import base64
import io
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from test_mobile_web import setup

PREFIX='/mobile-api/v1'
NATIVE={'Origin':'https://localhost','X-Confia-Client':'android'}

class Context(SimpleNamespace):
    def __repr__(self): return '<isolated mobile test context; credentials suppressed>'

@pytest.fixture
def m(setup, monkeypatch):
    web, users, password=setup
    monkeypatch.setenv('CONFIA_MOBILE_SESSION_ENABLED','1')
    native=TestClient(web.app,headers=NATIVE)
    yield Context(web=web,native=native,users=users,password=password)
    native.close()

def session(m,name='teacher'):
    r=m.native.post(PREFIX+'/auth/login',json={'login':name,'password':m.password})
    assert r.status_code==200
    return r.json()

def headers(s,csrf=True):
    h={'Authorization':'Bearer '+s['token']}
    if csrf:h['X-Confia-CSRF']=s['csrf']
    return h

def modify_user(m,name,**values):
    from confia_lean_auditor.auth.dependencies import auth_store
    store=auth_store()
    with store._locked():
        data=store._read('users.json');data[name].update(values);store._write('users.json',data)

def test_flag_default_and_disabled_blocks_issue_and_use(m,monkeypatch):
    s=session(m)
    monkeypatch.delenv('CONFIA_MOBILE_SESSION_ENABLED')
    assert m.native.get(PREFIX+'/auth/me',headers=headers(s)).status_code==404
    assert m.native.post(PREFIX+'/auth/login',json={'login':'teacher','password':m.password}).status_code==404
    monkeypatch.setenv('CONFIA_MOBILE_SESSION_ENABLED','0')
    assert m.native.post(PREFIX+'/auth/logout',headers=headers(s)).status_code==404

def test_valid_session_hash_storage_and_no_cookie(m):
    s=session(m)
    from confia_lean_auditor.auth.mobile_transport import store
    data=(store().root/'sessions.json').read_text()
    if s['token'] in data or s['csrf'] in data or m.password in data:raise AssertionError('Secret was persisted in mobile session store')
    record=store().lookup(s['token'])
    assert record['expires_at']-record['created_at']==28800
    assert len(s['token'])==43 and len(s['csrf'])==43 and s['token']!=s['csrf']
    assert not m.native.cookies
    r=m.native.get(PREFIX+'/auth/me',headers=headers(s))
    assert r.status_code==200 and r.json()['user']['role']=='TEACHER'
    assert r.headers['cache-control']=='no-store' and 'set-cookie' not in r.headers
    assert m.native.get(PREFIX+'/tme/home-summary',headers=headers(s)).status_code==200

@pytest.mark.parametrize('name',['student','manager'])
def test_non_teacher_not_issued_session(m,name):
    assert m.native.post(PREFIX+'/auth/login',json={'login':name,'password':m.password}).status_code==403
    from confia_lean_auditor.auth.mobile_transport import store
    assert not (store().root/'sessions.json').exists()

def test_invalid_login_rate_limit_and_window(m,monkeypatch):
    from confia_lean_auditor.auth import mobile_store
    now=[1900000000];monkeypatch.setattr(mobile_store.time,'time',lambda:now[0])
    for _ in range(5):
        r=m.native.post(PREFIX+'/auth/login',json={'login':'teacher','password':'invalid-test-input'})
        assert r.status_code==401 and 'token' not in r.json()
    r=m.native.post(PREFIX+'/auth/login',json={'login':'teacher','password':m.password})
    assert r.status_code==429 and r.headers['retry-after']=='60'
    now[0]+=61
    assert m.native.post(PREFIX+'/auth/login',json={'login':'teacher','password':m.password}).status_code==200

@pytest.mark.parametrize('values,status',[({'active':False},401),({'role':'STUDENT'},403)])
def test_current_user_status_and_role_invalidate(m,values,status):
    s=session(m);modify_user(m,'teacher',**values)
    assert m.native.get(PREFIX+'/auth/me',headers=headers(s)).status_code==status
    from confia_lean_auditor.auth.mobile_transport import store
    assert store().lookup(s['token']) is None
    assert m.native.post(PREFIX+'/auth/login',json={'login':'teacher','password':m.password}).status_code==status

def test_absolute_expiration_never_slides(m,monkeypatch):
    from confia_lean_auditor.auth import mobile_store
    now=[1900000000];monkeypatch.setattr(mobile_store.time,'time',lambda:now[0])
    s=session(m);expires=s['expires_at']
    now[0]+=28799
    r=m.native.get(PREFIX+'/auth/me',headers=headers(s));assert r.status_code==200 and r.json()['expires_at']==expires
    now[0]+=1
    assert m.native.get(PREFIX+'/auth/me',headers=headers(s)).status_code==401

def test_logout_revokes_only_mobile_session_and_web_still_enforces_origin(m):
    assert m.web.post('/auth/login',json={'login':'teacher','password':m.password}).status_code==200
    s=session(m)
    assert m.native.post(PREFIX+'/auth/logout',headers=headers(s)).status_code==204
    assert m.native.get(PREFIX+'/auth/me',headers=headers(s)).status_code==401
    assert m.web.get('/auth/me').status_code==200
    assert m.web.post('/auth/logout',headers={'Origin':'https://localhost'}).status_code==403
    assert m.web.post('/auth/logout').status_code==204
    assert m.web.get('/auth/me').status_code==401

def test_csrf_is_session_bound_and_cookie_cannot_substitute(m):
    a=session(m);b=session(m,'other')
    assert m.native.post(PREFIX+'/auth/logout',headers=headers(a,False)).status_code==403
    bad=headers(a);bad['X-Confia-CSRF']=b['csrf']
    assert m.native.post(PREFIX+'/auth/logout',headers=bad).status_code==403
    assert m.native.get(PREFIX+'/auth/me',headers=headers(a)).status_code==200
    assert m.native.get(PREFIX+'/auth/me',headers={'Cookie':'confia_session=not-a-mobile-session'}).status_code==400
    assert m.native.get(PREFIX+'/auth/me',headers={**headers(a),'Cookie':''}).status_code==400
    assert m.web.get('/auth/me',headers=headers(a)).status_code==401
    assert m.native.options(PREFIX+'/auth/login',headers={'Access-Control-Request-Method':'POST'}).headers.get('access-control-allow-origin') is None

def test_origin_and_unknown_operations_are_rejected(m):
    s=session(m)
    assert m.native.post(PREFIX+'/auth/logout',headers={**headers(s),'Origin':'http://localhost:8891'}).status_code==403
    assert m.native.get(PREFIX+'/auth/me',headers={**headers(s),'X-Confia-Client':'web'}).status_code==403
    for path in ['/audit','/auth/refresh','/dynamic/self-study','/dynamic/student/activities/example']:
        assert m.native.get(PREFIX+path,headers=headers(s)).status_code==404
    assert m.native.post(PREFIX+'/tme/cases/example/audits',headers=headers(s),json={}).status_code==405

def test_protected_file_actual_fixture_and_ownership(m):
    a=session(m);b=session(m,'other')
    image=io.BytesIO();Image.new('RGB',(20,20),'white').save(image,format='PNG')
    body={'problem_id':'TME2026P1','external_candidate_ref':'mobile-session-test',
          'solution':'Fixture de transporte, sem avaliação.',
          'original':{'media_type':'image/png','content_base64':base64.b64encode(image.getvalue()).decode()}}
    assert m.native.post(PREFIX+'/tme/direct-solutions',json=body,headers=headers(a,False)).status_code==403
    r=m.native.post(PREFIX+'/tme/direct-solutions',json=body,headers=headers(a));assert r.status_code==201
    path=PREFIX+'/tme/cases/'+r.json()['case_id']+'/original-document'
    assert m.native.get(path,headers=headers(a)).status_code==200
    assert m.native.get(path,headers=headers(b)).status_code==403
    assert m.native.get(path).status_code==401

def test_institutional_scope_and_assignment_revocation(m):
    from confia_lean_auditor.institutional.models import InstitutionalData,Network,School,Classroom,TeacherAssignment
    from confia_lean_auditor.institutional.store import institutional_store,current_academic_year
    year=current_academic_year()
    data=InstitutionalData(networks=[Network(network_id=n,name=n) for n in ('north','south')],
        schools=[School(school_id=n,network_id=n,name=n,code=n,municipality='Teste') for n in ('north','south')],
        classrooms=[Classroom(classroom_id=n,school_id=n,name=n,grade='3',shift='Manhã',academic_year=year) for n in ('north','south')],
        teacher_assignments=[TeacherAssignment(teacher_user_id=m.users[u].user_id,school_id=n,classroom_id=n,academic_year=year) for u,n in [('teacher','north'),('other','south')]])
    institutional_store().replace(data)
    s=session(m)
    assert m.native.get(PREFIX+'/institutional/schools/north/classrooms',headers=headers(s)).status_code==200
    assert m.native.get(PREFIX+'/institutional/schools/south/classrooms',headers=headers(s)).status_code==403
    assert m.native.get(PREFIX+'/institutional/classrooms/south/students',headers=headers(s)).status_code==403
    data.teacher_assignments[0].active=False;institutional_store().replace(data)
    assert m.native.get(PREFIX+'/institutional/schools/north/classrooms',headers=headers(s)).status_code==403
    assert m.native.get(PREFIX+'/institutional/me/context',headers=headers(s)).json()['schools']==[]
