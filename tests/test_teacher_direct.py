"""Real authenticated direct intake and engines; providers OFF, no simulated opinions."""
import base64
import json
from decimal import Decimal
from pathlib import Path
import pytest
from test_core_auth import auth_case, PASSWORD
from confia_lean_auditor.auth.models import Role
from confia_lean_auditor.submissions.text_source import DIRECT_CONFIRMATION
from test_tme_accepted_integration import solution_for, FULL


@pytest.fixture
def direct(auth_case, monkeypatch):
    store, users, factory, root = auth_case
    for key, folder in [('CONFIA_TME_CASES_DIR','cases'),('CONFIA_DYNAMIC_DIR','dynamic'),
                        ('CONFIA_TME_EXAMS_DIR','exams'),('CONFIA_TME_INDEX_DIR','index')]:
        monkeypatch.setenv(key,str(root/folder))
    monkeypatch.setenv('CONFIA_DYNAMIC_POLICY','dynamic-semantic.v1')
    monkeypatch.setenv('CONFIA_SPECIALIZED_POLICY','semantic-b-minimal.v1')
    monkeypatch.setenv('CONFIA_SEMANTIC_LLM_ENABLED','0')
    monkeypatch.setenv('CONFIA_DYNAMIC_LLM_ENABLED','0')
    # No classroom assignment or institutional publication for this teacher.
    store.create_user(login='direct.teacher',display_name='Professor direto sintético',role=Role.TEACHER,
                      password=PASSWORD,tenant_id='direct-school',classroom_ids=[])
    return factory('direct.teacher'), factory, root


def post(client, url, body, status=200):
    response=client.post(url,json=body)
    assert response.status_code==status,response.text
    return response.json()


def receive(client, problem, text, original=None, *, tme_item_id=None, tme_diagrams=None):
    body=dict(problem_id=problem,external_candidate_ref='SYNTHETIC-DIRECT',solution=text,allow_preparation_review=True)
    if original:body['original']=original
    if tme_item_id is not None:body['tme_item_id']=tme_item_id
    if tme_diagrams is not None:body['tme_diagrams']=tme_diagrams
    return post(client,'/tme/direct-solutions',body,201)


def history(client, case):
    base=f"/tme/cases/{case['case_id']}"
    rows=client.get(base+'/transcriptions').json()
    tid=rows[0]['transcription']['transcription_id']
    return base,tid,client.get(base+'/transcriptions/'+tid).json()


def audit(client,case):
    base,tid,h=history(client,case);revision=h['revisions'][-1]['revision_number']
    # No audit run exists before explicit confirmation.
    assert client.get(base+'/audits').json()==[]
    accepted=post(client,f'{base}/transcriptions/{tid}/accept',dict(revision_number=revision,acceptance_note=DIRECT_CONFIRMATION))
    run=post(client,base+'/audits',dict(transcription_id=tid,revision_number=revision,acceptance_id=accepted['acceptance']['acceptance_id']))
    assert run['status']=='COMPLETED',run
    return run


def test_specialized_real_lean_direct_and_reload(direct):
    client,factory,root=direct
    solutions=solution_for(1,FULL[1])
    text='\n\n'.join(f'[{item}]\n'+(value if isinstance(value,str) else value.get('text','')) for item,value in solutions.items())
    case=receive(client,'TME2026P1',text)
    run=audit(client,case)
    assert run['result']['score'] is not None
    checks=[fact['student_check'] for fact in run['result']['bridge']['auditor']['facts'] if fact.get('student_check')]
    assert checks and all(check['status']=='verified' and check['compiled'] for check in checks)
    assert run['result']['score']==run['result']['max_score']==20
    assert run['result']['context']['use_lean'] is True
    resumed=factory('direct.teacher')
    assert resumed.get(f"/tme/cases/{case['case_id']}/original-text").json()['text']==text
    saved=resumed.get(f"/tme/cases/{case['case_id']}/audits").json()
    assert saved[0]['audit_run_id']==run['audit_run_id']
    (root/'specialized-result.json').write_text(json.dumps(run,ensure_ascii=False,indent=2))


