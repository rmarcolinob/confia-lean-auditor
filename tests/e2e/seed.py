#!/usr/bin/env python3
"""Seed an isolated E2E runtime with the demo network, exams and one account per role."""
from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "app")]

from create_demo_assessments import create_demo_assessments  # noqa: E402
from create_demo_institutional_data import create_demo_institutional_data  # noqa: E402
from create_demo_users import create_demo_users  # noqa: E402
from confia_lean_auditor.auth.dependencies import auth_store  # noqa: E402
from confia_lean_auditor.auth.models import Role  # noqa: E402

PASSWORD = os.environ.get("CONFIA_E2E_PASSWORD", "confia-e2e")

create_demo_users(prompt=lambda _message: PASSWORD)
create_demo_institutional_data()
create_demo_assessments()
auth_store().create_user(login="admin.demo", display_name="Admin Demo", role=Role.ADMIN,
                         password=PASSWORD, tenant_id="demo-pi", classroom_ids=[])
