"""Local tooling boundaries; no SDK installation or license acceptance."""
from pathlib import Path
import os
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / 'scripts/mobile/android_local.py'

def test_build_environment_is_local_and_filters_unrelated_secrets(monkeypatch):
    monkeypatch.setenv('CONFIA_TOOLING_TEST_SECRET', 'test-only-sentinel')
    monkeypatch.setenv('JAVA_TOOL_OPTIONS', '-Dunexpected.override=true')
    monkeypatch.setenv('GRADLE_USER_HOME', '/tmp/unrelated-shared-cache')
    module = runpy.run_path(str(LAUNCHER))
    env = module['environment']()
    assert 'CONFIA_TOOLING_TEST_SECRET' not in env
    assert 'unexpected.override' not in env['JAVA_TOOL_OPTIONS']
    for name in ['JAVA_HOME', 'ANDROID_HOME', 'GRADLE_USER_HOME', 'ANDROID_USER_HOME', 'TMPDIR']:
        assert Path(env[name]).is_relative_to(ROOT / 'runtime/mobile-teacher/android')
    assert env['HOME'] == os.environ['HOME']
    result = subprocess.run([str(Path(env['JAVA_HOME'])/'bin/javac'), '-version'],
                            env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0
    assert 'javac 21.' in result.stdout + result.stderr

def test_sdk_install_rejects_noninteractive_license_acceptance():
    result = subprocess.run([sys.executable, str(LAUNCHER), 'install-sdk'],
                            cwd=ROOT, input='y\n', capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert 'Manual terminal required' in result.stderr
    assert 'no automatic acceptance' in result.stderr
