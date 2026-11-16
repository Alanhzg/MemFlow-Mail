"""pytest 公共配置。Shared pytest options."""

from __future__ import annotations

import json

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-contract",
        action="store_true",
        default=False,
        help="重新生成 tests/fixtures/api_contract.json 契约快照",
    )


@pytest.fixture(scope="session")
def update_contract(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--update-contract"))


def write_contract_snapshot(path, data) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
