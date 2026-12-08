"""Optional pytest plugin: fail before any Python network connection is opened.

Usage: PYTHONPATH=tests:app .venv/bin/python -m pytest -p offline_network ...
The real SDK can still use httpx.MockTransport and FastAPI TestClient.
"""
import socket

import pytest


def pytest_sessionstart(session):
    patch = pytest.MonkeyPatch()
    session.config._confia_network_patch = patch
    def denied(*args, **kwargs):
        pytest.fail('External network is blocked by the offline acceptance policy')
    for method in ('connect', 'connect_ex'):
        patch.setattr(socket.socket, method, denied)
    for method in ('create_connection', 'getaddrinfo'):
        patch.setattr(socket, method, denied)


def pytest_sessionfinish(session, exitstatus):
    session.config._confia_network_patch.undo()