def test_dynamic_manual_rubric_real_grader_provider_off(direct):
    client,factory,root=direct
    d=post(client,'/dynamic/problems',dict(statement='Resolva nos reais: 2y² - 14y + 24 = 0. Justifique.',max_score='10',correction_mode='DYNAMIC'),201)
    pid=d['problem']['problem_id']
    assert client.post('/tme/direct-solutions',json=dict(problem_id=pid,external_candidate_ref='NO-APPROVAL',solution='y=3')).status_code==409
    from test_dynamic_dy3 import CRITERIA, FACTOR
    d=post(client,f'/dynamic/problems/{pid}/rubrics',dict(expected_revision=d['revision'],statement_version=1,max_score='10',criteria=CRITERIA),201)
    d=post(client,f"/dynamic/problems/{pid}/rubrics/{d['rubrics'][-1]['rubric_id']}/approve",dict(expected_revision=d['revision'],acknowledge_warnings=True))
    case=receive(client,pid,FACTOR);run=audit(client,case)
    assert run['engine_mode']=='DYNAMIC'
    base=f"/dynamic/attempts/{case['case_id']}/audits/{run['audit_run_id']}"
    review=post(client,base+'/independent-reviews',dict(execution_key='teacher-simplified'),201)
    rec=post(client,base+'/reconciliations',dict(independent_review_id=review['review']['review_id']),201)
    assert rec['reconciliation']['review_required']
    assert run['result']['score'] is None
    assert rec['reconciliation']['reconciled_suggested_score'] is None
    assert client.get(f"/tme/cases/{case['case_id']}/decision").json() is None
    resumed=factory('direct.teacher')
    assert resumed.get(base+'/reconciliations').json()[0]['reconciliation']==rec['reconciliation']
    # Explicit HUMAN decision on synthetic evidence, never an automatic LLM score.
    rec_data=rec['reconciliation']
    reasons=[('method','4','A divisão por 2 e a fatoração (y-3)(y-4) preservam a equação.'),('roots','3','A fatoração apresentada fornece explicitamente as raízes 3 e 4.'),('check','3','A solução apresenta as duas substituições, ambas com resultado zero.')]
    decision=post(client,f"/tme/cases/{case['case_id']}/decision",dict(audit_run_id=run['audit_run_id'],reconciliation_id=rec_data['reconciliation_id'],max_points='10',final_points='10',override_reason='Conferência matemática humana dos três critérios, com provider desligado.',adjudication=dict(rubric_sha256=rec_data['context']['rubric_sha256'],criteria=[dict(criterion_id=cid,final_points=points,justification=why) for cid,points,why in reasons])),201)
    assert decision['suggested_points'] is None
    assert decision['review_required_snapshot'] is True
    assert float(decision['final_points'])==10
    assert client.get(base+'/reconciliations').json()[0]['reconciliation']==rec_data
    (root/'dynamic-result.json').write_text(json.dumps(dict(run=run,review=review,reconciliation=rec),ensure_ascii=False,indent=2))


def test_original_integrity_scope_confirmation_and_revision(direct):
    from test_tme_full_exam import png
    client,factory,root=direct
    raw=png('blue');original=dict(media_type='image/png',content_base64=base64.b64encode(raw).decode())
    case=receive(client,'TME2026P1','[a]\nx=2',original)
    base,tid,h=history(client,case)
    assert client.get(base+'/original-document').content==raw
    assert factory('teacher.a').get(base+'/original-document').status_code==403
    assert factory('student.a').post('/tme/direct-solutions',json={}).status_code==403
    # Technical acceptance is not the explicit confirmation required by direct intake.
    accepted=post(client,f'{base}/transcriptions/{tid}/accept',dict(revision_number=1))
    request=dict(transcription_id=tid,revision_number=1,acceptance_id=accepted['acceptance']['acceptance_id'])
    assert client.post(base+'/audits',json=request).status_code==409
    # A new revision must receive a new explicit confirmation.
    post(client,f'{base}/transcriptions/{tid}/revisions',dict(based_on_revision_number=1,segments=[dict(segment_id='new',page_index=0,order=0,kind='text',text='[a]\nx=3')]),201)
    assert client.get(base+'/audits').json()==[]
    original_path=root/'submissions'/case['submission_id']/'original_1.bin'
    original_path.write_bytes(b'changed')
    assert client.get(base+'/original-document').status_code==409


def test_invalid_original_rejected_before_case_creation(direct):
    client,_,_=direct
    before=client.get('/tme/cases').json()
    response=client.post('/tme/direct-solutions',json=dict(problem_id='TME2026P1',external_candidate_ref='INVALID',solution='x=2',original=dict(media_type='image/png',content_base64=base64.b64encode(b'not an image').decode())))
    assert response.status_code==422
    assert client.get('/tme/cases').json()==before


