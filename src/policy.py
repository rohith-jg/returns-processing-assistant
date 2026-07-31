from __future__ import annotations

from pathlib import Path

POLICY_PATH = Path(__file__).resolve().parent.parent / "policy" / "return_policy.md"

_cached_text: str | None = None
_cached_mtime: float | None = None


def load_policy() -> str:
    """Returns the policy text, cached in memory. Only re-reads the file when
    its mtime changes, so editing return_policy.md is picked up without a
    process restart while normal calls don't hit the filesystem."""
    global _cached_text, _cached_mtime
    mtime = POLICY_PATH.stat().st_mtime
    if _cached_text is None or mtime != _cached_mtime:
        _cached_text = POLICY_PATH.read_text()
        _cached_mtime = mtime
    return _cached_text
