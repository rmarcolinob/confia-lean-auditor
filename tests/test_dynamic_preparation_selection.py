"""Teacher service selection; no provider request, storage or LIVE authorization."""
import os
from pathlib import Path
import socket

import pytest

from confia_lean_auditor.dynamic import preparation as S
from confia_lean_auditor.dynamic.provider import OpenAIPreparationProvider


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.delenv(S.TEACHER_CONTRACT_ENV, raising=False)
    def forbidden(*_a, **_k):
        pytest.fail('No network in preparation selection tests')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)


def test_default_service_still_selects_legacy():
    service = S.PreparationService(object())
    assert service.provider._preparation_contract == 'legacy'


def test_only_explicit_teacher_environment_selects_draft(monkeypatch):
    monkeypatch.setenv(S.TEACHER_CONTRACT_ENV, 'draft-v1')
    assert S.PreparationService(object()).provider._preparation_contract == 'draft-v1'
    # The provider default, used by self-study, is deliberately untouched.
    assert OpenAIPreparationProvider()._preparation_contract == 'legacy'


def test_old_unrelated_environment_key_does_not_select_draft(monkeypatch):
    monkeypatch.setenv('CONFIA_DYNAMIC_PREPARATION_CONTRACT', 'draft-v1')
    assert S.PreparationService(object()).provider._preparation_contract == 'legacy'


@pytest.mark.parametrize('bad', ['', 'draft', 'DRAFT-V1', 'true', 'unknown'])
def test_invalid_selection_fails_without_fallback(monkeypatch, bad):
    monkeypatch.setenv(S.TEACHER_CONTRACT_ENV, bad)
    with pytest.raises(ValueError, match='unsupported teacher preparation contract'):
        S.PreparationService(object())


def test_explicit_provider_is_preserved_even_if_falsey_or_env_invalid(monkeypatch):
    class Injected:
        def __bool__(self): return False
    injected = Injected()
    monkeypatch.setenv(S.TEACHER_CONTRACT_ENV, 'not-valid')
    assert S.PreparationService(object(), provider=injected).provider is injected


def test_self_study_source_keeps_its_default_constructor():
    source = Path(S.__file__).with_name('study_service.py').read_text(encoding='utf-8')
    assert 'def provider():return OpenAIPreparationProvider()' in source
    assert S.TEACHER_CONTRACT_ENV not in source
