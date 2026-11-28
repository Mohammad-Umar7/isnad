import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipeline"))


@pytest.fixture(scope="session")
def store():
    from isnad.store import Store

    s = Store()
    yield s
    s.close()
