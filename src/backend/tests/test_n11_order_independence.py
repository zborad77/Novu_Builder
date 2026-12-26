# Copyright (c) 2026 Novusion
# Website: https://novusion.com
# Contact: info@novusion.com
#
# Author: Pavel Dostál
# Project: NovuBuilder
# Module: backend tests
# Description: N11 – regrese nezávislosti test_case_transition_effects na pořadí a seedu jiných testů
# Created: 2026-12-13

"""N11: test_case_transition_effects nesmí záviset na datech jiných testů.

Před opravou (f98f9ad) testy nevyžadovaly fixture ``test_tenants`` a samostatný
běh selhal na PostgreSQL na FK ``projects.organization_id``/``created_by_user_id``.
Výchozí SQLite cizí klíče nevynucuje, proto regrese spouští modul v nové
pytest session (vlastní čerstvá SQLite DB) s ``TEST_SQLITE_FOREIGN_KEYS=1``:
samostatně a s node IDs v obráceném pořadí.
"""

from __future__ import annotations

import ast
import os
import pathlib
import subprocess
import sys

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.modules.cases.models import Project
from app.platform.db.base import Base

from tests.conftest import SQLITE_FOREIGN_KEYS_ENV, enable_sqlite_foreign_keys

_BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1]
_TARGET = "tests/test_case_transition_effects.py"
_SUBPROCESS_TIMEOUT_S = 600


def _target_test_names() -> list[str]:
    tree = ast.parse((_BACKEND_ROOT / _TARGET).read_text(encoding="utf-8"))
    return [
        node.name
        for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.name.startswith("test_")
    ]


def _run_isolated(node_ids: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    # Vlastní SQLite DB podřízené session; sdílená PostgreSQL DB by se přes
    # drop_all v _setup_test_db navzájem mazala s touto session.
    env.pop("TEST_DATABASE_URL", None)
    env[SQLITE_FOREIGN_KEYS_ENV] = "1"
    return subprocess.run(  # noqa: S603 - pevné argumenty, žádný shell
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", *node_ids],
        cwd=_BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=_SUBPROCESS_TIMEOUT_S,
        check=False,
    )


def test_every_transition_effect_test_requests_test_tenants():
    """Každý test modulu si seed organizace a uživatele vyžaduje sám."""
    tree = ast.parse((_BACKEND_ROOT / _TARGET).read_text(encoding="utf-8"))
    tests = [
        node
        for node in tree.body
        if isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef) and node.name.startswith("test_")
    ]
    assert tests, "v cílovém modulu nejsou žádné testy"
    missing = [t.name for t in tests if "test_tenants" not in {a.arg for a in t.args.args}]
    assert missing == []


@pytest.mark.asyncio
async def test_sqlite_fk_switch_rejects_project_without_seeded_tenant():
    """Přepínač FK skutečně vynucuje cizí klíče – jinak by regrese níže nic nedokazovala."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    enable_sqlite_foreign_keys(engine.sync_engine)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with session_factory() as session:
            session.add(
                Project(
                    id="prj_n11_fk_probe",
                    organization_id="org_n11_missing",
                    created_by_user_id="usr_n11_missing",
                    title="N11 FK probe",
                    status="intake",
                )
            )
            with pytest.raises(IntegrityError, match="FOREIGN KEY"):
                await session.commit()
    finally:
        await engine.dispose()


def test_transition_effects_module_passes_alone_with_fk_enforcement():
    result = _run_isolated([_TARGET])
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]


def test_transition_effects_tests_pass_in_reverse_order_with_fk_enforcement():
    node_ids = [f"{_TARGET}::{name}" for name in reversed(_target_test_names())]
    assert len(node_ids) >= 4
    result = _run_isolated(node_ids)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