@pytest.mark.parametrize('media_type',['application/pdf','image/jpeg'])
def test_supported_originals_preserved_without_recognition(direct,media_type):
    from test_tme_full_exam import pdf
    from io import BytesIO
    from PIL import Image
    client,_,_=direct
    if media_type=='application/pdf':raw=pdf(2)
    else:
        stream=BytesIO();Image.new('RGB',(20,20),'white').save(stream,format='JPEG');raw=stream.getvalue()
    case=receive(client,'TME2026P1','[a]\nTexto transcrito manualmente.',dict(media_type=media_type,content_base64=base64.b64encode(raw).decode()))
    response=client.get(f"/tme/cases/{case['case_id']}/original-document")
    assert response.status_code==200 and response.content==raw
    assert response.headers['content-type'].startswith(media_type)
    _,_,h=history(client,case)
    assert not h['acceptances'] and h['transcription']['source']=='manual'


@pytest.mark.parametrize('n',range(1,6))
def test_all_five_prepared_problems_accept_item_scope_audit_and_human_final(direct,n):
    """No P1-only route: source, pauta, audit, provenance and decision all work."""
    from confia_lean_auditor.tme.accepted_audit import pauta_for
    client, _, _ = direct
    pid=f'TME2026P{n}'
    config=pauta_for(pid)
    chosen=config.items[-1]
    # Deliberately incomplete: no synthetically invented student mathematics.
    case=receive(client,pid,'Não desenvolvi a solução do item.',tme_item_id=chosen.id)
    base,tid,h=history(client,case)
    segments=h['revisions'][-1]['segments']
    assert len(segments)==1 and segments[0]['tme_item_id']==chosen.id
    run=audit(client,case)
    assert run['result']['problem_id']==pid
    assert run['result']['context']['semantic_policy']=='semantic-b-minimal.v1'
    items=run['result']['assessment']['items']
    assert [i['item_id'] for i in items]==[i.id for i in config.items]
    selected=next(i for i in items if i['item_id']==chosen.id)
    assert Decimal(str(selected['max_points']))==chosen.max_points
    # The teacher can always finish with a justified scoped human judgment
    # when the engine cannot conclude; do not convert unknown into zero.
    body=dict(audit_run_id=run['audit_run_id'],tme_item_id=chosen.id,
              max_points=str(chosen.max_points),final_points='0',
              override_reason='Revisão humana da resposta efetivamente apresentada.')
    response=client.post(base+'/decision',json=body)
    assert response.status_code==201,response.text
    final=response.json()
    assert final['tme_item_id']==chosen.id
    assert Decimal(final['max_points'])==chosen.max_points
    assert Decimal(final['final_points'])==0
    assert client.get(base+'/decision').json()==final


@pytest.mark.parametrize('n',[2,3,4])
def test_direct_rejects_item_d_when_pauta_only_contains_abc(direct,n):
    client,_,_=direct
    before=client.get('/tme/cases').json()
    result=client.post('/tme/direct-solutions',json=dict(
        problem_id=f'TME2026P{n}',external_candidate_ref='WRONG-SCOPE',
        solution='Não resolvido',tme_item_id='d'))
    assert result.status_code==422
    assert client.get('/tme/cases').json()==before


@pytest.mark.parametrize('n',range(1,6))
def test_all_five_accept_image_preserved_with_confirmed_manual_reading(direct,n):
    """A preserved photo + human text is real correction, not claimed OCR."""
    from test_tme_full_exam import png
    client,_,_=direct
    original_bytes=png('blue')
    original=dict(media_type='image/png',
                  content_base64=base64.b64encode(original_bytes).decode())
    case=receive(client,f'TME2026P{n}',
        '[a] Resposta transcrita e conferida pelo professor.',original)
    base,tid,h=history(client,case)
    assert h['transcription']['source']=='manual'
    assert not h['acceptances']
    assert client.get(base+'/original-document').content==original_bytes
    run=audit(client,case)
    assert run['status']=='COMPLETED'
    assert run['source']['provenance']['revision']['segments'][0]['text'].startswith('[a]')


def _verified_p2_drawing():
    from test_tme_accepted_integration import CASES
    diagram=CASES[2]['a_text_plus_diagram']['solution']['a']['diagrams'][0].copy()
    diagram['source']=dict(source_ref='original_1.bin',image_ref='original_1.bin',
                           page_index=0,confirmed=True,origin='student')
    return diagram


