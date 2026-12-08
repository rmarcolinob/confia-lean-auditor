#!/usr/bin/env python3
"""Exclusive local mobile server. Never loads another worktree's environment."""
from __future__ import annotations
import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'runtime/mobile-teacher'
PID_FILE = DATA / 'server.json'
PORT = 8891
STORES = ('AUTH', 'INSTITUTIONAL', 'SUBMISSIONS', 'SUBMISSION_AUDITS', 'TME_CASES',
          'TME_EXAMS', 'DYNAMIC', 'ASSESSMENTS', 'ASSESSMENT_PARTICIPANTS',
          'TEACHER_DECISIONS', 'SELF_STUDY')

def environment():
    if ROOT.name != 'confia-mobile-teacher-v1':
        raise SystemExit('Execute somente no worktree confia-mobile-teacher-v1.')
    if DATA.is_symlink() or not DATA.resolve().is_relative_to(ROOT):
        raise SystemExit('Runtime fora do worktree móvel.')
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'TMPDIR', 'LANG', 'LC_ALL', 'TZ') if k in os.environ}
    env.update(PYTHONPATH=str(ROOT / 'app'), PYTHONDONTWRITEBYTECODE='1',
        CONFIA_LEAN_AUDITOR_ROOT=str(ROOT), CONFIA_ENV='development',
        CONFIA_AUTH_ENABLED='1', CONFIA_COOKIE_SECURE='0', CONFIA_TME_DEMO_NO_AUTH='0',
        CONFIA_DYNAMIC_DEMO_ENABLED='0', CONFIA_LOCAL_DEMO_ENABLED='0',
        CONFIA_ENABLE_LLM_FORMAL_STEPS='0', CONFIA_TME_SEMANTIC_ENABLED='0',
        CONFIA_DYNAMIC_LLM_ENABLED='0', CONFIA_SEMANTIC_LLM_ENABLED='0',
        CONFIA_DYNAMIC_REVIEWER_ENABLED='0', CONFIA_MOBILE_LOCAL='1')
    for name in STORES:
        path = DATA / name.lower()
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise SystemExit('Store fora do ambiente móvel: ' + name)
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        env['CONFIA_' + name + '_DIR'] = str(path)
    mobile_flag = os.environ.get('CONFIA_MOBILE_SESSION_ENABLED', '0')
    if mobile_flag not in {'0', '1'}: raise SystemExit('Flag móvel deve ser 0 ou 1.')
    env['CONFIA_MOBILE_SESSION_ENABLED'] = mobile_flag
    # Loopback-only preview; cookie host differs from the existing 127.0.0.1 site.
    env['CONFIA_MOBILE_API_BASE_URL'] = 'http://localhost:8891'
    return env

def private_json(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)

def deny_external_connections(event, args):
    if event == 'socket.connect':
        address = args[1]
        if isinstance(address, tuple):
            host = address[0]
            try:
                allowed = host == 'localhost' or ipaddress.ip_address(host).is_loopback
            except ValueError:
                allowed = False
            if not allowed:
                raise PermissionError('External network disabled in the mobile development server')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['start', 'serve', 'stop', 'status', 'account'])
    args = parser.parse_args()
    if args.action in {'start', 'serve', 'account'}:
        env = environment()
    if args.action == 'account':
        os.environ.clear(); os.environ.update(env)
        sys.path.insert(0, str(ROOT / 'app'))
        from confia_lean_auditor.auth.store import AuthStore
        from confia_lean_auditor.auth.models import Role
        path = DATA / 'local-test-account.json'
        if path.exists():
            print('Conta já provisionada. Credenciais locais em ' + str(path)); return
        password = secrets.token_urlsafe(20)
        AuthStore(DATA / 'auth').create_user(login='professor.mobile', display_name='Professor · ambiente local',
            role=Role.TEACHER, password=password, tenant_id='mobile-local', classroom_ids=[])
        private_json(path, {'login': 'professor.mobile', 'password': password})
        print('Conta real de teste criada. Credenciais locais (0600): ' + str(path)); return
    if args.action == 'serve':
        os.environ.clear(); os.environ.update(env)
        sys.path.insert(0, str(ROOT / 'app'))
        os.chdir(ROOT)
        sys.addaudithook(deny_external_connections)
        import uvicorn
        uvicorn.run('confia_lean_auditor.mobile_web:app', host='127.0.0.1', port=PORT, access_log=False)
        return
    if args.action == 'start':
        with socket.socket() as probe:
            try: probe.bind(('127.0.0.1', PORT))
            except OSError: raise SystemExit('Porta 8891 ocupada. Nenhum processo foi interrompido.')
        if PID_FILE.exists():
            raise SystemExit('Registro de processo já existe. Use status/stop e confira antes de iniciar.')
        logs = DATA / 'logs'; logs.mkdir(parents=True, exist_ok=True)
        with (logs / 'server.log').open('ab') as log:
            process = subprocess.Popen([str(ROOT / '.venv/bin/python'), str(Path(__file__)), 'serve'],
                cwd=ROOT, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        private_json(PID_FILE, {'pid': process.pid, 'root': str(ROOT), 'port': PORT})
        for _ in range(50):
            if process.poll() is not None:
                raise SystemExit('Servidor encerrou. Consulte runtime/mobile-teacher/logs/server.log.')
            try:
                with urlopen('http://127.0.0.1:8891/mobile/runtime', timeout=.3) as r:
                    info = json.load(r)
                if info.get('pid') == process.pid:
                    print('Disponível: http://localhost:8891/mobile/'); return
            except OSError: time.sleep(.1)
        raise SystemExit('Inicialização não confirmada; consulte status e o log exclusivo.')
    if not PID_FILE.exists():
        print('Nenhum servidor móvel registrado.'); return
    info = json.loads(PID_FILE.read_text())
    try:
        with urlopen('http://127.0.0.1:8891/mobile/runtime', timeout=2) as response:
            running = json.load(response)
    except OSError:
        raise SystemExit('Servidor não confirmou identidade. Nenhum sinal foi enviado; confira o registro manualmente.')
    if info.get('root') != str(ROOT) or info.get('port') != PORT or running.get('pid') != info.get('pid') or running.get('root') != str(ROOT):
        raise SystemExit('Identidade divergente. Nenhum processo foi interrompido.')
    if args.action == 'status':
        print('Mobile ativo, PID', info['pid'], 'porta', PORT); return
    os.kill(info['pid'], signal.SIGTERM)
    PID_FILE.unlink()
    print('SIGTERM enviado exclusivamente ao servidor mobile, PID', info['pid'])

if __name__ == '__main__': main()
