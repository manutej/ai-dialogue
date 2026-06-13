"""A21 regression test: API-key fragments must never reach stdout.

Guards the fix in tests/test_api_detailed.py where the diagnostic loop
previously printed the first 15 and last 10 characters of XAI_API_KEY.
Uses a fake key + a mocked ChatOpenAI so no network call is made and no
real credential is required.
"""

import importlib
import re
from pathlib import Path

import langchain_openai
import pytest

FAKE_KEY = "xai-FAKEKEYFAKEKEYFAKEKEYFAKE12345678901234567890"


class _MockChatOpenAI:
    def __init__(self, **kwargs):
        pass

    async def ainvoke(self, *args, **kwargs):
        raise ConnectionError("mock: no network in tests")


@pytest.mark.asyncio
async def test_api_key_not_leaked_in_stdout(monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(langchain_openai, "ChatOpenAI", _MockChatOpenAI)

    import test_api_detailed

    importlib.reload(test_api_detailed)  # rebind ChatOpenAI to the mock
    try:
        result = await test_api_detailed.test_direct_langchain()
        captured = capsys.readouterr().out

        assert result is False, "mocked run should report failure, not success"
        assert "Testing API Key #1" in captured, (
            "key loop never entered; test exercised nothing"
        )
        assert FAKE_KEY[:15] not in captured, "first-15 key chars leaked to stdout"
        assert FAKE_KEY[-10:] not in captured, "last-10 key chars leaked to stdout"
        assert FAKE_KEY not in captured, "full key leaked to stdout"
        assert "[REDACTED]" in captured, "[REDACTED] placeholder missing"
        assert not re.search(
            r"xai-[A-Za-z0-9_-]{4,}", captured
        ), "an xai- key-like token leaked to stdout"
    finally:
        importlib.reload(test_api_detailed)  # restore real ChatOpenAI binding


def test_no_key_slice_patterns_in_test_sources():
    """Static guard: no test file may slice-and-print an api_key again."""
    tests_dir = Path(__file__).parent
    pattern = re.compile(r"api_key\[\s*[:-]|api_key\[-")
    offenders = [
        str(p.relative_to(tests_dir))
        for p in tests_dir.rglob("*.py")
        if p.name != Path(__file__).name and pattern.search(p.read_text(errors="ignore"))
    ]
    assert offenders == [], f"api_key slicing reintroduced in: {offenders}"
