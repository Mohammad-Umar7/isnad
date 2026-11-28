"""Open the ISNAD Relate store and run the named queries in queries/.

Every analysis in ISNAD is a Cypher file in queries/ so the same question can
be asked from Python, from the `relate` CLI, over MCP, or by a judge reading
the file. This module only finds the store, opens it read-only and runs those
files with parameters.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import relate

REPO = Path(__file__).resolve().parents[1]
QUERY_DIR = REPO / "queries"
DEFAULT_STORE = REPO / "data" / "isnad"


def store_path(path: str | os.PathLike | None = None) -> Path:
    """Resolve the store: explicit path, then $ISNAD_STORE, then data/isnad."""
    p = Path(path or os.environ.get("ISNAD_STORE") or DEFAULT_STORE)
    if not p.exists():
        raise FileNotFoundError(
            f"No Relate store at {p}. Build it with `python pipeline/run_all.py` "
            "or point ISNAD_STORE at an existing store."
        )
    return p


@lru_cache(maxsize=None)
def query_text(name: str) -> str:
    """The Cypher of queries/<name>.cypher, without its trailing semicolon."""
    path = QUERY_DIR / f"{name}.cypher"
    if not path.exists():
        raise KeyError(f"unknown query {name!r}; see {QUERY_DIR}")
    return path.read_text(encoding="utf-8").strip().rstrip(";").strip()


def query_names() -> list[str]:
    return sorted(p.stem for p in QUERY_DIR.glob("*.cypher"))


def query_params(name: str) -> list[str]:
    return sorted(set(re.findall(r"\$(\w+)", query_text(name))))


class Store:
    """A read-only handle on the store. Never writes or checkpoints, so the
    committed store stays byte-identical however much you query it."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = store_path(path)
        self.conn = relate.connect(str(self.path), read_only=True)

    def run(self, cypher: str, **params: Any) -> list[dict]:
        return [dict(r) for r in self.conn.execute(cypher, params)]

    def query(self, name: str, **params: Any) -> list[dict]:
        """Run queries/<name>.cypher with the given parameters."""
        return self.run(query_text(name), **params)

    def one(self, cypher: str, **params: Any) -> dict | None:
        rows = self.run(cypher, **params)
        return rows[0] if rows else None

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


_shared: Store | None = None


def shared() -> Store:
    """One process-wide store handle (the MCP server and CLI reuse it)."""
    global _shared
    if _shared is None:
        _shared = Store()
    return _shared