def test_p2_confirmed_image_diagram_is_graded_from_real_structured_source(direct):
    """P2 drawing is a confirmed transcription, not a model-made image guess."""
    from test_tme_full_exam import png
    from test_tme_accepted_integration import CASES
    client, _, _ = direct
    raw=png('blue')
    original=dict(media_type='image/png',
                  content_base64=base64.b64encode(raw).decode())
    source=CASES[2]['a_text_plus_diagram']['solution']['a']
    diagram=_verified_p2_drawing()
    case=receive(client,'TME2026P2',source['text'],original,
                 tme_item_id='a',tme_diagrams=[diagram])
    base,tid,h=history(client,case)
    segment=h['revisions'][-1]['segments'][0]
    assert segment['tme_item_id']=='a'
    saved_diagram=segment['tme_diagrams'][0]
    assert saved_diagram['state']['center']==diagram['state']['center']
    assert saved_diagram['state']['positions']==diagram['state']['positions']
    assert saved_diagram['source']['confirmed'] is True
    assert saved_diagram['source']['source_ref']=='original_1.bin'
    assert client.get(base+'/original-document').content==raw
    run=audit(client,case)
    assert run['result']['context']['use_lean'] is True
    item=next(i for i in run['result']['assessment']['items'] if i['item_id']=='a')
    assert item['status']=='decided'
    assert float(item['points_awarded'])==5
    records=[r for r in run['result']['bridge']['auditor']['records']
             if r['claim_type']=='diagram_state']
    assert len(records)==1
    assert records[0]['source']['confirmed'] is True
    assert records[0]['source']['origin']=='student'


@pytest.mark.parametrize('change',[
    'missing_original','wrong_problem','wrong_item','unconfirmed',
    'wrong_source_ref','wrong_page','pdf',
])
def test_p2_structured_diagram_cannot_be_fabricated_or_misbound(direct,change):
    from test_tme_full_exam import png,pdf
    client, _, _ = direct
    diagram=_verified_p2_drawing()
    raw=pdf(2) if change=='pdf' else png('blue')
    original=dict(media_type='application/pdf' if change=='pdf' else 'image/png',
                  content_base64=base64.b64encode(raw).decode())
    body=dict(problem_id='TME2026P2',external_candidate_ref='BAD-DIAGRAM',
              tme_item_id='a',solution='Informações matemáticas do desenho.',
              original=original,tme_diagrams=[diagram])
    if change=='missing_original':body.pop('original')
    elif change=='wrong_problem':body['problem_id']='TME2026P3'
    elif change=='wrong_item':body['tme_item_id']='b'
    elif change=='unconfirmed':body['tme_diagrams'][0]['source']['confirmed']=False
    elif change=='wrong_source_ref':body['tme_diagrams'][0]['source']['source_ref']='not-the-original'
    elif change=='wrong_page':body['tme_diagrams'][0]['source']['page_index']=7
    before=client.get('/tme/cases').json()
    resp=client.post('/tme/direct-solutions',json=body)
    assert resp.status_code==422,resp.text
    assert client.get('/tme/cases').json()==before


def test_p2_diagram_only_preserves_absence_of_student_text(direct):
    from test_tme_full_exam import png
    from test_tme_accepted_integration import CASES
    client,_,_=direct
    state=CASES[2]['a_diagram_only']['solution']['a']['diagrams'][0]['state']
    diagram=dict(state=state,
        source=dict(source_ref='original_1.bin',image_ref='original_1.bin',
                    page_index=0,confirmed=True,origin='student'))
    raw=png('blue')
    original=dict(media_type='image/png',
                  content_base64=base64.b64encode(raw).decode())
    case=receive(client,'TME2026P2',' ',original,
                 tme_item_id='a',tme_diagrams=[diagram])
    base,tid,h=history(client,case)
    segment=h['revisions'][-1]['segments'][0]
    assert segment['text']==' '
    assert segment['tme_item_id']=='a'
    assert segment['tme_diagrams'][0]['state']['center']==5
    run=audit(client,case)
    result=run['result']
    item=next(i for i in result['assessment']['items'] if i['item_id']=='a')
    assert item['status']=='decided'
    assert Decimal(str(item['points_awarded']))==5
    assert run['source']['solution_text']==' '
    assert run['source']['provenance']['revision']['segments'][0]['tme_diagrams']


def test_no_text_or_diagram_is_not_accepted_in_direct_intake(direct):
    client,_,_=direct
    before=client.get('/tme/cases').json()
    response=client.post('/tme/direct-solutions',json=dict(
        problem_id='TME2026P2',external_candidate_ref='EMPTY',
        tme_item_id='a',solution=' '))
    assert response.status_code==422
    assert client.get('/tme/cases').json()==before
