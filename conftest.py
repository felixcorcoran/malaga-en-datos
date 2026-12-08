import pytest

from movilidad import sources


@pytest.fixture(autouse=True)
def no_retry_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retries on busy answers still happen in tests, without the wait."""
    monkeypatch.setattr(sources, "RETRY_WAITS", (0.0, 0.0))
