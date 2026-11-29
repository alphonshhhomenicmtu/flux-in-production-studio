"""Test-wide guard against accidental live BFL spend.

Every test starts with BFL_API_KEY removed and urllib's urlopen replaced by a
function that fails loudly. A test that needs HTTP sets its own fake urlopen
(and its own throwaway key) with monkeypatch, which overrides this guard for
that test only. Nothing in the suite can reach api.bfl.ai, even when a real
key is exported in the shell that runs pytest.
"""

from __future__ import annotations

from urllib import request as urlrequest

import pytest


class LiveNetworkBlockedError(AssertionError):
    """Raised when a test reaches the network without installing a fake urlopen."""


def _blocked_urlopen(req, *args, **kwargs):  # type: ignore[no-untyped-def]
    url = getattr(req, "full_url", req)
    raise LiveNetworkBlockedError(
        f"Blocked a real network call to {url!r} during tests. Patch urlopen with a fake."
    )


@pytest.fixture(autouse=True)
def _no_live_bfl_spend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    monkeypatch.setattr(urlrequest, "urlopen", _blocked_urlopen)
