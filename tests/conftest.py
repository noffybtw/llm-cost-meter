from __future__ import annotations

import json
from pathlib import Path

import pytest

from llm_cost_meter.prices import load_prices

CAPTURED = Path(__file__).parent / "fixtures" / "captured"
BAD = Path(__file__).parent / "bad_samples"


def load_captured(name: str) -> dict:
    return json.loads((CAPTURED / name).read_text())


def load_bad(name: str) -> dict:
    return json.loads((BAD / name).read_text())


@pytest.fixture(scope="session")
def prices():
    return load_prices()
