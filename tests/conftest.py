import pytest


@pytest.fixture
def anyio_backend():
    """Async tests (@pytest.mark.anyio) run on asyncio only — the backend the pool uses."""
    return "asyncio"
